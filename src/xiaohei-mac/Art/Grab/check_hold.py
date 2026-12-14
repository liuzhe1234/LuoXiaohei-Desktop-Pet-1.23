"""Check the shipped struggle sheets, their film beats and both release routes."""
import json
import math
from dataclasses import replace
from functools import lru_cache
from unittest.mock import patch
from pathlib import Path
from statistics import mean, median

from PIL import Image, ImageChops, ImageFilter, ImageStat

import bake as ink
import bake_hold as rig
import held_head
import held_tail


ASSETS = ink.OUT
SHOT_FIRST = 828


def read(name):
    return json.loads((ASSETS / name).read_text())


def cel(sheet, columns, index, width, height):
    x, y = index % columns * width, index // columns * height
    assert x + width <= sheet.width and y + height <= sheet.height
    return sheet.crop((x, y, x + width, y + height))


def mask(image):
    return image.getchannel("A").point(lambda a: 255 if a >= 100 else 0)


def solid_bounds(image, region):
    x, y, _, _ = region
    box = mask(image).crop(region).getbbox()
    assert box is not None, region
    return (box[0] + x, box[1] + y, box[2] + x, box[3] + y)


def tooth_column(image, origin, tilt, along, measured_mouth):
    # Only inspect the interval between two bright teeth, never the black fur.
    alpha=math.radians(tilt)
    # Stay inside the mouth component. Especially in the open pose the
    # bottom enamel can be over 20 px below the local centre and the eye
    # whites can sit immediately above the tooth. A fixed-height scan
    # either misses the bottom band or mistakes an eye for the upper tooth.
    co,si=math.cos(alpha),math.sin(alpha)
    column=[-(x-origin[0])*si+(y-origin[1])*co for x,y in measured_mouth
            if abs((x-origin[0])*co+(y-origin[1])*si-along)<1.5]
    assert column, 'missing mouth cross section'
    pixels=[]
    for v in range(math.floor(min(column)),math.ceil(max(column))+1):
        x=round(origin[0]+along*math.cos(alpha)-v*math.sin(alpha))
        y=round(origin[1]+along*math.sin(alpha)+v*math.cos(alpha))
        pixels.append((v,image.getpixel((x,y))))
    white=[i for i,(_,p) in enumerate(pixels) if min(p[:3])>194 and p[3]>225]
    assert len(white)>=3, "a tooth band is missing"
    inside=pixels[white[0]+1:white[-1]]
    line=[v for v,(r,g,b,a) in inside if max(r,g,b)<160]
    blue=[v for v,(r,g,b,a) in inside if min(g,b)-r>25 and g>120]
    assert line, "upper and lower teeth have merged"
    return median(line),len(blue)


