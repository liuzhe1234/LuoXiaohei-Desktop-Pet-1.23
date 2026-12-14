"""I01 cels share the original face, with the forepaw on its own layer."""
from math import cos, radians, sin
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from cat import contour, INK, BLACK, WHITE
from paws import foreleg

# Seconds, lateral reach, vertical reach, roll, ear tilt. The paws are planted
# throughout these tracks; only the right/left approach direction is changed.
REACH=[(.32,0,0,0,0),(.49,4,-4,-3,-4),(.76,21,4,5,2),
       (.95,15,1,3,-2),(1.22,27,7,7,3),(1.42,26,6,6,1),
       (1.68,10,2,2,-2),(1.91,0,0,0,0)]
FLINCH=[(.32,0,0,0,0),(.49,-19,-7,-6,12),(.65,-20,-6,-6,10),
        (.84,-13,2,-3,-5),(1.01,-11,1,-2,5),(1.25,-4,0,-1,-1),
        (1.48,0,0,0,0)]
SCALE=3

def smooth(value):
    x=max(0,min(1,value))
    return x*x*(3-2*x)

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

def approach_frames(name,sitting):
    track=REACH if name.startswith('sniff') else FLINCH
    sign=-1 if name.endswith('_left') else 1
    release=track[-1][0]
    total=release+.48
    count=round(total*24)
    step=total/count
    body,head=separate_cels(sitting)
    # Keep the two forelegs independent from the original torso. Its
    # bottom-right corner contains the seated foot, so retain only the tail.
    def leg(right,tip,plant):
        layer,pos,_=foreleg(right,(126,159) if right else (91,159),tip,SCALE,plant=plant)
        plate=Image.new('RGBA',(240*SCALE,240*SCALE))
        plate.alpha_composite(layer,pos)
        return plate.resize((240,240),Image.Resampling.LANCZOS)
    support=leg(True,(124,209),1.)
    images=[];zones=[]
    for i in range(count+1):
        t=i*step
        down=smooth(t/track[0][0])*(1-smooth((t-release)/.38))
        motion=max(track[0][0],min(t,release))
        a,b=next((a,b) for a,b in zip(track,track[1:]) if motion<=b[0]+1e-8)
        u=smooth((motion-a[0])/(b[0]-a[0]))
        reach,height,roll,ear=[x+(y-x)*u for x,y in zip(a[1:],b[1:])]
        angle=radians(roll*sign*.6);c,s=cos(angle),sin(angle)
        def displace(x,y):
            tip=smooth((85-y)/58)
            dx,dy=x-107,y-144
            return (reach*sign*.83+(c-1)*dx-s*dy-ear*tip*(x-110)/100,
                    height+s*dx+(c-1)*dy+ear*tip)
        def original_at(x,y):
            sx,sy=x,y
            for _ in range(4):
                dx,dy=displace(sx,sy);sx,sy=x-dx,y-dy
            return sx,sy
        cx=83+4*down-3*sin(down*3.14159);cy=170+39*down
        frame=body.copy()
        frame.alpha_composite(support)
        paw=leg(False,(cx-3*(1-down),cy-2*(1-down)),down)
        if down>=.5:frame.alpha_composite(paw)
        if any((reach,height,roll,ear)):
            grid={(x,y):original_at(x,y) for y in range(0,241,8) for x in range(0,241,8)}
            mesh=[((x,y,x+8,y+8),sum((grid[p] for p in [(x,y),(x,y+8),(x+8,y+8),(x+8,y)]),()))
                  for y in range(0,240,8) for x in range(0,240,8)]
            frame.alpha_composite(head.transform(head.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC))
        else:
            frame.alpha_composite(head)
        if down<.5:frame.alpha_composite(paw)
        border=Image.new('RGBA',frame.size,WHITE)
        border.putalpha(frame.getchannel('A').filter(ImageFilter.MaxFilter(5)))
        border.alpha_composite(frame);frame=border
        if down==0:frame=sitting.copy()
        images.append(frame)
        marks=[[round(cx,2),round(cy,2)],[124,203],[177,181]]
        for x,y in [(106,157),(99,143),(105,85)]:
            dx,dy=displace(x,y);marks.append([round(x+dx,2),round(y+dy,2)])
        zones.append(marks)
    return images,[step]*count+[1/24],zones
