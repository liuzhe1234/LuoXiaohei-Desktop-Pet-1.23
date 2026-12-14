"""Camera registration and head contours from the front view in ep691033.

Drawing coordinates refer to the 184 by 178 reference crop at (0, 222).
The eight points start at the crown and proceed clockwise to the far brow.
The same camera maps every part of a cel, including its two eye drawings.
"""
import json
import math
from pathlib import Path
from functools import lru_cache

from PIL import ImageDraw, ImageFilter

import bake as ink


# The grip and the 09 shoulders provide the common registration for the shot.
# The first group leans over the grip. Later the neck straightens under it.
# Entries give the on-screen anchor for film (73,90), torso roll and neck offset.
SCALE = 3.00
REGISTRATION = {
    828:(104,128,-6,3,1), 830:(104,128,-7,3,1), 832:(104,128,-6,3,1),
    835:(104,128,-6,3,1), 837:(104,130,0,0,0), 839:(104,130,0,0,0), 841:(104,130,0,0,0),
    843:(108,138,-1,0,0), 845:(108,138,-1,0,0), 847:(108,138,-1,0,0),
    849:(110,140,-2,0,0), 851:(110,140,0,0,0), 854:(110,140,0,0,0),
    865:(110,140,0,0,0), 867:(110,145,1,0,0), 870:(110,152,1,0,0),
    871:(110,152,1,0,0), 873:(110,148,1,0,0), 875:(110,148,1,0,0),
    879:(110,148,1,0,0), 884:(110,148,1,0,0)
}


def point(frame,x,y):
    cx,cy,roll,nx,ny=REGISTRATION[frame]
    # Undo the common final body rotation and translation once, so the film's
    # head tilt is never counted twice. A held cel lifts 6 px and aligns -5 px.
    dx=cx+(x-73)*SCALE-111
    dy=cy+(y-90)*SCALE+5-170
    a=math.radians(roll)
    return (111+dx*math.cos(a)-dy*math.sin(a)-nx,
            170+dx*math.sin(a)+dy*math.cos(a)+6-ny)


