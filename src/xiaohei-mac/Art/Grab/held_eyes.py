"""Eye drawings from the actual held-shot exposures, in source film coordinates.

Each open eye stores its visible aperture, the exposed pupil, and the exposed
white. Each closed eye stores the ridge of the painted crease. All are carried
by the same head transform as the muzzle and ears. Cel 0 is the 09 resting art.
"""
import json
import math
from functools import lru_cache
from bisect import bisect_right
from pathlib import Path

from PIL import ImageDraw

import bake as ink
import held_cranium

CELS = json.loads(Path(__file__).with_name('held_eye_cels.json').read_text())
PARTS = ('aperture', 'pupil', 'white')
WHITE = (252,252,248)
CREASE = (91,61,44)


def _along(seam,u):
    t = min(1.,max(0.,u))*(len(seam)-1)
    i = min(len(seam)-2,int(t))
    return tuple(ink.mix(a,b,t-i) for a,b in zip(seam[i],seam[i+1]))


def _closed(seam,template):
    # Both edges of the slit, the pupil and the white meet at one seam.
    # The iris stays at its own horizontal position as the upper lid drops.
    lo = min(x for x,y in template['aperture'])
    hi = max(x for x,y in template['aperture'])
    return [[_along(seam,(x-lo)/(hi-lo)) for x,y in template[key]] for key in PARTS]


@lru_cache(maxsize=None)
def _cel(frame):
    cel = CELS[str(frame)]
    eyes = []
    for i in range(2):
        if 'eyes' in cel:
            parts = [cel['eyes'][i][key] for key in PARTS]
            opening = 1.
            aperture = parts[0]
            # Upper rim alone turns into the visible lid line on full closure.
            seam = [_along(aperture[:len(aperture)//2+1],u/12) for u in range(13)]
        else:
            seam = cel['lids'][i]
            # Collapse from the nearest filmed open-eye pose of this head turn.
            neighbor = 854 if frame < 867 else 870
            parts = _closed(seam,CELS[str(neighbor)]['eyes'][i])
            opening = 0.
        shapes = parts + [seam]
        if frame:
            shapes = [tuple(held_cranium.point(frame,x,y) for x,y in pts) for pts in shapes]
        eyes.append((opening,shapes))
    return eyes


def pose(frames,weights):
    samples = [(_cel(frame),w) for frame,w in zip(frames,weights) if w>1e-10]
    rest = max(0.,1-sum(w for _,w in samples))
    if rest>1e-10:
        samples.append((_cel(0),rest))
    if len(samples)==1:
        return samples[0][0]
    eyes = []
    for i in range(2):
        active = [(eyes[i],w) for eyes,w in samples]
        opening = sum(eye[0]*w for eye,w in active)
        shapes = []
        for k in range(4):
            points = []
            for column in zip(*(eye[1][k] for eye,w in active)):
                points.append(tuple(sum(p[j]*w for p,(_,w) in zip(column,active))
                                    for j in range(2)))
            shapes.append(points)
        eyes.append((opening,shapes))
    return eyes


def anchors(eyes):
    result = []
    for opening,(aperture,pupil,white,seam) in eyes:
        # Same order as the source 09 registration landmarks.
        centre = tuple(sum(p[j] for p in pupil)/len(pupil) for j in range(2))
        result.extend((aperture[0],aperture[len(aperture)//2],
                       min(aperture,key=lambda p:p[1]),max(aperture,key=lambda p:p[1]),centre))
    return result


def _seam(draw,points,width):
    # One tapered brushstroke. Separate round caps at every sample leave
    # bumps along the shallow lower lid at the desktop display size.
    upper,lower=[],[]
    for i,(x,y) in enumerate(points):
        a,b=points[max(0,i-1)],points[min(len(points)-1,i+1)]
        dx,dy=b[0]-a[0],b[1]-a[1]
        length=max(.001,math.hypot(dx,dy))
        t=i/(len(points)-1)
        radius=.5*width*(.17+.83*math.sin(math.pi*t)**.55)
        nx,ny=-dy*radius/length,dx*radius/length
        upper.append((x+nx,y+ny))
        lower.append((x-nx,y-ny))
    draw.polygon(ink.scaled(upper+lower[::-1]),fill=CREASE)


def _area(curve):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(curve,curve[1:]+curve[:1])))*.5


def _fair(points):
    # Equal arc-length sampling avoids treating the original film pixel corners
    # as new drawing vertices. A symmetric filter rounds the ink at subpixel
    # scale, then restores the area of the measured colour patch.
    curve=list(points)
    source_area=_area(curve)
    ends=[0.]
    for a,b in zip(curve,curve[1:]+curve[:1]):
        ends.append(ends[-1]+math.dist(a,b))
    count=max(36,math.ceil(ends[-1]/1.1))
    q=[]
    for i in range(count):
        d=ends[-1]*i/count
        j=min(len(curve)-1,bisect_right(ends,d)-1)
        a,b=curve[j],curve[(j+1)%len(curve)]
        u=(d-ends[j])/max(1e-8,ends[j+1]-ends[j])
        q.append((ink.mix(a[0],b[0],u),ink.mix(a[1],b[1],u)))
    step=ends[-1]/count
    sigma=min(2.3,max(.15,source_area**.5*.12))
    radius=max(1,math.ceil(sigma*2.6/max(.01,step)))
    kernel=[(j,math.exp(-.5*(j*step/sigma)**2)) for j in range(-radius,radius+1)]
    weight=sum(w for j,w in kernel)
    fair=[tuple(sum(w*q[(i+j)%count][axis] for j,w in kernel)/weight for axis in range(2))
          for i in range(count)]
    factor=math.sqrt(source_area/max(.001,_area(fair)))
    cx,cy=(sum(p[axis] for p in fair)/count for axis in (0,1))
    return [(cx+(x-cx)*factor,cy+(y-cy)*factor) for x,y in fair]


def draw(layer,eyes):
    painter=ImageDraw.Draw(layer)
    for opening,(aperture,pupil,white,seam) in eyes:
        if opening<.018:
            _seam(painter,seam,4.30)
            continue
        outer=ink.scaled(_fair(aperture)); iris=ink.scaled(_fair(pupil))
        # The iris and sclera follow the film's exposed areas. Reserve an outer
        # rim against the black coat and a narrower rim between white and iris.
        # A single thin outline disappears as the cat shrinks to desktop size.
        painter.polygon(outer,fill=ink.INK)
        rim=ink.mix(3.,7.2,opening)
        painter.line(outer+outer[:1],fill=ink.INK,width=round(rim*ink.S),joint='curve')
        painter.polygon(ink.scaled(_fair(white)),fill=WHITE)
        iris_rim=ink.mix(1.6,4.8,opening)
        painter.line(iris+iris[:1],fill=ink.INK,width=round(iris_rim*ink.S),joint='curve')
        painter.polygon(iris,fill=ink.BLACK)
