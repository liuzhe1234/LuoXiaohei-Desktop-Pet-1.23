"""Low release, staged for the 09 cat and a horizontal desktop ledge.

The four corners, front-facing chin rest and relaxed hind legs are different
poses, not a turn to the rear. The anchors below are in 240 px pet space.
Only the face travels with the head. Each toe, the hips, and all four tail
control points follow their own arcs. No composited cat is ever rescaled.
"""
import math
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageChops, ImageFilter
import bake
from bake import S, bez, mix, smooth, scaled, BLACK, INK


def track(i, keys):
    """Cubic in-betweens, with a zero tangent at every direction change."""
    def slope(j, k):
        if not 0 < j < len(keys) - 1:
            return 0.
        a, b, c = keys[j-1:j+2]
        u = (b[k] - a[k]) / (b[0] - a[0])
        v = (c[k] - b[k]) / (c[0] - b[0])
        return 2*u*v/(u+v) if u*v > 0 else 0.

    j = next(n for n in range(len(keys)-1) if i <= keys[n+1][0])
    a, b = keys[j:j+2]
    dt = b[0] - a[0]
    t = (i - a[0]) / dt
    return [mix(a[k], b[k], smooth(t)) + dt*t*(1-t)*(
        (1-t)*slope(j,k) - t*slope(j+1,k)) for k in range(1, len(a))]


# Face centre at the chin, scale of the skull, pitch of the ears, and roll.
# Hold the chin at the sill while the eyes and tail finish moving.
HEAD = [
    (0,109,168,1,1,-2), (2,112,177,.97,.96,-4),
    (5,119,199,.87,.87,-6), (7,119,208,.83,.84,-4),
    (9,116,208,.85,.84,-2), (10,113,208,.87,.83,-1), (11,110,212,.89,.81,0),
    (12,106,218,.91,.76,1), (14,103,221,.92,.73,2),
    (17,102,219,.905,.795,1), (20,102,220,.905,.785,.5),
    (25,102,220,.905,.785,.5), (28,102,219,.905,.795,.5),
    (31,102,211,.92,.835,-1), (34,102,194,.95,.92,-3),
    (37,106,171,.99,1.01,-2), (39,109,163,1,1.01,.6),
    (42,109,168,1,1,0)]
# Surprise is a change in pupil size. The gaze initially follows the sill,
# then travels upward before the first push from the forelegs.
EYES = [
    (0,.18,0), (3,.42,-.33), (7,.55,-.53), (10,.64,-.54),
    (14,.68,-.2), (18,.56,-.06), (24,.56,-.06),
    (28,.5,.68), (31,.41,.76), (35,.23,.33),
    (38,.08,.04), (41,0,0), (42,0,0)]
# Front, screen left then right. Left pad touches one exposure earlier.
FRONT = [
    (0,81,194,139,191), (2,69,206,157,199), (5,42,209,188,202),
    (7,34,207,194,205), (9,26,208,189,204),
    (10,23,209,185,205), (11,23,209,185,209),
    (15,23,209,185,209), (24,23,209,185,209), (29,23,209,185,209),
    (32,32,209,180,209), (35,61,209,167,209),
    (38,87,211,135,211), (40,95,215,123,215), (42,94,215,124,215)]
# Hips, then the toes beyond them. Hind feet fan out *behind* the ears.
REAR = [
    (0,115,178,88,205,153,204), (2,118,160,73,178,166,177),
    (4,121,129,55,124,182,125), (6,120,98,47,76,194,86),
    (7,120,88,42,68,198,79), (8,120,89,41,70,199,80),
    (10,122,111,37,97,204,102), (11,124,125,37,112,204,118), (12,127,143,37,129,204,138),
    (14,132,167,36,157,203,175), (16,133,175,35,165,202,186),
    (20,133,175,35,164,202,186), (29,133,175,35,164,202,186),
    (32,130,175,42,170,195,186), (35,121,178,67,188,173,193),
    (38,114,182,90,201,142,200), (42,115,183,93,202,138,201)]
# The curl straightens tip-last and gives a small answering flick at rest.
TAIL = [
    (0,144,195,157,211,185,215,177,177),
    (2,142,171,190,189,206,154,196,126),
    (4,132,132,169,121,192,84,174,60),
    (6,119,96,142,74,147,33,120,22),
    (7,117,87,135,68,142,27,112,15),
    (9,118,94,137,62,145,20,121,15),
    (11,128,132,148,76,166,30,163,24),
    (13,145,164,178,122,206,99,206,61),
    (16,155,175,193,149,222,152,225,122),
    (19,157,171,187,139,212,158,228,156),
    (22,157,171,187,139,212,153,228,149),
    (24,157,171,187,139,212,155,228,151),
    (27,157,171,187,139,212,160,227,138),
    (29,157,171,187,139,212,155,227,146),
    (32,153,179,190,158,216,176,224,160),
    (35,148,189,189,171,217,210,217,169),
    (38,144,195,161,211,204,217,195,179),
    (40,144,195,157,211,186,209,174,185),
    (42,144,195,157,211,188,209,176,183)]


class PawSize(NamedTuple):
    """Changes in drawing units, applied only while opening and lying flat."""
    front_reach: float
    front_wrist: float
    front_tip: float
    hind_reach: float
    hind_ankle: float
    hind_tip: float


# Keep all head, gaze, pelvis, tail and exposure keys from the first mat.
# Round out the supporting paws. The more distant hind feet read smaller.
MAT_PAWS = PawSize(6, 2.8, 3, -6, -1.4, -1.6)
ORIGINAL_PAWS = PawSize(0, 0, 0, 0, 0, 0)


