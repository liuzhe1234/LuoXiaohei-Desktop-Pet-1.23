"""09 cat, two directional sidesteps. One stride returns to its exact starting pose."""
from math import pi, sin, cos
from pathlib import Path
import json
from PIL import Image
from cat import cat
from approach import approach_pose, planted_pose, smooth, SNIFF_RELEASE
from sniff_stride import ready_drawing, stride_blend

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'Sprites' / 'Tiptoe'
# 12 anticipatory poses, 16 frames per pair of paw placements, 18 to settle.
START, CYCLE, END = 12, 16, 18


def pose(side, lean, down, phase=0, blink=0, lookback=0, flick=0, reach=16):
    # The outside paw reaches first, the inside paw follows. During support
    # the paw moves backwards in local space at the same speed as the panel.
    first = smooth(phase * 2)
    second = smooth(phase * 2 - 1)
    spread = (first - second) * reach
    lead = max(0, sin(phase * 2 * pi)) ** 2
    follow = max(0, -sin(phase * 2 * pi)) ** 2
    left, right = (lead, follow) if side < 0 else (follow, lead)
    weight = lead + follow
    sway = sin(phase * 2 * pi)
    # Carry the tail around behind the hips before it peeks out on the trailing side.
    behind = 190 if side < 0 else 39
    tail_x = 177 + (behind - 177) * lean + side * (7 * sway - 5 * flick)
    return dict(
        walking=True, pawLift=1-down,
        ax=80 + 3 * down - spread, ay=168 + 41 * down - 14 * left,
        bx2=124 + 7 * down + spread, by2=209 - 14 * right,
        bx=side * 4 * lean, by=-3 * weight, hip=-side * (6 * lean + 3 * sway),
        foot=down * 8 + spread * 0.55, farfoot=-down * 8 - spread * 0.55,
        footy=-8 * left, farfooty=-8 * right,
        hx=side * (13 * lean + 2 * sway - 5 * lookback),
        hy=7 * lean - 6 * weight - 5 * lookback,
        roll=side * (4 * lean + 2.4 * sway - 7 * lookback),
        yaw=side * (0.28 * lean - 0.16 * lookback),
        gx=side * (10 * lean - 14 * lookback), gy=-5 * lean - 3 * lookback,
        eye=1 - 0.87 * blink, pupil=1 + 0.06 * lean, smile=0.55 * down,
        near_ear=-9 * lean + 6 * sway + 12 * flick, ear=4 * lean - 3 * sway,
        tx=tail_x, ty=181 - ((32 if side < 0 else 6) + 9 * cos(phase * 2 * pi)) * lean - 8 * flick,
        curl=side * -9 * lean)


def ready_keys(side):
    """Start from two planted paws after smelling, skipping the licking pose."""
    def lean_progress(t):
        edge=.18
        if t<edge:
            return .5*t*t/(edge*(1-edge))
        if t>1-edge:
            return 1-lean_progress(1-t)
        return (t-.5*edge)/(1-edge)
    for i in range(START):
        t=i/START
        travel=lean_progress(t)
        flick=sin(pi*t)**2
        k=pose(side,.14+.86*travel,1,flick=flick)
        tail=pose(side,travel,1,flick=flick)
        k.update(ax=87-4*travel,bx2=124+7*travel,foot=8*travel,farfoot=-8*travel,
                 tx=tail['tx'],ty=tail['ty'],curl=tail['curl'])
        yield k


def draw_ready(side,name,marks):
    from eyes import rig, source
    clip=name+'Ready'
    sheet=Image.new('RGBA',(6*240,2*240))
    marks[clip]=[]
    sniff='sniff_left' if side<0 else 'sniff'
    planted=planted_pose(sniff)
    before=approach_pose(sniff,SNIFF_RELEASE)
    old_eyes=source(0,before.point,before.roll)
    for i,k in enumerate(ready_keys(side)):
        image,points=cat(k,None)
        u=stride_blend(i)
        if u<1:
            image=ready_drawing(planted,image,k,points,before.point,old_eyes,rig(k),u)
        sheet.paste(image,(i%6*240,i//6*240))
        marks[clip].append([[round(x,2),round(y,2)] for x,y in points])
    sheet.save(OUT/(clip+'.png'))


def keys(side):
    for i in range(START):
        t=i / START
        yield pose(side, smooth(t), smooth(t * 1.45), flick=sin(pi * t)**2)
    for i in range(CYCLE):
        yield pose(side, 1, 1, phase=i / CYCLE)
    for i in range(END):
        t=i / (END - 1)
        yield pose(side, 1 - smooth(t * 1.5), 1 - smooth((t - .47) / .53),
                   blink=sin(pi * smooth((t - .44) / .32))**2,
                   lookback=sin(pi * smooth(t / .8))**2,
                   flick=sin(pi * smooth((t - .22) / .78))**2)


def bake():
    OUT.mkdir(exist_ok=True)
    marks={}
    for side, name in [(-1,'tipLeft'), (1,'tipRight')]:
        sheet=Image.new('RGBA',(240 * 6, 240 * 8))
        marks[name]=[]
        for i, key in enumerate(keys(side)):
            image, points=cat(key, None)
            sheet.paste(image,(i % 6 * 240, i // 6 * 240))
            marks[name].append([[round(x,2),round(y,2)] for x,y in points])
        sheet.save(OUT / (name+'.png'))
        # Only the moving part changes for a short stride. Four lengths per
        # sheet keep each decoded image within the native sprite cache.
        for group in range(2):
            clip = name + str(group)
            sheet = Image.new('RGBA', (240 * 8, 240 * 8))
            marks[clip] = []
            for row in range(4):
                reach = (group * 4 + row) * 2
                for i in range(CYCLE):
                    key = pose(side, 1, 1, phase=i / CYCLE, reach=reach)
                    image, points = cat(key, None)
                    sheet.paste(image, (i % 8 * 240, (row * 2 + i // 8) * 240))
                    marks[clip].append([[round(x,2),round(y,2)] for x,y in points])
            sheet.save(OUT / (clip + '.png'))
    for side,name in [(-1,'tipLeft'),(1,'tipRight')]:
        draw_ready(side,name,marks)
    (OUT/'hits.json').write_text(json.dumps(marks,separators=(',',':')))


if __name__ == '__main__':
    bake()
