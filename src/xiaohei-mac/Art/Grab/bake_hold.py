"""Paint the cat held under its chest as in 《精彩看点 11》, 00:33.12–00:35.56.

The resting and falling endpoints use the 09 art. Inside the shot the head,
eyes and ears follow each exposure in a shared camera. The shoulders stay
with the supported chest while both hind legs bend at the hip and hock.
"""
from bisect import bisect_right
from functools import lru_cache
import json
import math
from dataclasses import dataclass, fields, replace
from PIL import Image, ImageDraw, ImageFilter
import bake as ink
import held_forelegs
import held_head
import held_tail


@dataclass(frozen=True)
class Pose:
    roll: float
    nod: float
    neck: tuple
    eyes: float
    gaze: float
    shock: float
    suspend: float
    pelvis: tuple
    shoulders: tuple
    paws: tuple
    rear_toes: tuple
    near_leg: tuple
    far_leg: tuple
    tail: tuple
    curl: float
    bearing: float
    neutral: float
    alignment: float
    head_state: tuple
    tail_smear: float
    tail_drift: tuple
    elbows: tuple


def interpolate(a,b,u):
    def between(x,y):
        if isinstance(x,tuple):
            return tuple(between(v,w) for v,w in zip(x,y))
        return ink.mix(x,y,u)
    return Pose(*(between(getattr(a,f.name),getattr(b,f.name)) for f in fields(Pose)))


def drop_pose(k):
    dy,roll,gaze,eyes,shock,lx,ly,rx,ry,fl,fy,fr,gy,tail_x,tail_y,tx,ty,bearing,sit=k
    air=max(0.,min(1.,(89-fl)/26))
    sl=min(1.,max(0.,(77-lx)/27));sr=min(1.,max(0.,(rx-148)/28))
    chest=167+max(0,dy)*ink.mix(.67,.42,bearing)+bearing*12+sit*10
    shoulder=(ink.mix(ink.mix(89,87,sl),92,sit),chest,
              ink.mix(ink.mix(136,139,sr),128,sit),chest-1)
    return Pose(0,roll,(0,dy),eyes,gaze,shock,0,(0,0),shoulder,
                (lx,ly,rx,ry),(fl,fy,fr,gy),(99,195,91,203,96,205),
                (132,195,140,201,139,201),
                tuple(ink.bez((144,195-air*15),(157,211+air*8),
                              (tail_x,tail_y+air*13),(tx,ty),75)),
                sit,bearing,sit,0,held_head.NEUTRAL,0,(0.,0.),(0.,0.,0.,0.))


SEATED=drop_pose(ink.SIT)
RELEASED=drop_pose(ink.HELD)


# The body articulates beneath the supported chest. The head and tail follow
# their own film drawings, including the long still look between two efforts.
def held(roll,pelvis,near,far):
    return replace(SEATED,roll=roll,pelvis=pelvis,suspend=1.,bearing=0.,
                   near_leg=near,far_leg=far,
                   rear_toes=(98,207,142,207),curl=.16,neutral=0.)


# On the first two drawings the hind feet trade height while the supported
# chest stays above and to the right of the haunches. They face the camera
# together on 832, hang below the belly on 837, then tuck on 843. These are
# separate exposures in the film, not a repeated kick on a regular clock.
HANG_LEFT=replace(held(-6,(-19,0),
    (86,190,77,211,79,225), (123,187,134,209,143,185)),neck=(3,1))
HANG_RIGHT=replace(held(-7,(-19,0),
    (87,191,79,212,84,192), (125,189,137,210,142,226)),neck=(3,1))
FOLD_TOGETHER=replace(held(-6,(-14,1),
    (88,192,84,215,92,194), (124,190,132,213,144,191)),neck=(3,1))
DANGLE=held(0,(-16,4),
    (83,193,78,215,77,231), (119,192,124,213,128,229))
TUCK=held(-1,(-13,0),
    (86,194,83,214,90,192), (119,191,127,212,141,189))
BRACE=held(-2,(-12,-1),
    (88,192,95,214,88,193), (120,190,131,209,146,185))
CURL=held(0,(-12,-1),
    (89,192,100,214,91,191), (122,189,132,209,149,184))
EFFORT=held(1,(-16,-2),
    (86,191,98,213,89,189), (118,189,130,209,149,183))

