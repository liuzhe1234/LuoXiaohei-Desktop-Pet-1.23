"""Build the 09 original clips and the new, articulated interaction drawings."""
from pathlib import Path
import json
import math
from PIL import Image
from approach import approach_frames
from cat import cat
from bridges import poses_for, little_friend, bake
from choreography import tracks
from dsh import decode

root=Path(__file__).resolve().parents[1]
out=root/'Sprites'
out.mkdir(exist_ok=True)
approach_clips=('sniff','startle','sniff_left','startle_left')
clips={}
hits={}
def save(name,images,durations):
    if name in tracks or name in approach_clips:
        atlas=Image.new('RGBA',(4*240,math.ceil(len(images)/4)*240))
        for i,img in enumerate(images): atlas.paste(img,(i%4*240,i//4*240))
        atlas.save(out/(name+'.png'),optimize=True)
    else:
        for i,img in enumerate(images): img.save(out/f'{name}-{i}.png',optimize=True)
    clips[name]=durations

for name,original in {'lick':'licking the claw','wave':'bye','heixiu':'play heixiu'}.items():
    with Image.open(root/'Original'/(original+'.gif')) as gif:
        imgs=[];times=[]
        for i in range(gif.n_frames):
            gif.seek(i);imgs.append(gif.convert('RGBA'));times.append(gif.info['duration']/1000)
        save(name,imgs,times)
little=little_friend(out)
for name,keys in tracks.items():
    total=keys[-1][0]
    fps=30 if name in {'five','lifted','brace','pounce','bat','fall','highFall','jump','highLand'} else 24
    n=max(5,math.ceil(total*fps))
    images=[];zones=[]
    for state in poses_for(name):
        img,marks=cat(state,little)
        images.append(img);zones.append([[round(x,2),round(y,2)] for x,y in marks])
    save(name,images,[total/n]*n+[1/fps]);hits[name]=zones
with Image.open(out/'lick-0.png') as source:
    for name in approach_clips:
        images,durations,hits[name]=approach_frames(name,source.convert('RGBA'))
        save(name,images,durations)
for source in sorted((root/'Original'/'dsh-xiaohei').iterdir()):
    if source.suffix in {'.gif','.png'}:
        with Image.open(out/'lick-0.png') as sitting:
            imgs,spans=decode(source,sitting.convert('RGBA'))
        save('dsh-'+source.stem,imgs,spans)
(out/'clips.json').write_text(json.dumps(clips,separators=(',',':')))
(out/'hits.json').write_text(json.dumps(hits,separators=(',',':')))
# Prune only old generated frames.
expected={name+'.png' for name in (*tracks,*approach_clips)} | {f'{name}-{i}.png' for name,d in clips.items() if name not in hits for i in range(len(d))}
for p in out.glob('*.png'):
    if p.name not in expected:p.unlink()

bake(out)
from eyes import bake as bake_eyes
(out/"eyes.json").write_text(json.dumps(bake_eyes(),separators=(",",":")))
