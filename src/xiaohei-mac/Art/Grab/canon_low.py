"""Low drop from the car-door shot in episode 5, 《唷》.

low-cels.json contains ordered body, eye, ear, tail and chin contours measured
in original frames 2216–2228 (24 fps), then registered to the landing paw.
The shot is not mirrored. The car, cast shadow and grass are excluded.
The facing changes from a downward near-front view to a three-quarter left.
"""
import json
from pathlib import Path
from functools import lru_cache

from PIL import ImageChops, ImageDraw
import bake

CELS = json.loads(Path(__file__).with_name('low-cels.json').read_text())
EXPOSURES = ((0,'released'),(4,'2216'),(7,'2218'),(10,'2220'),(13,'2222'),
             (15,'2224'),(16,'2226'),(18,'2228'),(25,'seated'))
S = bake.S
FUR = (1,0,1)
INK = bake.INK
WHITE = (255,255,248)
INNER_EAR = (194,201,142)


def between(a,b,t):
    if isinstance(a,list):
        return [between(v,w,t) for v,w in zip(a,b)]
    return a+(b-a)*t


def spline(points, closed):
    """Round the contour without adding marks at the corners or limb roots."""
    p = points if closed else [points[0],*points,points[-1]]
    n = len(points)
    dense = []
    for pos in range(n if closed else n-1):
        i = pos if closed else pos+1
        a,b,c,d = (p[j%len(p)] for j in (i-1,i,i+1,i+2))
        for t in (0,.25,.5,.75):
            h = t*t*(3-2*t)
            dense.append(tuple((b[j]*(1-h)+c[j]*h+.43*t*(1-t)**2*(c[j]-a[j])-
                                .43*t*t*(1-t)*(d[j]-b[j])) for j in range(2)))
    if not closed:
        dense.append(points[-1])
    return bake.scaled(dense)


def fill(d,points,color):
    d.polygon(spline(points,True),fill=color)


def pen(d,points,width,color,closed=False):
    p=spline(points,closed)
    if closed: p.append(p[0])
    d.line(p,fill=color,width=max(1,round(width*S)),joint='curve')


def draw(p, ink_scale):
    im=bake.blank()
    d=ImageDraw.Draw(im)
    # Draw the tail behind the body. Its root is never visible above the rump.
    t=spline(p['tail'],False)
    radius=p['radius']
    for col,r in ((INK,radius),(FUR,max(1,radius-2))):
        d.line(t,fill=col,width=round(2*r*S),joint='curve')
        for x,y in (t[0],t[-1]):
            d.ellipse((x-r*S,y-r*S,x+r*S,y+r*S),fill=col)
    fill(d,p['body'],FUR)
    pen(d,p['body'],3.1*ink_scale,INK,True)
    for ear in p['ears']:
        fill(d,ear,INNER_EAR)
    # Restrict contour ink to fur, particularly on the small figure as it
    # turns from the facing-down drawing toward the seated drawing.
    marks=bake.blank()
    md=ImageDraw.Draw(marks)
    for line in p['legs']:
        pen(md,line,p['leg_strength']*1.75*ink_scale,INK)
    marks.putalpha(ImageChops.multiply(marks.getchannel('A'),im.getchannel('A')))
    im.alpha_composite(marks)
    d=ImageDraw.Draw(im)
    for line in p['seams']:
        pen(d,line,3.0*ink_scale,INK)
    closed=p['lid']
    for eye,pupil,lid in zip(p['eyes'],p['pupils'],p['lids']):
        if closed < .995:
            fill(d,eye,WHITE)
            pen(d,eye,2.35*ink_scale*(1-closed),INK,True)
            fill(d,pupil,FUR)
            pen(d,pupil,1.75*ink_scale*(1-closed),INK,True)
        if closed>.01:
            pen(d,lid,2.6*closed,INK)
    if p['mouth_amount']>.035:
        fill(d,p['mouth'],bake.PALE)
        pen(d,p['mouth'],1.75*p['mouth_amount'],INK,True)
    return bake.sticker(im)


@lru_cache(maxsize=26)
def render_frame(i):
    if not 0<=i<=25: raise ValueError(i)
    if i==0 or i==25:
        return bake.render(bake.HELD if i==0 else bake.SIT)
    right=next(j for j in range(1,len(EXPOSURES)) if EXPOSURES[j][0]>=i)
    a,first=EXPOSURES[right-1];b,last=EXPOSURES[right]
    u=(i-a)/(b-a)
    if first=='2228':u=bake.smooth(u)
    p={k:between(v,CELS[last][k],u) for k,v in CELS[first].items()}
    if first=='2228' or last=='2228':
        # The upper eyelid overhangs the pupil on the camera-facing right eye.
        # The left eye is foreshortened. Its tiny white wedge stays on the
        # inside of the profile, yielding two asymmetric crescents.
        amount=1-u if first=='2228' else u
        for name in ('eyes','pupils'):
            for eye in p[name]:
                for j,(x,y) in enumerate(eye):
                    eye[j]=[x+2.8*amount, y+1.25*amount]
    # Two toe pads take the weight in succession. Keep their soles on the
    # same horizontal edge throughout the head dip and the delayed tail swing.
    if 10<=i<=18:
        for start,end in ((45,63),(70,88)):
            for j in range(start,end):
                x,y=p['body'][j]
                if y>=217.8:
                    y=min(220.8,217.8+(y-217.8)*1.6)
                    if i==10 and start==45:y-=3.8
                    p['body'][j]=[x,y]
        # The front legs almost meet but retain their small toe cleft when
        # viewed at half size. The ledge does not carry the chin.
        for j in range(54,73):
            x,y=p['body'][j]
            clearance=max(0,1-abs(j-63)/10)
            p['body'][j]=(x,y-6.5*clearance)
    # The tail moves in front view from screen-left behind the back. Follow
    # that hidden arc to the 09 seated tail instead of sweeping across the face.
    if first=='released':
        for j,(x,y) in enumerate(p['tail']):
            p['tail'][j]=(x+31*4*u*(1-u)*j/15,y-8*4*u*(1-u)*j/15)
    if first=='2228':
        s=bake.smooth(u)
        for j,(x,y) in enumerate(p['tail']):
            p['tail'][j]=(x+39*4*s*(1-s)*j/15,y+33*4*s*(1-s)*j/15)
    strength={'released':1-u,'2228':u if last=='seated' else 0}.get(first,0)
    return draw(p,1+.6*strength)
