"""Bake original-size Luo Xiaohei review cels. Requires Pillow.

Sprites/lick-0.png is frame 0 of IXiaoHei's "licking the claw.gif" at 94d7eb5.
head-09.png is the head from that cel with the obscured chin repaired.
"""
from pathlib import Path
import json
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / 'Sprites' / 'Grab'
SIZE, S, COLS = 240, 3, 6
INK, BLACK, PALE = (83, 53, 34), (0, 0, 0), (116, 158, 152)
HQ = Image.Resampling.LANCZOS
head = Image.open(HERE / 'head-09.png').convert('RGBA')


def blank(mode='RGBA'):
    return Image.new(mode, (SIZE*S, SIZE*S))


def smooth(t):
    t = max(0., min(1., t))
    return t*t*(3-2*t)


def mix(a, b, t):
    return a + (b-a)*t


def scaled(points):
    return [(round(x*S), round(y*S)) for x, y in points]


def bez(a, b, c, d, count=26):
    result = []
    for i in range(count+1):
        t = i/count
        result.append(tuple((1-t)**3*w+3*(1-t)**2*t*x+3*(1-t)*t*t*y+t**3*z
                            for w, x, y, z in zip(a, b, c, d)))
    return result


def skin(stage, start, segments, fill=BLACK, outline=INK, width=3.5):
    points = [start]
    for c1, c2, end in segments:
        points.extend(bez(points[-1], c1, c2, end, 15)[1:])
    draw = ImageDraw.Draw(stage)
    xy = scaled(points)
    draw.polygon(xy, fill=fill)
    draw.line(xy+[xy[0]], fill=outline, width=round(S*width), joint='curve')


def rounded_stroke(stage, points, radii, fill=BLACK, outer=INK):
    draw = ImageDraw.Draw(stage)
    for border, col in [(1.65, outer), (-1.65, fill)]:
        for (x, y), r in zip(points, radii):
            r += border
            draw.ellipse(((x-r)*S, (y-r)*S, (x+r)*S, (y+r)*S), fill=col)


def forepaw(stage, root, toe, side, bearing, elbow_bend=(0,0), *,
            wrist_delta=0., tip_delta=0.):
    # One tapered foreleg with a rounded toe. The two side lines fade into the
    # chest at the shoulder rather than cutting across the leg like a sleeve.
    x,y=root
    dx,dy=toe[0]-x,toe[1]-y
    splay=max(0.,min(1.,(abs(dx)-9)/26))
    bx,by=elbow_bend
    points=bez(root,(x+dx*.24+side*3+bx,y+dy*.25+5+5*splay+by),
               (x+dx*.77+.48*bx,y+dy*.75-2+5*splay+.58*by),toe,28)
    outer,inner=[],[]
    for i,(px,py) in enumerate(points):
        a=points[max(0,i-1)]
        b=points[min(len(points)-1,i+1)]
        vx,vy=b[0]-a[0],b[1]-a[1]
        length=math.hypot(vx,vy)
        ux,uy=vx/length,vy/length
        u=i/(len(points)-1)
        # Broader at the upper foreleg and paw, narrowing gently at the wrist.
        radius=mix(9.6,11.8,u)-2.2*math.sin(math.pi*u)+bearing*.45*u
        radius+=mix(wrist_delta,tip_delta,smooth((u-.56)/.44))
        nx,ny=-uy,ux
        outer.append((px+nx*radius,py+ny*radius))
        inner.append((px-nx*radius,py-ny*radius))
    cap=[]
    for i in range(1,19):
        a=math.pi*i/19
        along=radius*(1-bearing*.17)*math.sin(a)
        across=radius*math.cos(a)
        cap.append((toe[0]+ux*along+nx*across,toe[1]+uy*along+ny*across))
    perimeter=outer+cap+inner[::-1]
    draw=ImageDraw.Draw(stage)
    draw.polygon(scaled(perimeter),fill=BLACK)
    draw.line(scaled(perimeter[7:-7]),fill=INK,width=round(3.6*S),joint='curve')
    for edge in (outer,inner):
        for i in range(2,8):
            width=max(1,round(3.6*S*smooth((i-1)/6)))
            draw.line(scaled(edge[i-1:i+1]),fill=INK,width=width)


def ellipse_points(cx,cy,rx,ry,angle):
    a=math.radians(angle)
    points=[]
    for i in range(91):
        t=i*math.tau/90
        x,y=rx*math.cos(t),ry*math.sin(t)
        points.append((cx+x*math.cos(a)-y*math.sin(a),cy+x*math.sin(a)+y*math.cos(a)))
    return scaled(points)


