"""Match the planted 09 drawing to the first stride without a hard cut."""
from math import cos, pi, radians, sin

from PIL import Image, ImageChops, ImageFilter, ImageMorph

from approach import deform, smooth, without_sticker
from cat import EAR, INK, MOUTH, WHITE


ERODE=ImageMorph.MorphOp(op_name='erosion8')
DILATE=ImageMorph.MorphOp(op_name='dilation8')
MASK=[0]*128+[255]*128
DISTANCE_STEP=[0]*128+[10]*128
CONTOUR_SCALE=2


def stride_blend(index):
    return smooth(index/7)


def _distance(mask):
    mask=mask.resize((mask.width*CONTOUR_SCALE,mask.height*CONTOUR_SCALE),Image.Resampling.LANCZOS)
    inside=outside=mask.point(MASK)
    field=Image.new('L',mask.size)
    for _ in range(12):
        field=ImageChops.add(field,inside.point(DISTANCE_STEP))
        field=ImageChops.add(field,outside.point(DISTANCE_STEP))
        inside=ERODE.apply(inside)[1]
        outside=DILATE.apply(outside)[1]
    return field


def _fields(image):
    r,g,b,alpha=without_sticker(image).split()
    ink=r.point(lambda v:255 if v>=38 else 0)
    white=b.point(lambda v:255 if v>=183 else 0)
    ear=ImageChops.subtract(g,b).point(lambda v:255 if v>=38 else 0)
    muzzle=ImageChops.subtract(b,r).point(lambda v:255 if v>=12 else 0)
    return [_distance(alpha),*(_distance(ImageChops.multiply(mask,alpha))
                               for mask in (ink,white,ear,muzzle))]


def _ink_between(a,b,u):
    # Interpolate the outline and color boundaries, then paint once. This
    # keeps one solid cheek, pupil and wrist through the change of drawing.
    fields=[Image.blend(x,y,u) for x,y in zip(_fields(a),_fields(b))]
    # A narrow wrist stroke can lose a fraction of its width when the two
    # source contours are at different angles. Retain the line in the lower
    # part of the drawing and taper the correction away from both endpoints.
    width,height=fields[0].size
    wrist_ink=Image.new('L',(1,height))
    strength=12*sin(pi*u)**2
    wrist_ink.putdata([round(strength*smooth((y/CONTOUR_SCALE-169)/15)) for y in range(height)])
    fields[1]=ImageChops.add(fields[1],wrist_ink.resize((width,height)))
    masks=[f.point(lambda v:max(0,min(255,round(127.5+(v-120)*22))))
           .resize(a.size,Image.Resampling.LANCZOS) for f in fields]
    alpha,*colors=masks
    figure=Image.new('RGBA',a.size,(0,0,0,255))
    for color,mask in zip((INK,WHITE,EAR,MOUTH),colors):
        figure.paste((*color,255),(0,0,*a.size),mask)
    figure.putalpha(alpha)
    edge=Image.new('RGBA',a.size,WHITE)
    edge.putalpha(alpha.point(lambda v:255 if v>=140 else 0)
                  .filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.42)))
    edge.alpha_composite(figure)
    return edge


def _register(layer,anchors):
    vectors=[(x,y,tx-x,ty-y) for (x,y),(tx,ty) in anchors]
    def shift(x,y):
        total=dx=dy=0.
        for ax,ay,vx,vy in vectors:
            w=1/((x-ax)**2+(y-ay)**2+36)**1.65
            total+=w
            dx+=w*vx
            dy+=w*vy
        # The tail passes behind the haunches during a turn. Do not drag it
        # along with the face or let it pull on a planted toe.
        damp=1-.9*smooth((x-150)/65)*smooth((y-173)/28)
        return damp*dx/total,damp*dy/total
    return deform(layer,shift)


def ready_drawing(planted,drawn,key,marks,old_head,old_eye,new_eye,u):
    if u==0:
        return planted
    if u==1:
        return drawn
    roll=radians(key['roll'])
    c,s=cos(roll),sin(roll)
    def head(x,y):
        x,y=x-113,y-154
        return 113+key['hx']+c*x-s*y,154+key['hy']+s*x+c*y

    pairs=[(tuple(old_eye[i:i+2]),tuple(new_eye[i:i+2])) for i in (1,6,10,15)]
    ear=key['ear']
    near=ear+key['near_ear']
    yaw=key['yaw']
    pairs.extend([
        (old_head(105,85),head(105,85)),(old_head(66,27),head(67+ear*.5,25+ear*.7)),
        (old_head(192,49),head(190+near*.45,47+near)),(old_head(99,153),head(98+yaw*26,151)),
        (old_head(100,166),head(103+yaw*12,167)),((87,209),tuple(marks[0])),
        ((124,209),tuple(marks[1])),((146,198),(146+key['hip']+key['bx'],198+key['by'])),
        ((177,181),(min(185,max(166,key['tx'])),min(187,max(171,key['ty'])))),
    ])
    # Both drawings follow the same lean. The amount of redrawing does not
    # slow the first few positions and then make the head catch up in a rush.
    a=_register(planted,pairs)
    b=drawn
    intermediate=_ink_between(a,b,u)
    if u<.16:
        return Image.blend(a,intermediate,smooth(u/.16))
    if u>.84:
        return Image.blend(intermediate,b,smooth((u-.84)/.16))
    return intermediate
