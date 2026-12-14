"""Tail poses from the frontal film shot (ep691033, 828–889, 25 fps)."""
from bisect import bisect_right
from functools import lru_cache
from math import atan2, cos, dist, pi, radians, sin


# Signed angles measured from screen-down: negative points to the viewer's
# left. Each drawing records tangents at the rump, mid-tail and round tip.
# Crossing poses lead at the root and travel down the same length of tail.
# The broad blur in the film is represented by motion between exposures.
DRAWINGS = {
    828: (-94, -45, 79),
    830: (-99, -64, 22),
    832: (-81, -102, -86),
    835: (-63, -111, -168),
    837: (-33, -67, -142),
    839: (-20, -40, -122),
    841: (-27, -36, -75),
    843: (-99, -77, -9),
    845: (-84, -100, -85),
    847: (-68, -110, -157),
    849: (-70, -62, -67),
    850: (-66, -40, -20),
    851: (-60, -19, 26),
    854: (-69, -13, 34),
    864: (-69, -13, 34),
    867: (-68, -44, -8),
    869: (-91, -69, -88),
    870: (7, -55, -108),
    871: (48, -12, -115),
    872: (75, 27, -90),
    873: (84, 63, -30),
    874: (85, 88, 48),
    875: (72, 98, 130),
    877: (69, 101, 122),
    878: (46, 83, 118),
    879: (4, 55, 101),
    880: (-45, 34, 106),
    881: (-70, -15, 105),
    882: (-86, -60, 62),
    883: (-89, -99, -29),
    884: (-69, -111, -165),
    886: (-72, -116, -167),
    889: (-72, -116, -167),
}
FRAMES = tuple(DRAWINGS)
ROOT = (114., 183.)
LENGTH = 96.
SEGMENTS = 75


def slope(k, component):
    if k == 0 or k == len(FRAMES) - 1:
        return 0.
    a, b, c = FRAMES[k-1:k+2]
    before = (DRAWINGS[b][component] - DRAWINGS[a][component]) / (b-a)
    after = (DRAWINGS[c][component] - DRAWINGS[b][component]) / (c-b)
    if before * after <= 0:
        return 0.
    return 2 * before * after / (before+after)


def tangents(frame):
    k = bisect_right(FRAMES, frame) - 1
    if k < 0:
        return DRAWINGS[FRAMES[0]]
    if k == len(FRAMES) - 1:
        return DRAWINGS[FRAMES[-1]]
    a, b = FRAMES[k:k+2]
    u = (frame-a) / (b-a)
    smooth = u*u*(3-2*u)
    return tuple(
        (1-smooth)*va + smooth*vb
        + (b-a)*u*(1-u)*((1-u)*slope(k, i)-u*slope(k+1, i))
        for i,(va,vb) in enumerate(zip(DRAWINGS[a],DRAWINGS[b]))
    )


@lru_cache(maxsize=160)
def centreline(frame):
    a, m, b = tangents(frame)
    # A quadratic tangent field with these endpoint and midpoint directions
    # changes curvature smoothly, without a corner between articulated parts.
    control = 2*m-(a+b)/2
    x,y = ROOT
    path = [(x,y)]
    for i in range(SEGMENTS):
        u = (i+.5)/SEGMENTS
        angle = radians(a*(1-u)**2 + 2*control*(1-u)*u + b*u*u)
        x += sin(angle)*LENGTH/SEGMENTS
        y += cos(angle)*LENGTH/SEGMENTS
        path.append((x,y))
    return tuple(path)


def captured_pose(film_frame):
    path = centreline(film_frame)
    previous = centreline(film_frame-1)
    vx,vy = (b-a for a,b in zip(previous[-1],path[-1]))
    speed = dist(path[-1],previous[-1])
    impulse = min(.14, 3/max(1.,speed))
    return path, min(.10,speed/400), (vx*impulse,vy*impulse)


def link_angles(path):
    # Follow the tangent continuously over the tip curl, including the
    # upward-pointing tip of the stock drop and seated drawings.
    result=[]
    for (x,y),(nx,ny) in zip(path,path[1:]):
        angle = atan2(nx-x,ny-y)
        if result:
            angle = result[-1]+(angle-result[-1]+pi)%(2*pi)-pi
        result.append(angle)
    return result


def on_release(start, end, t, drift, elapsed):
    if t <= 0:
        return start
    if t >= 1:
        return end
    start_angles, end_angles = link_angles(start), link_angles(end)
    x,y = ((1-t)*a+t*b for a,b in zip(start[0],end[0]))
    path = [(x,y)]
    # The root adopts the destination first. The distal curve follows, so a
    # left/right change travels under the rump instead of shrinking at centre.
    for i,(aa,bb) in enumerate(zip(start_angles,end_angles)):
        u = (i+.5)/(len(start)-1)
        weight = t - .32*t*(1-t)*u
        size = (1-t)*dist(start[i],start[i+1])+t*dist(end[i],end[i+1])
        angle = aa+(bb-aa)*weight
        carry = drift[0]*cos(aa)-drift[1]*sin(aa)
        angle += .020*carry*u*sin(pi*elapsed)*(1-t)
        x += size*sin(angle)
        y += size*cos(angle)
        path.append((x,y))
    return tuple(path)


@lru_cache(maxsize=128)
def release_distances(start,end):
    # A curled tail travels much farther than a hanging tail on release.
    # Measure its actual arc so one falling cel never carries the whole sweep.
    distances=[0.]
    previous=start
    for i in range(1,25):
        t=i/24
        current=on_release(start,end,t,(0.,0.),t)
        travel=max(dist(a,b) for a,b in zip(previous[::3],current[::3]))
        distances.append(distances[-1]+travel)
        previous=current
    return tuple(distances)


def release_time(start,end,elapsed):
    travelled=release_distances(start,end)
    ease=elapsed*elapsed*(3-2*elapsed)
    target=travelled[-1]*(.82*elapsed+.18*ease)
    i=min(23,max(0,bisect_right(travelled,target)-1))
    width=travelled[i+1]-travelled[i]
    return (i+(target-travelled[i])/width)/24 if width>1.e-7 else elapsed