# Keep the original ears and cranium; the replaceable area below the brow is
# backed by black fur. Clipping against the original alpha preserves its cheek.
source_head=head.resize((SIZE*S,SIZE*S), HQ)
alpha=source_head.getchannel('A')
clean=Image.new('RGBA', source_head.size, INK);clean.putalpha(alpha)
fur=Image.new('RGBA',source_head.size, BLACK)
fur.putalpha(alpha.filter(ImageFilter.MinFilter(2*S*3+1)));clean.alpha_composite(fur)
edit=blank('L')
ImageDraw.Draw(edit).polygon(scaled([(8,66),(155,66),(165,73),(174,89),(180,111),
                                    (182,128),(187,136),(195,177),(8,177)]), fill=255)
clean=Image.composite(clean,source_head,edit)


def silhouette(start, segments):
    mask = blank('L')
    points = [start]
    for a,b,c in segments:
        points.extend(bez(points[-1],a,b,c,24)[1:])
    ImageDraw.Draw(mask).polygon(scaled(points),fill=255)
    return mask


# The eye and mouth textures come from the original sitting cel. Their shape
# changes around a joint or eye centre, so a feature never exists in two places.
original_eyes=[]
for bounds,first,outline in [
    ((30,67,101,160),(63,70),[
        ((91,67),(103,96),(99,124)),((99,145),(85,160),(66,157)),
        ((43,159),(30,136),(33,112)),((31,95),(43,72),(63,70))]),
    ((98,67,180,161),(134,70),[
        ((163,68),(179,91),(178,117)),((180,142),(161,161),(135,159)),
        ((109,161),(99,141),(99,119)),((98,93),(112,72),(134,70))])
]:
    mask=silhouette(first,outline)
    cropped=source_head.copy()
    cropped.putalpha(ImageChops.multiply(alpha,mask))
    rect=tuple(v*S for v in bounds)
    original_eyes.append((bounds,cropped.crop(rect)))


def face(openness,surprise,pitch,match,look_up=0.):
    cel=clean.copy()
    for j,(bounds,original) in enumerate(original_eyes):
        x0,y0,x1,y1=bounds
        x,y=((65,114),(136.5,114))[j]
        eye=original
        # A larger white crescent around the pupil on release. The neutral
        # texture is exactly the source drawing, including the outline.
        if surprise>.002:
            eye=eye.copy()
            if j==0:
                first=(64,76); segments=[((84,74),(95,94),(94,119)),((95,140),(80,153),(65,151)),((48,151),(38,131),(39,113)),((39,91),(47,77),(64,76))]
                pupil=(64,122);px,py=21.8,27.5
            else:
                first=(134,76); segments=[((158,74),(172,94),(172,118)),((173,142),(156,153),(135,152)),((114,153),(104,136),(104,115)),((105,92),(115,76),(134,76))]
                pupil=(134,122);px,py=23.7,27.8
            full=silhouette(first,segments)
            sclera=full.crop(tuple(q*S for q in bounds))
            # Replace the ink of the iris as its outline retreats; the white
            # field is clipped to the exact original sclera, including the lid.
            idraw=Image.new('RGBA',eye.size,'white')
            pd=ImageDraw.Draw(idraw)
            pp=ellipse_points(pupil[0]-x0,pupil[1]-y0-surprise*8-look_up*15,px*(1-.34*surprise),py*(1-.22*surprise),-5)
            pd.polygon(pp,fill=BLACK);pd.line(pp,fill=INK,width=2*S,joint='curve')
            eye.paste(idraw,(0,0),sclera)
        if openness < 1:
            # The two lids meet along an outward-rising curve. The aperture
            # narrows at its corners while the eye drawing stays at full size.
            aperture = max(0., (openness - .08) / .92)
            side = (-1, 1)[j]
            radius = mix(20., (39., 45.)[j], aperture)
            upper, lower = [], []
            for i in range(65):
                phi = math.pi*i/64
                u = -math.cos(phi)  # inner corner to outer corner
                xx = x - x0 + side*radius*u
                seam = mix(-1 - 14*u - 3*u*u, 0, aperture)
                yy = y - y0 + seam
                opening = 52*aperture*math.sin(phi)
                upper.append((xx, yy - opening))
                lower.append((xx, yy + opening))
            opening_mask = Image.new('L', eye.size)
            if aperture > 0:
                ImageDraw.Draw(opening_mask).polygon(scaled(upper + lower[::-1]), fill=255)
            visible = eye.copy()
            visible.putalpha(ImageChops.multiply(eye.getchannel('A'), opening_mask))
            lid = Image.new('RGBA', eye.size)
            liner = ImageDraw.Draw(lid)
            line_alpha = round(255*smooth((1-aperture)/.25))
            for curve in (lower, upper):
                liner.line(scaled(curve), fill=(97,64,47,line_alpha), width=round(3.5*S), joint='curve')
            lid.putalpha(ImageChops.multiply(lid.getchannel('A'), original.getchannel('A')))
            visible.alpha_composite(lid)
            eye = visible
        cel.alpha_composite(eye,(x0*S,round((y0+pitch)*S)))
    if openness>.145:
        mb=(88,143,109,164)
        m=source_head.crop(tuple(v*S for v in mb))
        # Matting the patch around the small original teal mouth keeps both
        # cheek outlines independent as the character looks ahead.
        mshape=silhouette((97,143),[((100,142),(107,146),(108,151)),((108,155),(104,162),(100,164)),((95,163),(91,157),(89,150)),((90,147),(94,144),(97,143))]).crop(tuple(v*S for v in mb))
        m.putalpha(ImageChops.multiply(m.getchannel('A'),mshape))
        factor=1-.48*surprise
        m=m.resize((round(m.width*factor),round(m.height*factor)),HQ)
        cel.alpha_composite(m,(round((98.5-(mb[2]-mb[0])*factor/2)*S),round((153.5+pitch*.48-(mb[3]-mb[1])*factor/2)*S)))
    cel.putalpha(alpha)
    if match>.999:
        return source_head.copy()
    return cel