def jaw_pixels(image):
    # The mouth is the lowest broad pale feature enclosed by the face. Detect
    # tooth bands separately before grouping them: an eye can come within a
    # few pixels of the upper tooth without belonging to it.
    source = image.convert('RGBA')
    pixels = source.load()
    interior = source.getchannel('A').filter(ImageFilter.MinFilter(11)).load()
    remaining = set()
    for y in range(source.height * 2 // 3):
        for x in range(source.width):
            r, g, b, a = pixels[x, y]
            pale = min(r, g, b) > 174 and max(r, g, b) - min(r, g, b) < 50
            turquoise = min(g, b) - r > 25 and g > 100
            if a > 220 and interior[x,y] > 200 and (pale or turquoise):
                remaining.add((x,y))
    groups = []
    while remaining:
        queue = [remaining.pop()]
        for x,y in queue:
            for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if q in remaining:
                    remaining.remove(q)
                    queue.append(q)
        if len(queue) >= 100:
            xs, ys = zip(*queue)
            if max(xs)-min(xs)>24 and .19*source.width < mean(xs) < .81*source.width:
                groups.append((mean(ys),min(xs),min(ys),max(xs),max(ys),queue))
    assert groups, 'no tooth or mouth aperture in the face'
    _, left, top, right, _, _ = max(groups,key=lambda g:g[0])
    span = right-left+1
    pts = []
    for _, x0, _, x1, y1, points in groups:
        overlap = min(right,x1)-max(left,x0)+1
        if overlap >= .70*span and x1-x0 <= 1.4*span and y1 >= top-.20*span:
            pts.extend(points)
    return pts


def jaw_geometry(image):
    pts = jaw_pixels(image)
    # Estimate the bite axis from the shipped image, independently of the
    # expression parameters. The two broad white masses define a principal
    # direction even when their separating line is slightly wavy.
    angle = tooth_angle(pts)
    radians = math.radians(angle)
    c, s = math.cos(radians), math.sin(radians)
    us = [x*c+y*s for x,y in pts]
    vs = [-x*s+y*c for x,y in pts]
    u = (min(us)+max(us))/2
    v = (min(vs)+max(vs))/2
    center = (u*c-v*s,u*s+v*c)
    return pts, center, angle, (max(us)-min(us))/2


def check_bite(film):
    def columns(n,samples):
        image=film(n)
        points,center,angle,half_span=jaw_geometry(image)
        return [tooth_column(image,center,angle,u*half_span,points) for u in samples]

    left, center, right = [v for v,_ in columns(839,(-.82,0,.82))]
    assert left > center+4 and left > right+2, 'first bite lost its left corner'
    for n in (867,870):
        rows=columns(n,(-.40,0,.40))
        if n == 867:
            assert all(teal>=13 for _,teal in rows), 'open mouth lost one tooth row'
        else:
            assert all(teal==0 for _,teal in rows), 'jaw failed to close on the next beat'
    left, center, right = [v for v,_ in columns(875,(-.83,0,.75))]
    assert min(left,right)>center+3, 'angled bite lost its two corner folds'


def check_hidden_bite(cels):
    # The last filmed bite closes behind the cheeks before the loop restarts.
    # Both eyes are shut throughout, so only the teeth carry cool near-white.
    enamel=[]
    for cel in cels:
        colors=cel.get_flattened_data()
        cavity=sum(a>235 and min(g,b)-r>23 and g>115 for r,g,b,a in colors)
        assert cavity<=2, 'tucked mouth turns into an open teal patch'
        enamel.append(sum(a>235 and min(g,b)>185 and 5<=g-r<=20 and 1<=g-b<=16
                          for r,g,b,a in colors))
    assert enamel[0]>enamel[(len(cels)-1)//2]>enamel[-1]==0, 'bite pops off instead of closing'
    assert all(b<=a+2 for a,b in zip(enamel,enamel[1:])), 'teeth reopen before the loop'


def tooth_angle(points):
    mx=mean(x for x,_ in points)
    my=mean(y for _,y in points)
    xx=sum((x-mx)**2 for x,y in points)
    yy=sum((y-my)**2 for x,y in points)
    xy=sum((x-mx)*(y-my) for x,y in points)
    return math.degrees(math.atan2(2*xy,xx-yy))/2


PET_WIDTH = 140
DISPLAY_SCALE = PET_WIDTH / ink.SIZE


@lru_cache(maxsize=160)
def head_mask(eyes, shock, gaze, neutral, state, nod, neck):
    base = ink.face(eyes, shock, gaze, neutral)
    skull = held_head.draw(state, base).rotate(
        nod, Image.Resampling.BICUBIC, center=(109*ink.S, 153*ink.S))
    layer = ink.blank()
    layer.alpha_composite(skull, tuple(round(v*ink.S) for v in neck))
    # Paws and head undergo the same final roll, suspension and translation.
    return mask(layer.resize((PET_WIDTH, PET_WIDTH), ink.HQ))


def check_paws_clear(pose, which):
    head = head_mask(pose.eyes, pose.shock, pose.gaze, pose.neutral,
                     pose.head_state, pose.nod, pose.neck)
    for offset in (0, 2):
        x, y = (v*DISPLAY_SCALE for v in pose.paws[offset:offset+2])
        # Check the opaque round pad at the actual desktop size. Hairline
        # antialiasing at the silhouette is outside this six-pixel disc.
        radius = 6
        for row in range(math.ceil(y-radius), math.floor(y+radius)+1):
            half = math.sqrt(max(0., radius**2 - (row-y)**2))
            for col in range(math.ceil(x-half), math.floor(x+half)+1):
                assert not head.getpixel((col,row)), (which, 'paw covers cheek', offset)


def tail_shape(path, which):
    links = [(b[0]-a[0], b[1]-a[1]) for a,b in zip(path, path[1:])]
    lengths = [math.hypot(*v) for v in links]
    assert min(lengths) > .05, (which, 'collapsed tail link')
    for (x,y),(xx,yy) in zip(links, links[1:]):
        turn = abs(math.atan2(x*yy-y*xx, x*xx+y*yy))
        assert turn < math.radians(12), (which, 'kinked tail', math.degrees(turn))
    # A smooth hook is expected. A doubled-back run can have individually
    # smooth tangents while laying a long length of tail over its own pixels.
    distances = [0.]
    for length in lengths:
        distances.append(distances[-1]+length)
    points = list(range(0, len(path)-1, 3)) + [len(path)-1]
    for j, end in enumerate(points):
        for start in points[:j]:
            arc = distances[end]-distances[start]
            if arc > 18:
                assert math.dist(path[start],path[end]) >= .4*arc, (which, 'tail doubles back', start, end)
    return distances[-1]


def check_paths(poses, steps):
    last = rig.RELEASED
    drop_length = tail_shape(last.tail, 'drop entry')
    seat_length = tail_shape(rig.SEATED.tail, 'seated')
    for frame, pose in enumerate(poses):
        check_paws_clear(pose, frame)
        length = tail_shape(pose.tail, frame)
        if frame >= rig.LOOP_START:
            assert abs(length-held_tail.LENGTH) < .02*held_tail.LENGTH, (frame, 'loop tail length', length)
        else:
            assert seat_length-.5 <= length <= held_tail.LENGTH+.5, (frame, 'pickup tail length', length)
        previous = length
        for step in range(1, steps+1):
            phase = (frame, step)
            released = rig.recovery(pose, last, step)
            check_paws_clear(released, phase)
            length = tail_shape(released.tail, phase)
            # The stock drop uses a shorter tail than the airborne drawing.
            # Each transition must move toward that length without collapsing
            # at the centre or overshooting it and stretching back out.
            assert min(previous,drop_length)-.24 <= length <= max(previous,drop_length)+.24, (phase, 'release tail length', length)
            previous = length
    boundary = zip(poses[rig.LOOP_END].tail, poses[rig.LOOP_START].tail)
    assert max(math.dist(a,b) for a,b in boundary) < 5, 'tail jumps at loop boundary'


def display(sprite):
    bg = Image.new('RGB', sprite.size, '#cbd5c9')
    bg.paste(sprite, mask=sprite.getchannel('A'))
    return bg.resize((PET_WIDTH, round(sprite.height*DISPLAY_SCALE)), ink.HQ)


def check_tail_ink(sprite, pose, which):
    # Verify the carrier pixels in the shipped PNG as well as the analytical
    # curve. A correct generator with a stale recovery sheet must fail here.
    root_y = pose.tail[0][1]
    angle = math.radians(pose.roll)
    cosine, sine = math.cos(angle),math.sin(angle)
    for x,y in pose.tail[len(pose.tail)//3::7]:
        lift = 6*pose.suspend*(1-ink.smooth((y-root_y)/36))
        dx,dy = x-111,y-lift-170
        col = round(111+dx*cosine+dy*sine)
        row = round(170-dx*sine+dy*cosine+pose.alignment)
        assert 0<=col<sprite.width and 0<=row<sprite.height, (which, 'tail leaves sheet')
        assert sprite.getpixel((col,row))[3] > 180, (which, 'missing tail ink', col, row)


def check_visible_strokes(sprites, poses):
    # At each reach the leading paw extends well outside its shoulder, then
    # the other paw leads. Compare the shipped cel with that paw removed to
    # ensure its tip is visible even where the hind feet and tail pass nearby.
    original = ink.forepaw
    align = 224-rig.floor(rig.painted(rig.SEATED))
    for film, leading in ((832,0),(839,2),(869,0),(873,2)):
        index = rig.LOOP_START+film-SHOT_FIRST
        pose = replace(poses[index], alignment=align)
        spread = [(pose.shoulders[0]-pose.paws[0])*DISPLAY_SCALE,
                  (pose.paws[2]-pose.shoulders[2])*DISPLAY_SCALE]
        side = leading//2
        assert spread[side] > 11 and spread[side]-spread[1-side] > 5, (film, 'no leading forepaw')
        root, toe = pose.shoulders[leading:leading+2], pose.paws[leading:leading+2]
        def without_paw(stage, r, t, direction, bearing, *args):
            if (r,t) != (root,toe):
                return original(stage,r,t,direction,bearing,*args)
        actual = display(sprites[index])
        expected = display(rig.cells(pose))
        with patch.object(ink, 'forepaw', without_paw):
            absent = display(rig.cells(pose))
        angle = math.radians(pose.roll)
        x,y = toe[0]-111, toe[1]-170-6*pose.suspend
        cx = round((111+x*math.cos(angle)+y*math.sin(angle))*DISPLAY_SCALE)
        cy = round((170-x*math.sin(angle)+y*math.cos(angle)+align)*DISPLAY_SCALE)
        window = (cx-8,cy-8,cx+9,cy+9)
        pad = actual.crop(window)
        assert pad.tobytes() == expected.crop(window).tobytes(), (film, 'stale paw cell')
        difference = ImageChops.difference(pad, absent.crop(window)).convert('L')
        assert sum(n for level,n in enumerate(difference.histogram()) if level>18) >= 30, (film, 'forepaw occluded')


def main():
    hold = read("hold.json")
    motion = read("motion.json")
    size, height = hold["size"], hold["cellHeight"]
    alignment = 224-rig.floor(rig.painted(rig.SEATED))
    end = replace(rig.RELEASED,alignment=224-rig.floor(rig.painted(rig.RELEASED)))
    poses = [replace(rig.sample(i),alignment=alignment) for i in range(len(hold['frames']))]
    with Image.open(ASSETS / "hold.png") as src:
        sprites = [cel(src, hold["columns"], frame["i"], size, height) for frame in hold["frames"]]
        for sprite, frame, pose in zip(sprites, hold["frames"], poses):
            count = hold["recoverSteps"]
            with Image.open(ASSETS / f"recover-{frame['recoverStart']//count}.png") as strip:
                for i in range(count):
                    step = cel(strip,count,i,size,height)
                    bounds = mask(step).getbbox()
                    assert min(bounds[:2]) > 0 and bounds[2] < size and bounds[3] < height
                    assert bounds[3] == frame["recoverBottoms"][i]
                    check_tail_ink(step, rig.recovery(pose,end,i+1), (frame['i'],i+1))
            bounds = mask(sprite).getbbox()
            assert min(bounds[:2]) > 0 and bounds[2] < size and bounds[3] < height
            assert bounds[3] == frame["bottom"]
            check_tail_ink(sprite, pose, frame['i'])
    assert len(sprites) == rig.LOOP_END+1 == 79
    assert hold['recoverSteps'] == rig.RECOVER_STEPS == 6
    check_paths(poses, hold['recoverSteps'])
    check_visible_strokes(sprites, poses)

    def film(n):
        return sprites[hold["loopStart"] + n - SHOT_FIRST]

    check_bite(film)
    check_hidden_bite(sprites[rig.LAST_FILM_CEL:rig.LOOP_END+1])
    assert hold["fps"] == 25
    assert abs(tooth_angle(jaw_pixels(film(840)))) < 10
    assert tooth_angle(jaw_pixels(film(875))) < -15
    # The near ear changes sides as the head turns. An open teal mouth
    # precedes the slanted tooth line at the peak of the second effort.
    for n, expected_left in ((840,True),(854,True),(875,False)):
        ear = film(n).crop((12,7,207,115))
        pinna = [i % ear.width + 12 for i,(r,g,b,a) in enumerate(ear.get_flattened_data())
                 if min(r,g)>145 and min(r,g)-b>51 and a>220]
        assert pinna and (sum(pinna)/len(pinna) < 100) == expected_left
    def mouth_area(n):
        image = film(n)
        return sum(min(g,b)-r>25 and g>100 and a>220
                   for r,g,b,a in (image.getpixel(p) for p in jaw_pixels(image)))
    assert mouth_area(867)>400 and mouth_area(870)<50
    gaze = film(854).crop((30, 34, 181, 141))
    for f in range(855, 865):
        assert gaze.tobytes() == film(f).crop((30, 34, 181, 141)).tobytes(), f
    assert solid_bounds(film(830), (0,165,78,height))[0] < 50
    left_tip = solid_bounds(film(840), (0,165,78,height))
    # The curving tail crosses the feet's x range. Measure the actual foot
    # level with the tail tucked inside the rump, rather than counting it twice.
    raised=rig.film_pose(840)
    align=224-rig.floor(rig.painted(rig.SEATED))
    feet=mask(rig.cells(replace(raised,tail=(raised.tail[0],)*len(raised.tail),alignment=align))).getbbox()
    assert left_tip[3] > feet[3] + 4
    assert solid_bounds(film(854), (35, 165, 140, height))[3] > 253
    assert solid_bounds(film(869), (0, 159, 110, 214))[0] < 51
    right = solid_bounds(film(875), (190, 145, 240, 210))
    assert right[2] > 205 and right[1] < 173
    curl = solid_bounds(film(884), (0, 140, 68, 200))
    assert curl[0] < 53 and curl[1] < 163

    def on_stage(sprite):
        stage = Image.new("RGB", sprite.size, "#cbd5c9")
        stage.paste(sprite, (0,0), sprite)
        return stage
    a = on_stage(sprites[hold["loopEnd"]])
    b = on_stage(sprites[hold["loopStart"]])
    assert max(ImageStat.Stat(ImageChops.difference(a,b)).mean) < 3.0
    for name, clip in motion["clips"].items():
        with Image.open(ASSETS / (name + ".png")) as sheet:
            seated = cel(sheet, motion["columns"], clip["frames"][-1]["i"], size, size)
            assert seated.tobytes() == sprites[0].crop((0,0,size,size)).tobytes()
            assert sprites[0].crop((0,size,size,height)).getbbox() is None
    print("Film poses, alternating forepaws, face clearance, tail continuity and all release rows passed.")


if __name__ == "__main__":
    main()
