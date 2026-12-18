"""Regenerate the two sniff sheets and the two ready-to-step sheets only."""
import json
from pathlib import Path

from PIL import Image

from approach import approach_frames
from eyes import bake as bake_eyes
from tiptoe import draw_ready


ROOT=Path(__file__).resolve().parents[1]/'Sprites'


def read(path):
    return json.loads(path.read_text())


def write(path,data):
    path.write_text(json.dumps(data,separators=(',',':')))


def bake():
    hits_file=ROOT/'hits.json'
    stride_file=ROOT/'Tiptoe'/'hits.json'
    hits=read(hits_file)
    steps=read(stride_file)
    timings=read(ROOT/'clips.json')
    with Image.open(ROOT/'lick-0.png') as original:
        seated=original.convert('RGBA')
    for name in ('sniff_left','sniff'):
        frames,durations,hits[name]=approach_frames(name,seated)
        assert durations==timings[name],name+' playback timing changed'
        atlas=Image.new('RGBA',(960,240*((len(frames)+3)//4)))
        for i,frame in enumerate(frames):
            atlas.paste(frame,(i%4*240,i//4*240))
        atlas.save(ROOT/(name+'.png'),optimize=True)
    for side,name in ((-1,'tipLeft'),(1,'tipRight')):
        draw_ready(side,name,steps)
    write(hits_file,hits)
    write(stride_file,steps)
    write(ROOT/'eyes.json',bake_eyes())


if __name__=='__main__':
    bake()
