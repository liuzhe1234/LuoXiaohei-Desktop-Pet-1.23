"""Nose and startle cels built from the original 09 drawing and planted paws."""
from math import cos, pi, radians, sin
from pathlib import Path
from typing import NamedTuple
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from cat import contour, curve, INK, BLACK, WHITE, MOUTH
from paws import foreleg

# Seconds, lateral reach, height, roll and ear tilt. A mouse hold reuses the
# first eleven sniff drawings, so their lowering motion stays unchanged.
PICKUP=[(.32,0,0,0,0),(.49,4,-4,-3,-4),(.65,12,4,3,2)]
SNIFF_RELEASE=1.91
FLINCH=[(.32,0,0,0,0),(.49,-19,-7,-6,12),(.65,-20,-6,-6,10),
        (.84,-13,2,-3,-5),(1.01,-11,1,-2,5),(1.25,-4,0,-1,-1),
        (1.48,0,0,0,0)]
SCALE=3

def smooth(value):
    x=max(0,min(1,value))
    return x*x*(3-2*x)


def ramp(t,start,end):
    return smooth((t-start)/(end-start))


def pulse(t,start,peak,end):
    return ramp(t,start,peak)*(1-ramp(t,peak,end))


class ApproachPose(NamedTuple):
    x:float=0
    y:float=0
    roll:float=0
    ear:float=0
    ear_bias:float=0
    chest_x:float=0
    chest_y:float=0
    muzzle:float=0
    tail:float=0

    def displace(self,x,y):
        tip=smooth((85-y)/58)
        c,s=cos(self.roll),sin(self.roll)
        dx,dy=x-107,y-144
        ear=self.ear+self.ear_bias*smooth(abs(x-110)/74)*(1 if x>110 else -1)
        return (self.x+(c-1)*dx-s*dy-ear*tip*(x-110)/100,
                self.y+s*dx+(c-1)*dy+ear*tip)

    def point(self,x,y):
        dx,dy=self.displace(x,y)
        return x+dx,y+dy


def track_pose(track,t,sign):
    t=max(track[0][0],min(t,track[-1][0]))
    a,b=next((a,b) for a,b in zip(track,track[1:]) if t<=b[0]+1e-8)
    u=ramp(t,a[0],b[0])
    reach,y,roll,ear=[x+(y-x)*u for x,y in zip(a[1:],b[1:])]
    return ApproachPose(reach*sign*.83,y,radians(roll*sign*.6),ear)


def release_time(name):
    return SNIFF_RELEASE if name.startswith('sniff') else FLINCH[-1][0]


def inhale(t):
    return pulse(t,.61,.83,1.05),pulse(t,1.06,1.29,1.53)


def approach_pose(name,t):
    sign=-1 if name.endswith('_left') else 1
    if not name.startswith('sniff'):
        return track_pose(FLINCH,t,sign)
    pickup_end=10*(SNIFF_RELEASE+.48)/57
    if t<=pickup_end:
        return track_pose(PICKUP,t,sign)
    a,b=inhale(t)
    lead_a,lead_b=inhale(t+.08)
    lag_a,lag_b=inhale(t-.07)
    crouch=ramp(t,.45,.71)*(1-ramp(t,1.43,1.79))
    watching=ramp(t,1.43,1.78)*(1-ramp(t,SNIFF_RELEASE,2.25))
    chest_x=sign*(4.3*crouch+3.0*lead_a+3.8*lead_b+1.35*watching)
    chest_y=3.8*crouch-1.9*lead_a-2.2*lead_b
    # The shoulders anticipate each reach. The neck follows, and the muzzle
    # and ears finish later. The second breath has a longer, stronger reach.
    pose=ApproachPose(
        .62*chest_x+sign*(1.35*crouch+3.8*a+5.5*b+1.1*watching),
        3.15*crouch-3.55*a-4.75*b+.8*watching,
        radians(sign*(1.65*crouch+2.7*a+3.7*b+.7*watching)),
        .35*crouch-.95*lag_a-1.25*lag_b,
        sign*(1.4*crouch+1.0*lag_a+1.25*lag_b),
        chest_x,chest_y,sign*(1.9*crouch+1.45*a+2.45*b),
        sign*(1.3*lag_a+2.25*lag_b)*(1-ramp(t,1.57,1.82)),
    )
    u=ramp(t,pickup_end,.60)
    if u<1:
        return ApproachPose(*(a+(b-a)*u for a,b in zip(track_pose(PICKUP,t,sign),pose)))
    return pose