def rump(stage, i, hip, toes, ankle_delta, tip_delta):
    # Fold the back under the chin on the way down. There is just one ink
    # contour around the haunches and legs, including at the two far heels.
    x,y = hip
    stretch = smooth((i-1)/4) * (1-smooth((i-34)/5))
    body = bake.blank()
    if stretch < 1:
        tucked = bake.blank()
        bake.hindquarters(tucked, toes[:2] if i<=1 else (93,202),
                          toes[2:] if i<=1 else (138,201))
        body.alpha_composite(tucked, (0, -round(50*stretch*S)))
    if not stretch:
        stage.alpha_composite(body)
        return
    layer = bake.blank()
    width = 30 + 22*stretch
    top = y-17*stretch-44*(1-stretch)
    bottom = min(215, y+48)-39*(1-stretch)
    paths = []
    for side, end in ((-1,toes[:2]), (1,toes[2:])):
        start = (x+side*19, y+7)
        delta = end[0]-start[0]
        paths.append(bez(start,(start[0]+delta*.35,y-2),
                         (end[0]-delta*.31,end[1]-3),end,70))
    d = ImageDraw.Draw(layer)
    for border, color in ((1.65,INK),(-1.65,BLACK)):
        d.ellipse(scaled([(x-width-border,top-border),
                          (x+width+border,bottom+border)]),fill=color)
        for path in paths:
            for j,(px,py) in enumerate(path):
                u = j/(len(path)-1)
                radius = (mix(20,11.3,smooth(u/.85)) + 1.6*smooth((u-.78)/.22))*stretch+border
                # Leave the hip joint alone. Blend from ankle to toe.
                radius += stretch*smooth(u/.55)*mix(ankle_delta,tip_delta,smooth((u-.60)/.40))
                if radius>0:
                    d.ellipse(scaled([(px-radius,py-radius),(px+radius,py+radius)]),fill=color)
    if stretch < 1:
        # A second outline where the two solids overlap reads as a belt.
        # Ink only the exterior of the union as the hind legs tuck in.
        mask = ImageChops.lighter(layer.getchannel('A'), body.getchannel('A'))
        interior = mask.filter(ImageFilter.MinFilter(2*round(3.3*S)+1))
        layer = Image.new('RGBA', stage.size, INK)
        layer.paste(BLACK, (0,0,*stage.size), interior)
        layer.putalpha(mask)
    stage.alpha_composite(layer)


def render_frame(i, paws=MAT_PAWS):
    if i in (0,45):
        return bake.render(bake.HELD if i==0 else bake.SIT)
    # Give the hips three extra in-betweens after both pads have landed.
    if i > 11:
        i = 11 + (i-11)*.5 if i < 17 else i-3
    stage = bake.blank()
    x,y,sx,sy,roll = track(i, HEAD)
    shock,look = track(i, EYES)
    lx,ly,rx,ry = track(i, FRONT)
    hx,hy,*feet = track(i, REAR)
    tail = track(i, TAIL)
    sit = smooth((i-34)/8)
    curve = bez(*zip(tail[::2],tail[1::2]),100)
    thin = smooth((i-8)/10) * (1-smooth((i-30)/8))
    bake.rounded_stroke(stage, curve, [mix(9.4-1.5*thin,7.4+sit*6-1.8*thin,u/100)
        + sit*2.6*math.sin(math.pi*u/100) for u in range(101)])
    # Let the nearer feet spread further in the air, then plant them
    # before loading the wrists. The pelvis settles a few drawings later.
    opening = smooth((i-1)/4)
    airborne = opening*(1-smooth((i-7)/3))
    trailing = opening*(1-smooth((i-8)/6))
    extended = opening*(1-smooth((i-31)/8))
    # Preserve the outside edge of a resting hind paw if its tip shrinks.
    reach = paws.hind_reach*trailing - min(0.,paws.hind_tip)*(extended-trailing)
    feet[0] -= reach
    feet[2] += reach
    rump(stage,i,(hx,hy),feet,paws.hind_ankle*extended,paws.hind_tip*extended)
    spread = smooth(i/5)*(1-smooth((i-32)/9))
    shoulder = mix(167+22*sit, y-25, spread)
    for side,tx,ty,base in ((-1,lx,ly,89+3*sit),(1,rx,ry,136-8*sit)):
        root = (mix(base,x+side*29,spread),shoulder-(side==1))
        load = smooth((i-9-(side==1))/2)
        # Offset the new radius so the sole, not the paw centre, keeps
        # the original y coordinate. Keep its contact inside the ledge.
        tx += side*(paws.front_reach*airborne - max(0.,paws.front_tip)*.72*(extended-airborne))
        tip = paws.front_tip*extended
        bake.forepaw(stage,root,(tx,ty-tip),side,load,(0,-6*spread),
                     wrist_delta=paws.front_wrist*extended,tip_delta=tip)
    skull = bake.face(1, shock, 1-smooth(i/6), sit, look)
    if 38 < i < 41:
        # Settle into the original 09 ink over the last three exposures.
        skull = Image.blend(skull,bake.source_head,smooth((i-38)/3))
    skull = skull.resize((round(skull.width*sx),round(skull.height*sy)),bake.HQ)
    centre = (109*S*sx,168*S*sy)
    skull = skull.rotate(roll,Image.Resampling.BICUBIC,center=centre)
    stage.alpha_composite(skull,(round(x*S-centre[0]),round(y*S-centre[1])))
    return bake.sticker(stage)