# Cat-local toe centres are independent of the stage's falling translation.
# Bearing begins at the first contact. Both planted toes keep their height
# during compression; the second paw joins one frame after the first.
def key(dy, roll, pitch, eyes, surprise, left, right, rear_l, rear_r, tail,
        bearing=0., sit=0.):
    return (dy,roll,pitch,eyes,surprise,*left,*right,*rear_l,*rear_r,*tail,bearing,sit)


HELD=key(0,-2,1,1,.18,(81,194),(139,191),(88,205),(153,204),(185,215,177,177))
SIT=key(0,0,0,1,0,(94,215),(124,215),(93,202),(138,201),(188,209,176,183),1,1)


def hindquarters(stage, left, right, extension=0.):
    # Trace the flanks, toes and belly in one contour. On the way to sitting,
    # the knees fold into the original haunch instead of sliding behind it.
    lx,ly=left
    rx,ry=right
    spread=max(extension,max(0.,min(1.,(rx-lx-44)/59)))
    folded=[
        ((98,139),(127,139),(142,156)),
        ((147,164),(152,176),(156,186)),
        ((158,191),(160,197),(160,201)),
        ((160,207),(158,211),(154,213)),
        ((151,215),(147,216),(142,216)),
        ((139,216),(137,215),(133,215)),
        ((130,215),(127,216),(123,217)),
        ((119,218),(116,218),(112,218)),
        ((108,218),(105,217),(101,216)),
        ((97,216),(94,216),(91,216)),
        ((87,216),(82,215),(79,214)),
        ((75,213),(73,210),(73,207)),
        ((72,202),(73,196),(74,191)),
        ((75,182),(76,170),(77,164)),
        ((78,157),(79,152),(82,148))]
    extended=[
        ((96,143),(128,139),(140,153)),
        ((145,159),(147,170),(151,178)),
        ((155,187),(rx+7,ry-13),(rx+10,ry-4)),
        ((rx+14,ry+3),(rx+9,ry+10),(rx+2,ry+10)),
        ((rx-4,ry+11),(rx-9,ry+6),(rx-14,ry)),
        ((rx-18,ry-5),(140,198),(136,194)),
        ((133,190),(131,189),(127,191)),
        ((122,193.5),(117,194),(112,194)),
        ((107,194),(103,193),(99,191.5)),
        ((95,190),(93,191),(89,196)),
        ((84,202),(lx+11,ly+5),(lx+6,ly+8)),
        ((lx+1,ly+12),(lx-7,ly+11),(lx-10,ly+5)),
        ((lx-14,ly-2),(lx-9,ly-9),(lx-4,ly-15)),
        ((lx+2,ly-22),(76,186),(78,178)),
        ((81,169),(77,155),(82,148))]
    def point(a,b):
        return (mix(a[0],b[0],spread),mix(a[1],b[1],spread))
    curves=[tuple(point(a,b) for a,b in zip(compact,wide))
            for compact,wide in zip(folded,extended)]
    skin(stage,(82,148),curves)