BODY_KEYS=((828,HANG_LEFT),(830,HANG_RIGHT),(832,FOLD_TOGETHER),(837,DANGLE),
           (843,TUCK),(849,BRACE),(851,CURL),(867,EFFORT))
BODY_FRAMES=tuple(i for i,_ in BODY_KEYS)
FPS=25
CELL_HEIGHT=288
FIRST_FILM_FRAME,LAST_FILM_FRAME=828,889
LOOP_START=8
LAST_FILM_CEL=LOOP_START+LAST_FILM_FRAME-FIRST_FILM_FRAME
# The movie cuts away. Draw a recovery into the first pose for a held pointer.
LOOP_END=LAST_FILM_CEL+9
RECOVER_STEPS=6


@lru_cache(maxsize=96)
def film_pose(frame):
    i=bisect_right(BODY_FRAMES,frame)-1
    pelvis_pose=BODY_KEYS[i][1]
    # The hind feet hold each exposed drawing until the next recorded beat.
    # Front wrists and tail continue on their own tracks between exposures.
    path,smear,drift=held_tail.captured_pose(frame)
    shoulders,paws,elbows=held_forelegs.key(frame)
    return replace(pelvis_pose,shoulders=shoulders,paws=paws,elbows=elbows,tail=path,tail_smear=smear,tail_drift=drift,head_state=held_head.key(frame))


def bridge_pose(a,b,u):
    pose=interpolate(a,b,u)
    return replace(pose,tail=held_tail.on_release(a.tail,b.tail,u,(0.,0.),u))


def sample(frame):
    first=film_pose(FIRST_FILM_FRAME)
    if frame<LOOP_START:
        return bridge_pose(SEATED,first,ink.smooth(frame/LOOP_START))
    if frame<=LAST_FILM_CEL:
        return film_pose(FIRST_FILM_FRAME+frame-LOOP_START)
    u=ink.smooth((frame-LAST_FILM_CEL)/(LOOP_END-LAST_FILM_CEL))
    return bridge_pose(film_pose(LAST_FILM_FRAME),first,u)


def recovery(start,end,step):
    t=step/(RECOVER_STEPS+1)
    weight=ink.smooth(t)
    # The shoulders release first. A tail extended left passes under the
    # haunches on its way into the rightward fall pose.
    tail_weight=held_tail.release_time(start.tail,end.tail,t)
    pose=interpolate(start,end,weight)
    return replace(pose,tail=held_tail.on_release(start.tail,end.tail,tail_weight,start.tail_drift,t),
                   tail_smear=start.tail_smear*(1-tail_weight))


def label(frame):
    if frame<LOOP_START: return '胸腹受托'
    if frame>LAST_FILM_CEL: return '回身换气'
    film=FIRST_FILM_FRAME+frame-LOOP_START
    for stop,name in ((836,'埋头蹬脚'),(842,'仰头露齿'),(848,'低头收脚'),
                      (853,'抬脸转向右侧'),(864,'睁眼望向右侧'),(866,'低头蓄力'),
                      (869,'张嘴向左甩尾'),(874,'咬牙扫向右侧'),(879,'斜头咬牙 · 尾尖上挑'),
                      (883,'尾巴回扫'),(889,'卷尾贴向左腰')):
        if film<=stop: return name


def rump(pose):
    skin=ink.blank()
    ink.hindquarters(skin,pose.rear_toes[:2],pose.rear_toes[2:])
    dx,dy=pose.pelvis
    if abs(dx)+abs(dy)+pose.suspend<.001:
        return skin
    # Keep the sternum in place. Only the lower trunk follows the pelvis as
    # the knees tuck. The abdominal outline stays round throughout the curl.
    w=skin.width
    rows=[]
    for src in range(0,ink.SIZE+1,4):
        fraction=ink.smooth((src-153)/64)
        # A hanging cat has a narrower lower abdomen than its seated
        # haunches. Roll the flanks inward above the articulated legs.
        lower=ink.smooth((src-187)/31)
        dest=round((src+dy*fraction-7*pose.suspend*lower)*ink.S)
        scale=1-pose.suspend*(.10*fraction+.30*lower)
        def source_x(x):
            return ((x/ink.S-115-dx*fraction)/scale+115)*ink.S
        rows.append((dest,src*ink.S,source_x(0),source_x(w)))
    mesh=[]
    for a,b in zip(rows,rows[1:]):
        y0,sy0,l0,r0=a;y1,sy1,l1,r1=b
        if y1>y0:
            mesh.append(((0,y0,w,y1),(l0,sy0,l1,sy1,r1,sy1,r0,sy0)))
    return skin.transform(skin.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)