DOWN = ((84,66.5),(101,70),(107,87),(101,100),(84,104.6),(68,100),(62,87),(67,72))
CRANIA = {
    828:DOWN,
    830:((83,67),(99.5,70.6),(105.7,87),(101.1,99.4),(83.5,104.8),(67.4,101.2),(61.7,87),(66.6,72.5)),
    832:((82.5,67.2),(98.7,71.0),(105.8,88),(101.5,100.4),(82.2,105),(66.8,101),(61,87),(66,73.2)),
    835:((86.3,64),(101.5,68.1),(107.1,84),(102.3,99.1),(85,103.6),(68.8,98.8),(63.2,84.4),(69.6,70.8)),
    837:((79.1,53.1),(94,56.7),(101,72.6),(97.1,86.6),(78.3,91.3),(62.5,86.7),(57.2,71.6),(63.4,58.9)),
    839:((79.5,53.2),(94,56.4),(101,72.8),(97.2,86.6),(78.6,91.6),(61.7,86.7),(56.5,73.1),(62.5,58.7)),
    841:((79,54.2),(94.1,58.2),(101.2,73.9),(97.6,87.1),(78.2,92.2),(62.2,87.9),(56.8,74.3),(63.2,59.4)),
    843:((78.5,59.3),(94.6,64),(101.2,80.3),(96.7,92.6),(79.8,96.8),(63,93),(57.6,79.7),(63.6,64.7)),
    845:((78,59.4),(94.5,63.6),(101.1,80.4),(96.2,92.7),(79.5,97),(62.7,92.5),(57.2,79.6),(63.5,64.4)),
    847:((77.2,59.8),(94.1,64.1),(100.8,80.6),(96.2,93),(79.5,97.4),(62.3,93),(56.7,80),(62.3,65)),
    849:((76.8,52.6),(93.5,57.9),(100,74.2),(95.5,86.9),(79,91.2),(61,88),(53.5,74.3),(59.3,58.7)),
    851:((75.6,52.7),(93.3,58.7),(100.3,74.6),(95.3,87.2),(78.5,91.5),(60.5,88.3),(54.1,74.8),(59.3,58.6)),
    854:((77.8,52.8),(92.3,57.7),(101,74.2),(97.3,86.7),(79,91.7),(61.3,88.2),(55.5,74.7),(60.4,60.0)),
    865:((76,52.7),(93,58.2),(101.2,74.4),(97.3,86.6),(78.8,92.0),(60,87.6),(53.0,74.9),(59.0,59.1)),
    867:((75.1,51.6),(89.6,53.1),(96.7,70.6),(92.4,84),(75.2,90.8),(56.5,87.8),(50.2,74.1),(55.5,57.9)),
    870:((73.5,49.8),(88.2,53.1),(95.5,69.5),(92.6,81.9),(73.6,90.5),(55.6,86.8),(49.5,72.9),(54.5,57.1)),
    871:((73.8,49.7),(88.3,52.3),(95.8,69.0),(93.1,81.6),(73.7,90.3),(55.8,86.6),(49.0,72.3),(54.3,56.9)),
    873:((72.6,50.0),(89.2,53.7),(95.2,69.3),(91.1,82.5),(72.1,90.0),(55.0,86.5),(48.3,73.8),(53.5,57.8)),
    875:((73.5,49.8),(87.2,52.5),(94.8,68.0),(90.6,81.4),(71.4,89.4),(54.1,86.1),(47.7,73.1),(53.1,57.4)),
    879:((73.5,50.0),(87,52.3),(94.3,68.9),(89.6,81.7),(70.6,89.0),(53.8,85.8),(47.5,72.5),(53.7,55.6)),
    884:((73.5,50),(87,52.3),(94.3,68.8),(89.6,81.7),(70.8,89.0),(53.8,85.8),(47.5,72.5),(53.7,55.6))
}
# Each ear has an upper attachment, tip, and lower attachment, followed by the
# amount of visible pinna. A turned-away ear can lie entirely behind the crown.
EARS = {
    828:((84,69,70,57.5,64,80,0),(97,72,115,70,106,94,0)),
    830:((83,69,69,58,63,80,0),(98,73,115,73,104,97,0)),
    832:((82,69,68,58.5,63,80,0),(97,74,115,74,103,98,0)),
    835:((88,66,80,55.5,65,79,0),(97,71,108,63,107,89,0)),
    837:((66,58,44,63,59,85,1),(76,62,78,59,85,64,0)),
    839:((63,59,46,80,60,86,1),(76,62,78,59,85,64,0)),
    841:((63,60,45.5,74,59,85.5,1),(76,63,78,60,85,65,0)),
    843:((73,62,54.5,53.2,57.5,80.5,1),(86,63,96,54.5,101.4,75,0)),
    845:((74,61,56,53,57.0,80,1),(85.8,62,96,55,101,77,0)),
    847:((72,61,59.0,53.1,56.8,82,1),(84.9,62,94.9,55.1,100.7,77.2,0)),
    849:((67,57,42.8,65.6,55.7,81.0,1),(71,55,74,47.3,91,57.6,0)),
    851:((66,57,43.6,59.7,55.8,81.1,1),(70,55,75.2,46.2,91,57.6,0)),
    854:((67,57.5,44.1,57.4,56.7,81.4,1),(73,55,77,45.6,89.8,56.4,0)),
    865:((70,54.4,60.1,47,53,67.5,0),(87,57,96.2,48.5,101.1,71,0)),
    867:((69,53.5,58.6,46.5,50.3,67.5,0),(79.8,52,100,49.4,96,72,1)),
    870:((65.5,53,50.5,52,48.9,70.2,0),(75.9,51.6,87.6,42.4,94.7,61,1)),
    871:((65.5,53,51.4,51.5,49.0,69,0),(76.6,51.3,87.3,41.9,94.7,61,1)),
    873:((66,53.4,52.6,51.7,48.6,69,0),(75,52,96.5,45.3,95.4,67.2,1)),
    875:((64,52.7,53.5,51.2,48.2,67,0),(77.7,51,99.6,49.3,94.9,69.9,1)),
    879:((64,52.8,53.3,51.8,48.1,66.5,0),(77.2,50.5,100.3,54.2,94.7,71.4,1)),
    884:((64,52.8,53.3,51.8,48.1,66.5,0),(77.2,50.5,100.3,54.2,94.7,71.4,1))
}
# Bounded by the lip in the movie crop. Teeth share the head's uniform scale.
BITES = {
    837:(81.22,73.08,11.52,5.06,-1),839:(81.14,72.99,11.6,4.96,-1),
    841:(80.63,73.91,12.1,5.38,-1),867:(75.1,80.1,10.5,8.6,-15),
    870:(75.13,80.21,11.3,5.91,-22),871:(75.16,80.2,11.33,5.91,-22),
    873:(73.58,76.48,12.85,6.72,-24),875:(71.98,73.87,13.15,7.56,-30),
    879:(71.28,73.03,13.12,7.77,-31),884:(71.31,73.12,13.10,7.78,-32)
}
QUIET={849:(82.8,71.0),851:(83.2,85.4),854:(83.4,86.3)}