def deform(layer,displace):
    def source(x,y):
        sx,sy=x,y
        for _ in range(4):
            dx,dy=displace(sx,sy)
            sx,sy=x-dx,y-dy
        return sx,sy
    grid={(x,y):source(x,y) for y in range(0,241,8) for x in range(0,241,8)}
    mesh=[((x,y,x+8,y+8),sum((grid[p] for p in [(x,y),(x,y+8),(x+8,y+8),(x+8,y)]),()))
          for y in range(0,240,8) for x in range(0,240,8)]
    return layer.transform(layer.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)


def bearing_layer(layer,dx,dy,tail=0):
    if not any((dx,dy,tail)):
        return layer
    def displacement(x,y):
        # Bend at the elbow. From the wrist to the toe the drawing remains
        # still, including the original outline around each planted paw.
        upper=smooth((182-y)/28)
        curl=tail*smooth((x-153)/27)*smooth((220-y)/34)
        return dx*upper-curl,dy*upper-.58*abs(curl)
    bent=deform(layer,displacement)
    # Resampling can round partially transparent ink even on an identity
    # patch. Keep the original pixels wherever the wrist is planted.
    wrist=(0,182,153 if tail else 240,240)
    bent.paste(layer.crop(wrist),wrist[:2])
    return bent

def shape_mask(start, segments):
    mask=Image.new('L',(240*SCALE,240*SCALE))
    pts=contour(start,segments)
    ImageDraw.Draw(mask).polygon([(round(x*SCALE),round(y*SCALE)) for x,y in pts],fill=255)
    return mask.resize((240,240),Image.Resampling.LANCZOS)

def outlined(mask):
    outline=Image.new('RGBA',mask.size)
    edge=Image.new('RGBA',mask.size,INK);edge.putalpha(mask)
    inside=Image.new('RGBA',mask.size,BLACK);inside.putalpha(mask.filter(ImageFilter.MinFilter(7)))
    outline.alpha_composite(edge);outline.alpha_composite(inside)
    return outline

def without_sticker(source):
    # Strip exterior white only. The eye whites are enclosed by the dark eye rims.
    outside=Image.new('L',source.size)
    outside.putdata([255 if a<32 or min(r,g,b)>170 else 0 for r,g,b,a in source.getdata()])
    ImageDraw.floodfill(outside,(0,0),128)
    source=source.copy()
    source.putalpha(ImageChops.multiply(source.getchannel('A'),outside.point(lambda p:0 if p==128 else 255)))
    return source

def separate_cels(sitting):
    # Recover the little section of cheek hidden behind the licking paw.
    face=shape_mask((24,10),[
        ((66,9),(171,9),(207,14)),((212,90),(192,136),(158,152)),
        ((146,159),(129,165),(110,165)),((87,166),(69,161),(58,155)),
        ((43,148),(34,137),(28,125)),((23,90),(22,38),(24,10))])
    sitting=without_sticker(sitting)
    face=ImageChops.multiply(face,sitting.getchannel("A"))
    head=outlined(face)
    keep=Image.new('L',sitting.size,255)
    ImageDraw.Draw(keep).polygon([(0,141),(37,141),(59,157),(67,147),(76,147),(88,143),
                                 (91,145),(96,155),(100,162),(119,159),(135,158),
                                 (153,152),(170,138),(240,138),(240,240),(0,240)],fill=0)
    # The original cyan muzzle and the left eye sit in front of the repaired cheek.
    ImageDraw.Draw(keep).polygon([(91,145),(96,143),(107,150),(106,156),(100,162),(96,157)],fill=255)
    # Only the repaired lower jaw needs newly exposed pixels. Everywhere else
    # uses the exact color and transparency of the approved source cel.
    head=Image.composite(sitting,head,keep)
    # Restore the mouth corner that the raised paw normally covers.
    mouth=shape_mask((91,149),[
        ((94,147),(95,145),(98,145)),((101,145),(104,148),(107,150)),
        ((106,156),(103,161),(99,162)),((96,162),(93,155),(91,149))])
    lip=Image.new('RGBA',head.size,INK);lip.putalpha(mouth)
    tongue=Image.new('RGBA',head.size,(113,156,151))
    tongue.putalpha(mouth.filter(ImageFilter.MinFilter(5)))
    lip.alpha_composite(tongue);head.alpha_composite(lip)
    body=outlined(shape_mask((87,153),[
        ((103,148),(132,149),(143,161)),((153,170),(161,189),(160,205)),
        ((158,215),(149,217),(137,217)),((118,217),(92,219),(79,214)),
        ((69,211),(70,201),(71,188)),((72,174),(78,159),(87,153))]))
    lower=Image.new('L',sitting.size)
    ImageDraw.Draw(lower).polygon([(152,240),(152,206),(155,188),(152,177),(148,170),
                                  (151,164),(240,164),(240,240)],fill=255)
    body=Image.composite(sitting,body,lower)
    return body,head

