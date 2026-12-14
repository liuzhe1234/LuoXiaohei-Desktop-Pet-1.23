"""Bake actual 09 joint poses between rest and the extremes of authored motion."""
import json
import math
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw
from cat import BASE, cat
from choreography import tracks

def poses_for(name):
    keys=tracks[name]
    fps=30 if name in {'five','lifted','brace','pounce','bat','fall','highFall','jump','highLand'} else 24
    n=max(5,math.ceil(keys[-1][0]*fps))
    poses=[{**BASE,**key} for _,key in keys]
    tangents=[dict.fromkeys(BASE,0.) for _ in keys]
    for j in range(1,len(keys)-1):
        for p in BASE:
            left=(poses[j][p]-poses[j-1][p])/(keys[j][0]-keys[j-1][0])
            right=(poses[j+1][p]-poses[j][p])/(keys[j+1][0]-keys[j][0])
            if left*right>0:tangents[j][p]=2*left*right/(left+right)
    for i in range(n+1):
        t=i*keys[-1][0]/n
        j=next((j for j in range(1,len(keys)) if t<=keys[j][0]),len(keys)-1)
        t0,t1=keys[j-1][0],keys[j][0];dt=t1-t0;u=(t-t0)/dt
        h=u*u*(3-2*u)
        state={p:poses[j-1][p]*(1-h)+poses[j][p]*h+dt*(u*(1-u)**2*tangents[j-1][p]-u*u*(1-u)*tangents[j][p]) for p in BASE}
        if name=='walk':
            state['walking']=True
        yield state

def little_friend(out):
    with Image.open(out/'heixiu-0.png') as source:
        little=source.convert('RGBA')
    mask=Image.new('L',little.size)
    ImageDraw.Draw(mask).polygon([(193,184),(225,183),(225,221),(178,221),(177,205),(179,198),(183,192),(188,187)],fill=255)
    little.putalpha(ImageChops.multiply(little.getchannel('A'),mask))
    return little.crop(little.getbbox())

# Model-space distances in comparable drawing pixels. Small changes of eyelid
# opening need a large weight: the two eyes occupy much of the character.
weights={'hx':1.3,'hy':1.4,'roll':1.6,'yaw':44,'pitch':.7,'ear':.55,'near_ear':.65,
         'eye':55,'wink':45,'pupil':15,'gx':.9,'gy':.9,'smile':7,'jaw':17,'spine':.75,
         'ax':1,'ay':1,'bx2':1,'by2':1,'tx':.55,'ty':.55,'foot':.5,'farfoot':.5,
         'footy':.5,'farfooty':.5,'little':42,'lx':.35,'ly':.35,'pad':8,'hip':.5,'airlegs':12}
def vector(p):
    return [round((p[k]-BASE[k])*w,1) for k,w in weights.items()]

def bake(out):
    little=little_friend(out);data={};extra=[]
    # Consecutive samples are kept when the articulated silhouette or expression
    # has changed enough to need another drawing on its way back to rest.
    seen=set()
    for name in tracks:
        data[name]=[]
        last=None
        for state in poses_for(name):
            v=vector(state);data[name].append(v)
            if last is not None and max(abs(a-b) for a,b in zip(last,v))<9:continue
            last=v
            for u in (.20,.40,.60,.80):
                p={k:BASE[k]+u*(state[k]-BASE[k]) for k in BASE}
                v2=vector(p);bucket=tuple(round(a/3) for a in v2)
                if bucket in seen or max(map(abs,v2))<2:continue
                seen.add(bucket);extra.append((p,v2))
    folder=out/'Bridges';folder.mkdir(exist_ok=True)
    # Sheets are bounded in size so one rare transition cannot pin an entire
    # action catalogue in the Mac's bitmap cache.
    marks=[]
    for start in range(0,len(extra),32):
        batch=extra[start:start+32]
        sheet=Image.new('RGBA',(8*240,math.ceil(len(batch)/8)*240))
        for k,(p,_) in enumerate(batch):
            frame,points=cat(p,little)
            sheet.paste(frame,(k%8*240,k//8*240))
            marks.append([[round(x,2),round(y,2)] for x,y in points])
        sheet.save(folder/f'{start//32}.png',compress_level=5)
    for sheet in folder.glob('*.png'):
        if sheet.stem.isdecimal() and int(sheet.stem)>=math.ceil(len(extra)/32):
            sheet.unlink()
    (folder/'poses.json').write_text(json.dumps({'clips':data,'extra':[v for _,v in extra],'marks':marks},separators=(',',':')))
    print('bridge drawings',len(extra),flush=True)
if __name__=='__main__':bake(Path(__file__).resolve().parents[1]/'Sprites')