def _ear(frame,values):
    return (*point(frame,*values[:2]),*point(frame,*values[2:4]),
            *point(frame,*values[4:6]),values[6])


@lru_cache(maxsize=None)
def contour(frame):
    return tuple(point(frame,*p) for p in CRANIA[frame])


def forms(frame):
    hull=tuple(v for pair in contour(frame)[::2] for v in pair)
    left,right=(_ear(frame,ear) for ear in EARS[frame])
    if frame in BITES:
        x,y,rx,ry,angle=BITES[frame]
        mouth=(*point(frame,x,y),rx*SCALE,ry*SCALE,angle+REGISTRATION[frame][2],1,0)
    else:
        x,y=QUIET.get(frame,CRANIA[frame][4])
        radius=1.65 if frame in QUIET else 0.
        mouth=(*point(frame,x,y),radius,radius*.65,0,0,0)
    return hull,left,right,mouth


def _skull_loop(expression,frames,base_hull):
    tx,ty,rx,ry,bx,by,lx,ly=base_hull
    # Matching stations on the resting 09 head allow every film cel to open
    # continuously back into the same resting forehead, cheeks and chin.
    base=((tx,ty),(tx+.72*(rx-tx),ty+.27*(ry-ty)),(rx,ry),
          (bx+.7*(rx-bx),by-.28*(by-ry)),(bx,by),
          (bx+.72*(lx-bx),by-.27*(by-ly)),(lx,ly),
          (tx+.72*(lx-tx),ty+.27*(ly-ty)))
    active=[(contour(f),w) for f,w in zip(frames,expression) if w]
    weight=sum(w for _,w in active)
    loop=[tuple((1-weight)*p[j]+sum(c[i][j]*w for c,w in active) for j in (0,1))
          for i,p in enumerate(base)]
    return loop


def _segments(loop):
    segs=[]
    for i,a in enumerate(loop):
        p,b,c=loop[i-1],loop[(i+1)%len(loop)],loop[(i+2)%len(loop)]
        c1=tuple(a[k]+(b[k]-p[k])/6 for k in (0,1))
        c2=tuple(b[k]-(c[k]-a[k])/6 for k in (0,1))
        segs.append((c1,c2,b))
    return segs


# The short, nearer chin rolls toward the right cheek during the second effort.
# These are the visible underside of the head and its separate cheek crease.
JAW_CELS=json.loads(Path(__file__).with_name('held_jaw_cels.json').read_text())
FOLDS={
    837:((61.8,84.7),(65,87.1),(68.5,88.4),(70.0,88.7)),
    839:((61.5,85.2),(64.7,87.0),(68,88.6),(69.8,88.8)),
    841:((61.8,86.1),(65.1,88.1),(68.7,89.4),(70.1,89.7)),
    843:((62,89.8),(66,93.4),(69.4,94.7),(71.2,95.0)),
    845:((62,90.3),(65.4,93.3),(69.5,94.9),(71.2,95.2)),
    847:((62,91.0),(65.7,93.8),(69.6,95.0),(71.5,95.3)),
    849:((60,86.3),(65.4,89.6),(71.6,90.9),(79.1,90.5)),
    851:((61.5,87.3),(67.8,90.1),(74.7,90.9),(81.9,90.4)),
    854:((63,87.6),(68.5,89.9),(76.1,90.9),(82.2,90.5)),
    865:((64,89.8),(68.8,91.0),(74.6,91.4),(80.5,91.0)),
    867:((60.7,88.2),(65.4,89.4),(72.9,90.2),(77.5,89.9)),
    870:((59.8,88.2),(64.2,89.5),(69.8,90.0),(76.2,89.6)),
    871:((59.8,88.2),(64.2,89.5),(69.8,90.0),(76.2,89.6)),
    873:((56.8,86.9),(62.6,88.6),(70.6,88.9),(74.8,88.3)),
    875:((56.8,87.4),(62.7,88.8),(68.9,88.9),(74.5,87.8)),
    879:((57,87.4),(62.8,88.5),(68.6,88.6),(74,87.4)),
    884:((57,87.4),(62.8,88.5),(68.6,88.6),(74,87.4))
}