def sniff_expression(t):
    # Shut before the first inhale. The eyelids reopen only after the second.
    closed=ramp(t,.45,.64)*(1-ramp(t,1.52,1.71))
    a,b=inhale(t)
    return closed,.78*a+b


def smelling_head(head,closed,breath,muzzle):
    """Keep the original eye textures full size behind two closing lids."""
    if not closed:return head
    size=(240*SCALE,)*2
    def points(ps):return [(round(x*SCALE),round(y*SCALE)) for x,y in ps]
    def stroke(draw,ps,color,width):
        r=width*SCALE/2
        line=points(ps)
        draw.line(line,fill=color,width=round(width*SCALE),joint='curve')
        for x,y in (line[0],line[-1]):draw.ellipse((x-r,y-r,x+r,y+r),fill=color)
    # Re-ink only the inside of the face. Ears, silhouette and cheek stay put.
    alpha=head.getchannel('A')
    fur=outlined(alpha)
    inside=Image.new('L',head.size)
    ImageDraw.Draw(inside).polygon([(12,65),(151,65),(162,75),(171,94),(177,121),
                                    (187,137),(194,174),(12,174)],fill=255)
    face=Image.composite(fur,head,inside).resize(size,Image.Resampling.BICUBIC)
    mask=Image.new('L',size)
    edges=Image.new('RGBA',size)
    d=ImageDraw.Draw(edges)
    opening=1-closed
    for side,cx,rx in ((-1,65,23),(1,137,26)):
        turn=muzzle*smooth((closed-.62)/.38)
        # The far lid narrows a little as the nose turns. Keep both eyelids
        # around the original apertures as the eyes begin to open again.
        cx+=turn*.76
        rx-=max(0,side*turn)*.64
        upper=[];lower=[];seam=[]
        for i in range(49):
            u=-cos(i*pi/48)
            x=cx+(rx+15*opening)*u
            y=114+closed*(6-7*u*u+side*u-1.55*breath)+u*turn*.29
            dy=47*opening*sin(i*pi/48)
            upper.append((x,y-dy));lower.append((x,y+dy));seam.append((x,y))
        if opening>.045:
            ImageDraw.Draw(mask).polygon(points(upper+lower[::-1]),fill=255)
            for line in (upper,lower):
                stroke(d,line,(97,65,46,round(255*smooth(closed/.48))),3.4)
        else:
            stroke(d,seam,(151,107,77),4.8)
            stroke(d,seam[9:-9],(210,161,113),1.55)
    face.paste(head.resize(size,Image.Resampling.BICUBIC),(0,0),mask)
    # Lift and round the small teal muzzle on each intake. Short paired
    # creases at the sides move inward, always within the black cheek.
    x=99+muzzle*closed;y=150-closed*(1.8+2.8*breath)
    half=6.4+1.15*breath
    nose=contour((x-half,y),[
        ((x-3,y-4),(x+2,y-4),(x+half,y)),
        ((x+half-1,y+4),(x+2,y+9-2*breath),(x,y+9-2*breath)),
        ((x-2,y+9-2*breath),(x-half+1,y+4),(x-half,y))])
    d.polygon(points(nose),fill=MOUTH)
    stroke(d,nose,INK,2.8)
    if breath>.01:
        for side in (-1,1):
            a=x+side*(13-2*breath)
            arc=curve((a,y+1),(a+side*2,y-1),(a+side*4,y-2),(a+side*6,y-1.6))
            stroke(d,arc,(178,137,103,round(216*breath)),2.1)
    face.alpha_composite(edges)
    face=face.resize(head.size,Image.Resampling.LANCZOS)
    face.putalpha(alpha)
    if closed<.15:
        face=Image.blend(head,face,ramp(closed,0,.15))
    return face