def hind_paw(body,points,near,amount,foot_only=False):
    # A bent hock, then one short round foot. Both legs have these same two
    # segments even while a foot points back up in front of the abdomen.
    ax,ay,hx,hy,tx,ty=points
    side=-1 if near else 1
    thigh=ink.bez((ax,ay),(ax+side*4,ay+3),(hx,hy-3),(hx,hy),25)
    foot=ink.bez((hx,hy),(hx+(tx-hx)*.23,hy+2),
                 (tx-(tx-hx)*.18,ty+(hy-ty)*.28),(tx,ty),25)
    path=thigh+foot[1:]
    radii=[ink.mix(10.8,8.1,ink.smooth(i/25)) for i in range(26)]
    radii += [ink.mix(8.1,10.4,ink.smooth(i/25)) for i in range(1,26)]
    out=ink.blank()
    if foot_only:
        ink.rounded_stroke(out,foot,radii[len(thigh)-1:])
    else:
        ink.rounded_stroke(out,path,radii)
    if near and not foot_only:
        # The thigh emerges from black body fur. The internal ink begins at
        # the hock rather than encircling the hip like a pasted-on roundel.
        draw=ImageDraw.Draw(out)
        for i,(x,y) in enumerate(thigh[:16]):
            r=radii[i]+1.65-3.3*ink.smooth(i/15)
            draw.ellipse(((x-r)*ink.S,(y-r)*ink.S,(x+r)*ink.S,(y+r)*ink.S),fill=ink.BLACK)
    opacity=ink.smooth(amount/.48)
    if opacity<1:
        out.putalpha(out.getchannel('A').point(lambda v:round(v*opacity)))
    body.alpha_composite(out)


def painted(p):
    tail_layer=Image.new('RGBA',(ink.SIZE*ink.S,CELL_HEIGHT*ink.S))
    radii=[ink.mix(9.4,7.4+p.curl*6,i/74)+p.curl*2.6*math.sin(math.pi*i/74)
           +p.tail_smear*6.5*math.sin(math.pi*(i/74)**2)
           for i in range(75)]
    # Leave room between the tucked feet and hanging tip. On the more
    # top-heavy 09 design the visible tail runs farther below the hocks.
    lift=6*p.suspend
    root_y=p.tail[0][1]
    tail=[(x,y-lift*(1-ink.smooth((y-root_y)/36))) for x,y in p.tail]
    ink.rounded_stroke(tail_layer,tail,radii)
    body=ink.blank()
    if p.suspend>.001:
        hind_paw(body,p.far_leg,False,p.suspend)
    body.alpha_composite(rump(p))
    if p.suspend>.001:
        # The far thigh passes behind the belly. When it folds up its foot
        # comes in front of the haunch, retaining its own rounded hind sole.
        # The two foreground wrists can still pass in front of either foot.
        _,_,_,hy,_,ty=p.far_leg
        reveal=ink.smooth((hy-ty+5)/14)
        if reveal>.001:
            hind_paw(body,p.far_leg,False,p.suspend*reveal,foot_only=True)
        hind_paw(body,p.near_leg,True,p.suspend)
        _,_,_,hy,_,ty=p.near_leg
        reveal=ink.smooth((hy-ty+5)/14)
        if reveal>.001:
            hind_paw(body,p.near_leg,True,p.suspend*reveal,foot_only=True)
    ink.forepaw(body,p.shoulders[:2],p.paws[:2],-1,p.bearing,p.elbows[:2])
    ink.forepaw(body,p.shoulders[2:],p.paws[2:],1,p.bearing,p.elbows[2:])
    base=ink.face(p.eyes,p.shock,p.gaze,p.neutral)
    skull=held_head.draw(p.head_state,base)
    skull=skull.rotate(p.nod,Image.Resampling.BICUBIC,center=(109*ink.S,153*ink.S))
    body.alpha_composite(skull,tuple(round(v*ink.S) for v in p.neck))
    tail_layer.alpha_composite(body,(0,-round(lift*ink.S)))
    body=tail_layer
    if abs(p.roll)>.001:
        body=body.rotate(p.roll,Image.Resampling.BICUBIC,center=(111*ink.S,170*ink.S))
    raw=body.resize((ink.SIZE,CELL_HEIGHT),ink.HQ)
    opa=raw.getchannel('A').point(lambda v:255 if v>=96 else 0)
    rim=Image.new('RGBA',raw.size,'white')
    rim.putalpha(opa.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.36)))
    rim.alpha_composite(raw)
    return rim