def _lower_cheek(loop):
    segments=_segments(loop)
    samples=[]
    for i in (3,4):
        arc=ink.bez(loop[i],*segments[i],6)
        samples.extend(arc[1:] if samples else arc)
    return samples


@lru_cache(maxsize=None)
def _jaw_sample(frame):
    if str(frame) in JAW_CELS:
        return tuple(point(frame,*p) for p in JAW_CELS[str(frame)])
    return tuple(_lower_cheek(contour(frame)))


def _rounded_path(points):
    # Local chord lengths keep the long cheek from pulling the short chin tip
    # into a loop where the film contour turns sharply back behind the muzzle.
    path=[points[0]]
    def tangent(p,q):
        length=max(.001,math.dist(p,q))
        return tuple((v-u)/length for u,v in zip(p,q))
    for i,(a,b) in enumerate(zip(points,points[1:])):
        t1=tangent(points[max(0,i-1)],b)
        t2=tangent(a,points[min(len(points)-1,i+2)])
        length=math.dist(a,b)/3
        c=tuple(v+d*length for v,d in zip(a,t1))
        d=tuple(v-t*length for v,t in zip(b,t2))
        path.extend(ink.bez(a,c,d,b,6)[1:])
    return path


def _paint_seam(painter,path,color,widths):
    for i,(a,b) in enumerate(zip(path,path[1:])):
        width=widths[i]
        if width<.32: continue
        painter.line(ink.scaled([a,b]),fill=color,width=max(1,round(width*ink.S)))
        x,y=ink.scaled([b])[0]
        radius=width*ink.S*.5
        painter.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color)


def draw_skull(layer,expression,frames,base_hull):
    loop=_skull_loop(expression,frames,base_hull)
    active=[(f,w) for f,w in zip(frames,expression) if w]
    rest=max(0.,1-sum(expression))
    neutral=_lower_cheek(_skull_loop((),(),base_hull))
    jaw=[tuple(rest*p[j]+sum(w*_jaw_sample(f)[i][j] for f,w in active)
               for j in (0,1)) for i,p in enumerate(neutral)]
    # Draw the whole coat as a single shape; the short internal crease ends
    # inside it, which lets the chin project independently of the round cheek.
    loop[3],loop[5]=jaw[0],jaw[-1]
    outer=[loop[5]]
    segments=_segments(loop)
    for i in (5,6,7,0,1,2):
        outer.extend(ink.bez(loop[i],*segments[i],18)[1:])
    lower=_rounded_path(jaw)
    painter=ImageDraw.Draw(layer)
    painter.polygon(ink.scaled(outer+lower[1:]),fill=ink.BLACK)
    painter.line(ink.scaled(outer),fill=ink.INK,width=round(3.5*ink.S),joint='curve')
    widths=[]
    for i in range(len(lower)-1):
        u=i/(len(lower)-1)
        middle=1-math.exp(-((u-.49)/.29)**4)
        widths.append(1.65+1.85*middle)
    _paint_seam(painter,lower,ink.INK,widths)
    visible=[(f,w) for f,w in active if f in FOLDS]
    strength=sum(w for _,w in visible)
    if strength:
        points=[tuple(sum(w*point(f,*FOLDS[f][i])[j] for f,w in visible)/strength
                      for j in (0,1)) for i in range(4)]
        line=_rounded_path(points)
        widths=[3.05*strength*math.sin(math.pi*(i+.5)/len(line))**.48
                for i in range(len(line)-1)]
        _paint_seam(painter,line,ink.INK,widths)


@lru_cache(maxsize=140)
def _face_mask(size,expression,frames,base_hull):
    loop=_skull_loop(expression,frames,base_hull)
    polygon=[loop[0]]
    for c1,c2,b in _segments(loop):
        polygon.extend(ink.bez(polygon[-1],c1,c2,b,15)[1:])
    matte=ink.blank('L')
    ImageDraw.Draw(matte).polygon(ink.scaled(polygon),fill=255)
    return matte.filter(ImageFilter.MinFilter(2*ink.S+1))


def face_mask(layer_size,expression,frames,base_hull):
    return _face_mask(tuple(layer_size),tuple(expression),tuple(frames),tuple(base_hull))