def foreleg_plate(right,tip,plant):
    layer,pos,_=foreleg(right,(126 if right else 91,159),tip,SCALE,plant=plant)
    plate=Image.new('RGBA',(240*SCALE,240*SCALE))
    plate.alpha_composite(layer,pos)
    return plate.resize((240,240),Image.Resampling.LANCZOS)


def sticker(frame):
    border=Image.new('RGBA',frame.size,WHITE)
    border.putalpha(frame.getchannel('A').filter(ImageFilter.MaxFilter(5)))
    border.alpha_composite(frame)
    return border


def assemble(body,face,support,paw,down,pose,sign):
    frame=bearing_layer(body,pose.chest_x,pose.chest_y,pose.tail).copy()
    # The leading elbow folds under its shoulder while the other arm
    # stretches across the chest. Both wrists and hind feet stay put.
    arm=bearing_layer(support,pose.chest_x*(1+.14*sign),pose.chest_y*(1+.20*sign))
    paw=bearing_layer(paw,pose.chest_x*(1-.14*sign),pose.chest_y*(1-.20*sign))
    frame.alpha_composite(arm)
    if down>=.5:
        frame.alpha_composite(paw)
    frame.alpha_composite(deform(face,pose.displace) if any(pose[:5]) else face)
    if down<.5:
        frame.alpha_composite(paw)
    return sticker(frame)


def planted_pose(name):
    """The drawing at the end of a sniff, before either wrist moves."""
    art=Path(__file__).resolve().parents[1]/'Original'/'licking the claw.gif'
    with Image.open(art) as original:
        body,head=separate_cels(original.convert('RGBA'))
    return assemble(body,head,foreleg_plate(True,(124,209),1.),foreleg_plate(False,(87,209),1.),1.,
                    approach_pose(name,SNIFF_RELEASE),-1 if name.endswith('_left') else 1)


def approach_frames(name,sitting):
    sniff=name.startswith('sniff')
    sign=-1 if name.endswith('_left') else 1
    release=release_time(name)
    total=release+.48
    count=round(total*24)
    step=total/count
    body,head=separate_cels(sitting)
    support=foreleg_plate(True,(124,209),1.)
    planted=foreleg_plate(False,(87,209),1.)
    images=[];zones=[]
    for i in range(count+1):
        t=i*step
        down=smooth(t/.32)*(1-smooth((t-release)/.38))
        pose=approach_pose(name,t)
        cx=83+4*down-3*sin(down*3.14159);cy=170+39*down
        closed,breath=sniff_expression(t) if sniff else (0,0)
        face=smelling_head(head,closed,breath,pose.muzzle)
        paw=planted if down==1 else foreleg_plate(False,(cx-3*(1-down),cy-2*(1-down)),down)
        frame=sitting.copy() if down==0 else assemble(body,face,support,paw,down,pose,sign)
        images.append(frame)
        marks=[[round(cx,2),round(cy,2)],[124,203],[round(177-pose.tail,2),round(181-.58*abs(pose.tail),2)]]
        for x,y in [(106,157),(99+pose.muzzle*closed,143-closed*(1.8+2.8*breath)),(105,85)]:
            marks.append([round(v,2) for v in pose.point(x,y)])
        zones.append(marks)
    return images,[step]*count+[1/24],zones