def floor(raster):
    return raster.getchannel('A').point(lambda v:255 if v>=100 else 0).getbbox()[3]


def _bounds(frame):
    alpha=frame.getchannel('A')
    ink_box=alpha.point(lambda v:255 if v>=100 else 0).getbbox()
    rim_box=alpha.point(lambda v:255 if v>=16 else 0).getbbox()
    if not ink_box or not rim_box:
        raise ValueError('Empty hold frame')
    if (rim_box[0]<1 or rim_box[1]<1 or rim_box[2]>=frame.width
            or rim_box[3]>=frame.height):
        raise ValueError(f'Visible rim touches the {frame.size} cell border: {rim_box}')
    return ink_box


def cells(pose):
    raw=painted(pose)
    _bounds(raw)
    out=Image.new('RGBA',raw.size)
    out.alpha_composite(raw,(0,round(pose.alignment)))
    return out


def draw_atlas(poses,cols):
    atlas=Image.new('RGBA',(cols*ink.SIZE,math.ceil(len(poses)/cols)*CELL_HEIGHT))
    bottoms=[]
    previous=None
    for n,p in enumerate(poses):
        if p!=previous:
            f=cells(p)
            previous=p
        bb=_bounds(f)
        if min(bb[:2])<=1 or bb[2]>=f.width-1 or bb[3]>=f.height-1:
            raise ValueError(f'cell {n} clips the atlas border: {bb}')
        bottoms.append(bb[3])
        atlas.paste(f,(n%cols*ink.SIZE,n//cols*CELL_HEIGHT))
    return atlas,bottoms


def main():
    seat_dy=224-floor(painted(SEATED))
    release_dy=224-floor(painted(RELEASED))
    poses=[replace(sample(i),alignment=seat_dy) for i in range(LOOP_END+1)]
    let_go=replace(RELEASED,alignment=release_dy)
    hold,bottoms=draw_atlas(poses,ink.COLS)
    first=hold.crop((0,0,ink.SIZE,CELL_HEIGHT))
    for actual,original in ((first,ink.SIT),(cells(let_go),ink.HELD)):
        assert actual.crop((0,0,ink.SIZE,ink.SIZE)).tobytes()==ink.render(original).tobytes()
        assert actual.crop((0,ink.SIZE,ink.SIZE,CELL_HEIGHT)).getchannel('A').getbbox() is None
        assert floor(actual)==224
    hold.save(ink.OUT/'hold.png',optimize=True)
    # A filmed drawing may be exposed repeatedly. Identical poses share
    # one release strip; the visible hold timeline still keeps every beat.
    unique=list(dict.fromkeys(poses))
    release_start={p:i*RECOVER_STEPS for i,p in enumerate(unique)}
    release_bottoms=[]
    for phase,pose in enumerate(unique):
        poses_on_release=[recovery(pose,let_go,step) for step in range(1,RECOVER_STEPS+1)]
        strip,bounds=draw_atlas(poses_on_release,RECOVER_STEPS)
        strip.save(ink.OUT/f'recover-{phase}.png')
        release_bottoms.extend(bounds)
    # Keep the original sheet layout in the recording manifest. At runtime,
    # only the six cels for the phase where the mouse was released are decoded.
    columns=math.ceil(math.sqrt(len(release_bottoms)))
    meta=dict(size=ink.SIZE,cellHeight=CELL_HEIGHT,columns=ink.COLS,fps=FPS,loopStart=LOOP_START,
              loopEnd=LOOP_END,recoverSteps=RECOVER_STEPS,recoverColumns=columns,
              frames=[dict(i=i,t=round(i/FPS,5),label=label(i),bottom=bottoms[i],
                           recoverStart=release_start[p],
                           recoverBottoms=release_bottoms[release_start[p]:release_start[p]+RECOVER_STEPS])
                      for i,p in enumerate(poses)])
    (ink.OUT/'hold.json').write_text(json.dumps(meta,ensure_ascii=False,separators=(',',':'))+'\n')


if __name__=='__main__':
    main()