# These exposed inner-ear boundaries are independent of the outer tip. The
# film's pale pinna rolls around the near rim as it turns toward the viewer.
PINNA = {
    837:((47.0,65.2),(51.0,65.0),(56.0,67.2),(56.4,78.9),(52.0,74.7)),
    839:((47.9,79.0),(51.3,76.0),(55.4,74.2),(56.3,84.0),(51.0,81.9)),
    841:((47.3,74.2),(51.2,71.9),(56.1,71.2),(56.8,82.9),(50.6,78.6)),
    843:((56.6,56.6),(59.6,58.2),(62.1,64.1),(58.0,74.8),(56.9,75.8)),
    845:((56.8,56.3),(59.4,57.4),(62.5,63.4),(58.1,73.9),(56.9,74.1)),
    847:((59.6,56.1),(61.8,58.2),(63.3,63.1),(58.5,75.4),(57.9,76.3)),
    849:((44.6,66.6),(48.5,66.4),(53.7,65.6),(53.2,76.8),(53.6,79.0)),
    851:((45.0,61.2),(50.1,62.1),(55.4,64.0),(54.2,77.4),(50.0,72.8)),
    854:((46.4,59.4),(50.2,59.8),(56.1,62.8),(55.1,78.4),(50.8,71.9)),
    867:((97.8,52.0),(98.0,57.6),(96.0,67.8),(93.4,61.4),(91.5,57.4)),
    870:((86.4,44.3),(89.0,46.7),(92.6,58.0),(89.3,54.1),(86.4,52.9)),
    871:((86.9,44.7),(89.2,46.8),(92.7,58.1),(89.2,54.7),(86.5,53.2)),
    873:((93.8,47.9),(95.6,47.7),(94.6,64.2),(92.0,59.4),(88.8,54.8)),
    875:((97.1,51.5),(98.3,52.6),(95.0,66.7),(93.8,62.4),(90.9,56.3)),
    879:((98.7,55.3),(98.5,59.8),(94.7,68.9),(93.3,63.6),(90.6,57.0)),
    884:((98.7,55.3),(98.5,59.8),(94.7,68.9),(93.3,63.6),(90.6,57.0))
}


def _lerp(a,b,f):
    return tuple(ink.mix(x,y,f) for x,y in zip(a,b))


def _ear_polygons(form,tip_roundness):
    a,t,b=(form[0:2],form[2:4],form[4:6])
    # Round the postures' differently foreshortened tips with a transverse arc.
    previous=_lerp(t,a,min(.38,tip_roundness/max(1.,math.dist(t,a))))
    following=_lerp(t,b,min(.38,tip_roundness/max(1.,math.dist(t,b))))
    contour=(a,_lerp(a,previous,.63),previous,_lerp(previous,t,.64),
             _lerp(t,following,.22),following,_lerp(following,b,.56),b)
    inner_a=_lerp(t,a,.20)
    inner_b=_lerp(t,b,.18)
    inner=(inner_a,_lerp(t,a,.72),_lerp(a,b,.61),_lerp(t,b,.77),inner_b)
    return contour,inner


EAR_RIMS=json.loads(Path(__file__).with_name('held_ear_cels.json').read_text())


@lru_cache(maxsize=None)
def _ear_sample(frame,side,neutral):
    if frame is None:
        outer,inner=_ear_polygons(neutral,8)
        return (*outer[:7],_lerp(outer[6],outer[7],.5),outer[7]),inner,neutral[-1]
    form=_ear(frame,EARS[frame][side])
    _,inside=_ear_polygons(form,10)
    contour=tuple(point(frame,*p) for p in EAR_RIMS[str(frame)][side])
    if form[-1] and frame in PINNA:
        inside=tuple(point(frame,*p) for p in PINNA[frame])
    return contour,inside,form[-1]


def draw_ears(layer,expression,frames,base):
    rest=1-sum(expression)
    for side in (0,1):
        neutral=tuple(base[side+1])
        samples=[(_ear_sample(f,side,neutral),w) for f,w in zip(frames,expression) if w]
        if rest>0: samples.append((_ear_sample(None,side,neutral),rest))
        def blend(part):
            return [tuple(sum(w*record[part][i][j] for record,w in samples) for j in (0,1))
                    for i in range(len(samples[0][0][part]))]
        outer=blend(0)
        ink.skin(layer,outer[0],_segments(outer),width=3.7)
        opening=sum(record[2]*w for record,w in samples)
        if opening>.04:
            patch=blend(1)
            center=tuple(sum(p[j] for p in patch)/len(patch) for j in (0,1))
            patch=[_lerp(center,p,opening) for p in patch]
            ink.skin(layer,patch[0],_segments(patch),fill=(197,199,97),outline=(126,117,66),width=.7)
