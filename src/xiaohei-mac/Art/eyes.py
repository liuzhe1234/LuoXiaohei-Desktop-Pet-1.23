"""Export paired eye apertures in source pixels. Uses the same poses as the sprite sheets."""
import json, math
from pathlib import Path
from approach import approach_pose, release_time, smooth, sniff_expression, SNIFF_RELEASE
from bridges import weights, poses_for
from cat import BASE
from sniff_stride import stride_blend
from tiptoe import keys, pose, ready_keys

root = Path(__file__).resolve().parents[1] / 'Sprites'

def rig(key):
    p = {**BASE, **key}
    opening = p['eye']
    # Half-closed lids, a wink and paws crossing the face keep their own artwork.
    if opening < .48 or p['wink'] > opening or p['jaw'] > .18:
        return []
    if p['hy'] > 22:
        p['hy'] = 22 + (p['hy'] - 22)*.28
    a = math.radians(p['roll'])
    c, s = math.cos(a), math.sin(a)
    def point(x,y):
        x -= 113
        y -= 154
        return [113+p['hx']+x*c-y*s, 154+p['hy']+x*s+y*c]
    out = [smooth((opening-.48)/.34)]
    yaw = p['yaw']
    for side, x, rx, ry, tilt in [(-1,65,30,39,-10),(1,137,35,40,-6)]:
        if side*yaw>0:
            rx *= 1-.56*abs(yaw)
        x += yaw*12
        y = 114 + p['pitch']*.62
        cx,cy = point(x,y+2*(1-opening))
        for px,py in [(p['ax'],p['ay']),(p['bx2'],p['by2'])]:
            if ((px-cx)/(rx+15))**2+((py-cy)/(ry*opening+15))**2 < .94 and py<160:
                return []
        out += [cx,cy,rx-1.9,ry*opening-1.9,a+math.radians(tilt+yaw*7),
                *point(x+.5+p['gx']+yaw*3,y+8+p['gy']),rx*.78*p['pupil'],ry*.70*p['pupil']]
    return out

# Original 09 licking cels use a different head shape from the articulated drawings.
def source(i, transform=lambda x,y:(x,y), angle=0):
    x,y,dy = [(0,0,0),(-.5,-4,-.5),(1,-8.5,-1),(2,-12,-1.4),
              (2,-10.5,-1.2),(0,-1.6,-.5),(-.4,1,0),(-1,1.6,0)][i]
    out=[1]
    for cx,cy,rx,ry,tilt,px,py,prx,pry in [
        (65.6,113.6,27.8,37.1,-6,63.7,123.4,22.1,27.7),
        (137.4,114.2,33.5,37.8,-7,133.8,122.1,24.7,28.4)]:
        out += [*transform(cx+x,cy+y),rx,ry,angle+math.radians(tilt),
                *transform(px+x,py+y+dy),prx,pry]
    return out

def approach(name,count):
    for i in range(count):
        t=i*(release_time(name)+.48)/(count-1)
        if name.startswith('sniff') and sniff_expression(t)[0]>0:
            # A dynamic iris would paint white eyes over the hand-drawn lids.
            yield []
            continue
        pose=approach_pose(name,t)
        yield source(0,pose.point,pose.roll)


def stride_ready(side):
    before=approach_pose('sniff_left' if side<0 else 'sniff',SNIFF_RELEASE)
    old=source(0,before.point,before.roll)
    for i,k in enumerate(ready_keys(side)):
        u=stride_blend(i)
        target=rig(k)
        if u<1:
            # The registration already follows the stride centres. Only the
            # size and tilt of the aperture change with the ink contours.
            coords={1,2,6,7,10,11,15,16}
            yield [b if i and j in coords else a+(b-a)*u for j,(a,b) in enumerate(zip(old,target))]
        else:
            yield target


def bake():
    clips=json.loads((root/'clips.json').read_text())
    data={'lick':[source(i) for i in range(8)]}
    for name in clips:
        if name.startswith(('sniff','startle')):
            data[name]=list(approach(name,len(clips[name])))
        elif name.startswith(('watch_','circle_')) or name in ('listen','tilt','blink','gaze','yawn','wash','chin','rub','walk','inspect','stretch','wake','found'):
            data[name]=[rig(p) for p in poses_for(name)]
    for side,name in [(-1,'tipLeft'),(1,'tipRight')]:
        data[name]=[rig(k) for k in keys(side)]
        for group in range(2):
            data[name+str(group)]=[rig(pose(side,1,1,phase=i/16,reach=(4*group+j)*2)) for j in range(4) for i in range(16)]
    for side,name in [(-1,'tipLeft'),(1,'tipRight')]:
        data[name+'Ready']=list(stride_ready(side))
    extra=json.loads((root/'Bridges/poses.json').read_text())['extra']
    data['Bridges']=[rig({k:BASE[k]+v/weights[k] for k,v in zip(weights,row)}) for row in extra]
    counts={k:len(v) for k,v in {**clips,**json.loads((root/'Tiptoe/hits.json').read_text()),'Bridges':extra}.items()}
    assert all(len(rows)==counts[k] and all(len(r) in (0,19) for r in rows) for k,rows in data.items())
    return {k:[[round(x,3) for x in r] for r in rows] for k,rows in data.items()}

if __name__=='__main__':
    data=bake()
    (root/'eyes.json').write_text(json.dumps(data,separators=(',',':')))
    print({k:sum(map(bool,v)) for k,v in data.items()})
