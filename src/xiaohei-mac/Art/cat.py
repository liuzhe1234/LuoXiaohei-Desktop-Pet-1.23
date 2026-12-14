"""Articulated 09 model. All coordinates are in the original GIF's 240px cell."""
import math
from paws import foreleg
from PIL import Image, ImageDraw, ImageFilter, ImageChops

SIZE, SS = 240, 3
INK = (83, 53, 34)
BLACK = (0, 0, 0)
EAR = (197, 199, 97)
MOUTH = (113, 156, 151)
WHITE = (255, 255, 255)
BASE = dict(hx=0, hy=0, roll=0, yaw=0, pitch=0, ear=0, eye=1, wink=0,
            pupil=1, smile=0, jaw=0, near_ear=0, gx=0, gy=0, bx=0, by=0, hip=0, ax=80, ay=168, bx2=124, by2=209,
            airlegs=0, splay=0, foot=0, farfoot=0, footy=0, farfooty=0, tx=177, ty=181,
            curl=0, pad=0, wrap=0, spine=0, fore=0, little=0, lx=194, ly=207, behind=0)

def curve(a,b,c,d,n=16):
    return [tuple((1-t)**3*a[i]+3*(1-t)**2*t*b[i]+3*(1-t)*t*t*c[i]+t**3*d[i]
                  for i in (0,1)) for t in [k/n for k in range(n+1)]]

def contour(start, segments):
    points=[start]
    for b,c,d in segments:
        points.extend(curve(points[-1],b,c,d)[1:])
    return points