def render(k):
    dy,roll,pitch,eyes,shock,lx,ly,rx,ry,fl,fy,fr,gy,tail_x,tail_y,tx,ty,bearing,sit=k
    st=blank()
    # The outside of the original seated tail thickens into a little curl.
    air=max(0.,min(1.,(89-fl)/26))
    tail=bez((144,195-air*15),(157,211+air*8),(tail_x,tail_y+air*13),(tx,ty),75)
    radii=[mix(9.4,7.4+sit*6,i/74)+sit*2.6*math.sin(math.pi*i/74) for i in range(75)]
    rounded_stroke(st,tail,radii)
    hindquarters(st,(fl,fy),(fr,gy))
    # Shoulder height follows the chest as it settles onto the front toes.
    # The open pose extends from below the jaw; the tips sweep forward and
    # down before the window edge can bear weight.
    left_spread=min(1.,max(0.,(77-lx)/27))
    right_spread=min(1.,max(0.,(rx-148)/28))
    chest_y=167+max(0,dy)*mix(.67,.42,bearing)+bearing*12+sit*10
    left_root=(mix(mix(89,87,left_spread),92,sit),chest_y)
    right_root=(mix(mix(136,139,right_spread),128,sit),chest_y-1)
    forepaw(st,left_root,(lx,ly),-1,bearing)
    forepaw(st,right_root,(rx,ry),1,bearing)
    hd=face(eyes,shock,pitch,sit)
    hd=hd.rotate(roll,Image.Resampling.BICUBIC,center=(109*S,153*S))
    st.alpha_composite(hd,(0,round(dy*S)))
    return sticker(st)


def sticker(drawing):
    raw=drawing.resize((SIZE,SIZE),HQ)
    a=raw.getchannel('A').point(lambda v:255 if v>=96 else 0)
    rim=Image.new('RGBA',raw.size,'white')
    rim.putalpha(a.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.36)))
    rim.alpha_composite(raw)
    bounds=rim.getchannel('A').point(lambda v:255 if v>=100 else 0).getbbox()
    aligned=Image.new('RGBA',rim.size);aligned.alpha_composite(rim,(0,224-bounds[3]))
    return aligned


def film_clock(anchors):
    # One exposure is 1/24 second. Place intermediate drawings between the
    # corresponding exposures without moving the time of either key pose.
    times = [0.]
    for (first, start), (last, end) in zip(anchors, anchors[1:]):
        for index in range(first + 1, last + 1):
            exposure = mix(start, end, (index - first) / (last - first))
            times.append(exposure / 24)
    return times


def bake(name, painter, times, contact, labels):
    count = len(times)
    sheet = Image.new('RGBA', (COLS * SIZE, math.ceil(count / COLS) * SIZE))
    frames = []
    for index in range(count):
        drawing = painter(index)
        if drawing.mode != 'RGBA' or drawing.size != (SIZE, SIZE):
            raise ValueError(f'{name} frame {index} must be a transparent {SIZE}px square')
        sheet.paste(drawing, (index % COLS * SIZE, index // COLS * SIZE))
        label = next(label for end, label in labels if index <= end)
        height = max(0, 1 - (times[index] / times[contact]) ** 2)
        frames.append(dict(i=index, t=round(times[index], 5), label=label, h=round(height, 5)))
    sheet.save(OUT / f'{name}.png', optimize=True)
    return dict(frames=frames, duration=frames[-1]['t'], contact=round(times[contact], 5))


def main():
    from canon_high import render_frame as high_frame
    from canon_low import render_frame as low_frame

    OUT.mkdir(exist_ok=True)
    # 《嘿》5591 → 5593 → 5595 → 5597, two film frames apart at each beat.
    high_times = film_clock([(0, 0), (9, 8), (17, 14), (20, 16), (23, 18),
                             (24, 18.8), (29, 20), (32, 23), (38, 28)])
    # One drawing per desktop tick. Round start times DOWN at the manifest's
    # precision so a 30 Hz sampler never skips a cel at a rounded-up boundary.
    low_times = [(i*100000//30)/100000 for i in range(46)]
    high = bake('high', high_frame, high_times, 20, [
        (2, '松手'), (7, '仰头展爪'), (14, '四爪张开'), (19, '低头迎沿'),
        (20, '前爪触沿'), (23, '贴低缓冲'), (27, '尾巴落下'), (32, '抬眼'), (38, '落稳')])
    low = bake('low', low_frame, low_times, 10, [
        (1, '松手'), (5, '前爪伸开'), (9, '四爪摊开'), (10, '前爪触沿'),
        (16, '下巴贴沿'), (27, '摊成猫毯'), (32, '悄悄抬眼'),
        (39, '撑起身子'), (45, '坐稳')])
    manifest = dict(size=SIZE, columns=COLS, footBaseline=224, clips=dict(high=high, low=low))
    (OUT / 'motion.json').write_text(json.dumps(manifest, ensure_ascii=False, separators=(',', ':')) + '\n')


if __name__ == '__main__':
    main()