def cat(key, little):
    k = {**BASE, **key}
    # Leave clearance between the chin and the bearing paws in deep crouches.
    if k['hy']>22:k['hy']=22+(k['hy']-22)*.28
    canvas = Image.new('RGBA',(SIZE*SS,SIZE*SS))
    draw = ImageDraw.Draw(canvas)
    def path(points,fill=BLACK,outline=INK,width=3.6,close=True):
        pts=[(round(x*SS),round(y*SS)) for x,y in points]
        if fill is not None: draw.polygon(pts,fill=fill)
        if outline is not None: draw.line(pts+([pts[0]] if close else []),fill=outline,width=round(width*SS),joint='curve')
    def limb(points,r0,r1):
        # Swept outline with round ends. The taper follows each bent joint.
        # Union all cross-sections before inking. Bent elbows must not leave
        # a doubled line through the palm or a straight seam at the shoulder.
        for extra,col in [(1.8,INK),(-1.8,BLACK)]:
            for i,(x,y) in enumerate(points):
                r=(r0+(r1-r0)*i/(len(points)-1)+extra)*SS
                draw.ellipse((x*SS-r,y*SS-r,x*SS+r,y*SS+r),fill=col)
    # Hips support the weight while front and hind feet articulate independently.
    bx,by,hip=k['bx'],k['by'],k['hip']
    # The chest turns down towards the floor while the hips stay over the hind feet.
    angle=math.radians(k['spine'])
    def torso(point):
        x,y=point[0]-135,point[1]-198
        return (135+x*math.cos(angle)-y*math.sin(angle),
                198+x*math.sin(angle)+y*math.cos(angle)+min(0, 44*math.sin(angle)))
    root=torso((141+bx+hip,201+by*.4))
    tx,ty=k['tx'],k['ty']
    splay=k['splay']
    tail=curve(root,(161+hip-6*splay,215+k['curl']*.26-29*splay),
               (tx+11+k['curl']-17*splay,ty+15),(tx,ty))
    limb(tail,7.5,11.8)
    belly=min(0,k['footy'],k['farfooty'])*.95
    rear_tips=[]
    def hind_legs():
      for x,step,lift in [(98,k['farfoot'],k['farfooty']),(143,k['foot'],k['footy'])]:
        p0=torso((x+bx,181+by))
        # Tucked rear toes stay behind the seated forepaws; expose them as they step.
        tip=(x+step,204+min(8,abs(step)+abs(lift))+lift)
        if k.get("walking"):
            tip=(x+step*.72,204+min(5,abs(step))+lift)
        rear_tips.append(tip)
        knee=torso((x+12+hip,181+by))
        dx,dy=tip[0]-p0[0],tip[1]-p0[1]
        knee=(knee[0]+splay*(p0[0]+dx*.55-knee[0]),knee[1]+splay*(p0[1]+dy*.18-knee[1]))
        hock=(tip[0]+9-splay*(9+.22*dx),tip[1]-5)
        limb(curve(p0,knee,hock,tip),11,8.5)
    hind_legs()
    body=contour((90+bx,144+by),[
        ((119+bx,139+by),(143+bx+hip,159+by),(153+bx+hip,183+by)),
        ((165+hip,205+by*.5),(153+hip,214+belly),(134+hip,215+belly)),
        ((113,217+belly),(80+bx,218+belly),(76+bx,205+by*.45+belly)),
        ((73+bx,184+by),(78+bx,161+by),(90+bx,144+by))])
    path([torso(p) for p in body])

    def arm(right):
        tip=(k['bx2'],k['by2']) if right else (k['ax'],k['ay'])
        shoulder=torso((126+bx,160+by) if right else (93+bx,160+by))
        # Keep the elbow inside the chest even when the back rotates away.
        shoulder=(shoulder[0],max(150,min(176,shoulder[1])))
        layer,offset,center=foreleg(right,shoulder,tip,SS,air=k['airlegs'],splay=k['splay'])
        # Raised paws must pass over the face. The far edge of a planted
        # shoulder and a weight-bearing paw stay behind it.
        front=tip[1]<183 and k['airlegs']<.5
        if not front:canvas.alpha_composite(layer,offset)
        return layer,center,offset,front
    def walking_arm(right):
        # Draw a continuous shoulder, wrist and round toe. The open end is
        # tucked behind the cheek, never pasted over the chest as a square.
        sign = 1 if right else -1
        x,y = (k['bx2'], k['by2']) if right else (k['ax'], k['ay'])
        shoulder = (128 if right else 90) + bx
        top = 145 + by
        bend = min(1, max(0, (209-y)/14))
        r = 14 + 1.4*bend
        bottom = y + 11
        if not right and k.get('pawLift',0)>0:
            lift = k['pawLift']
            x += 3*lift
            bottom += 16*lift
            top = 153-8*lift
            radius = 14+2*lift
            middle = (top+bottom)/2
            palm = contour((x,top),[
                ((x+radius,top),(x+radius+1,middle-8),(x+radius,middle)),
                ((x+radius,middle+12),(x+radius-3,bottom),(x,bottom)),
                ((x-radius+3,bottom),(x-radius,middle+12),(x-radius,middle)),
                ((x-radius-1,middle-8),(x-radius,top),(x,top))])
            path(palm)
            return
        elbow = shoulder + (x-shoulder)*.58 + sign*(2+3*bend)
        wrist = y-9
        points = contour((shoulder-10,top),[
            ((shoulder-10,top+13),(elbow-12,wrist-12),(x-r,wrist)),
            ((x-r-2,y+3),(x-r+2,bottom),(x,bottom)),
            ((x+r-2,bottom),(x+r+2,y+3),(x+r,wrist)),
            ((elbow+12,wrist-12),(shoulder+10,top+13),(shoulder+10,top))])
        path(points,close=False,width=3.5)

    walking = k.get('walking',False)
    if walking:
        walking_arm(True)
        if k.get("pawLift",0)<=0.35:
            walking_arm(False)
        arms=[]
    else:
        arms=[arm(True),arm(False)]
    roll=math.radians(k['roll']);yaw=k['yaw']; pitch=k['pitch']
    def head(pt):
        x,y=pt[0]-113,pt[1]-154
        return (113+k['hx']+x*math.cos(roll)-y*math.sin(roll),
                154+k['hy']+x*math.sin(roll)+y*math.cos(roll))
    def shape(start,segments,fill=BLACK,w=3.6):
        path([head(p) for p in contour(start,segments)],fill,width=w)
    def oval(cx,cy,rx,ry,tilt,fill,outline=None,w=3.1):
        a=math.radians(tilt)
        pts=[]
        for i in range(72):
            t=2*math.pi*i/72; x=rx*math.cos(t);y=ry*math.sin(t)
            pts.append(head((cx+math.cos(a)*x-math.sin(a)*y,cy+math.sin(a)*x+math.cos(a)*y)))
        path(pts,fill,outline,w)
    e=k['ear']
    # The near ear stays on the viewer's right, as in the selected frame.
    shape((36,104), [((37,77),(53+e*.35,28+e*.6),(67+e*.5,25+e*.7)),
                      ((76,22+e*.5),(86,32),(99,45)),((78,66),(53,93),(36,104))])
    e += k['near_ear']
    shape((120,42), [((144,36),(181,40+e),(190+e*.45,47+e)),
                      ((201+e*.4,58+e),(190,101),(177,125)),
                      ((162,101),(144,69),(120,42))])
    shape((165,70), [((177,61),(183,55+e),(190+e*.4,51+e)),
                      ((194+e*.4,69+e),(187,98),(177,117)),((175,95),(170,81),(165,70))],EAR,2.6)
    # Cheeks and jaw have a new contour when yawing; the eyes move in perspective.
    shape((36,109), [
        ((38,71),(66,41),(98,40)), ((139,34),(172,62),(178+yaw*3,101)),
        ((184+yaw*3,135),(166+yaw*9,154+pitch),(139+yaw*11,160+pitch)),
        ((123+yaw*13,168+pitch),(103+yaw*12,167+pitch),(86+yaw*10,161+pitch)),
        ((57+yaw*5,159),(32,142),(36,109))])
    def eye(cx,cy,rx,ry,side,open_eye):
        cx+=yaw*12;cy+=pitch*.62
        # The far eye narrows in a three-quarter view; it always remains visible.
        if side*yaw>0:rx*=1-.56*abs(yaw)
        tilt=(-10 if side<0 else -6)+k['yaw']*7
        if open_eye<=.27:
            # A narrow ivory crescent keeps the expression legible at 0.5x.
            # Sleep droops gently; a chin rub lifts the middle of the eyelid.
            a=(cx-rx*.78,cy+1);b=(cx+rx*.78,cy-1)
            line=curve(a,(cx-rx*.45,cy+10),(cx+rx*.40,cy+9),b)
            path([head(q) for q in line],None,(145,104,75),4.4,False)
            if open_eye>.13:
                light=curve((a[0]+4,a[1]+1),(cx-rx*.43,cy+9),(cx+rx*.4,cy+8),(b[0]-4,b[1]+1))
                path([head(q) for q in light],None,WHITE,1.8,False)
            return
        rad=ry*open_eye
        oval(cx,cy+2*(1-open_eye),rx,rad,tilt,WHITE,INK,4)
        # Draw the pupil on a separate transparent plate and clip to the aperture.
        nonlocal draw
        layer=Image.new('RGBA',canvas.size);aperture=Image.new('RGBA',canvas.size)
        original_draw=draw;draw=ImageDraw.Draw(aperture)
        oval(cx,cy+2*(1-open_eye),rx-1.8,max(.5,rad-1.7),tilt,WHITE)
        draw=ImageDraw.Draw(layer)
        oval(cx+.5+k['gx']+yaw*3,cy+8+k['gy'],rx*.78*k['pupil'],ry*.70*k['pupil'],tilt,BLACK,INK,2.6)
        draw=original_draw;canvas.paste(layer,(0,0),ImageChops.multiply(layer.getchannel('A'),aperture.getchannel('A')))
    eye(65,114,30,39,-1,max(k['eye'],k['wink']))
    eye(137,114,35,40,1,k['eye'])
    mx=98+yaw*26;my=151+pitch*.85
    # Lift the corners and shorten the familiar teal mouth at the happy beat.
    grin=k['smile']
    gape=k['jaw']
    # The top lip rises as the jaw opens. Keep the lower lip inside the chin.
    lip=my-1-17*gape
    shape((mx-6-3*grin-7*gape,lip-2*grin), [
        ((mx-3-7*gape,my-4+4*grin-24*gape),(mx+3+7*gape,my-4+4*grin-24*gape),
         (mx+7+4*grin+6*gape,lip+1-3*grin)),
        ((mx+5+9*gape,my+4),(mx+2+4*gape,my+9-3*grin),(mx,my+10-4*grin)),
        ((mx-3-4*gape,my+8),(mx-5-7*gape,my+3),(mx-6-7*gape,lip))],MOUTH,2.6)
    for layer,center,offset,front in arms:
        if front:canvas.alpha_composite(layer,offset)
    if walking and k.get("pawLift",0)>0.35:
        walking_arm(False)
    if k['pad']>.15:
        palm_center=arms[-1][1]
        x,y=palm_center;r=k['pad']
        for xx,yy,rx,ry in [(0,2,4.5,3.5),(-5,-4,1.5,2),(0,-6,1.7,2),(5,-4,1.5,2)]:
            draw.ellipse(((x+xx-rx*r)*SS,(y+yy-ry*r)*SS,(x+xx+rx*r)*SS,(y+yy+ry*r)*SS),fill=INK)
    raw=canvas.resize((SIZE,SIZE),Image.Resampling.LANCZOS)
    edge=Image.new('RGBA',raw.size,WHITE);edge.putalpha(raw.getchannel('A').point(lambda v:255 if v>=96 else 0).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.4)))
    edge.alpha_composite(raw)
    if k['little']>.1:
        sprite=little.resize((31,22),Image.Resampling.LANCZOS)
        pos=(round(k['lx']-15),round(k['ly']-12))
        if k['behind']>.5:
            back=Image.new('RGBA',edge.size);back.alpha_composite(sprite,pos);back.alpha_composite(edge);edge=back
        else:edge.alpha_composite(sprite,pos)
    # Landmarks are exported per frame so the visible paw, chin and tail can move.
    return edge, [list(p) for p in [(k['ax'],k['ay']),(k['bx2'],k['by2']),(tx,ty),
        head((108+yaw*18,155+pitch)),head((100+yaw*20,135+pitch*.5)),head((105,85)),*rear_tips]]
