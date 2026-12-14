"""Hand-drawn head cels for 《精彩看点11》, film frames 828–889 at 25 fps.

key() gives interpolable weights. draw() uses the same scalp, ears, eyelids,
pupils and jaws across cels, including an arbitrary in-between on release.
Coordinates and ink are in the 09 atlas's original camera and drawing space.
"""
import math
from bisect import bisect_right
from PIL import Image, ImageChops, ImageDraw, ImageMorph
import bake as ink
import held_mouth
import held_cranium
import held_eyes


# Head landmarks are crown, right cheek, lower jaw, left cheek. Each ear is
# its upper attachment, tip, lower attachment and visible inner-ear width.
# Mouth records carry centre, radii, slant, amount of tooth and open cavity.
BASE=(
    (103,39,175,113,102,165,35,113),
    (100,51,68,24,35,103,0),(117,40,194,47,173,124,1),
    (99,154,7.0,8,-9,0,0))
# Absolute 25 fps film frames at which the head or either ear/eye changes.
EXPOSURES=(828,830,832,835,837,839,841,843,845,847,849,851,854,
           865,867,870,871,873,875,879,884)
FRAME_GROUP=(0,0,0,0,1,1,1,2,2,2,3,3,4,3,5,6,6,7,7,7,7)
SHAPES=tuple(held_cranium.forms(n) for n in EXPOSURES)
NEUTRAL=(0.,)*len(SHAPES)


def _unit(i):
    return tuple(float(i==j) for j in range(len(SHAPES)))


def key(film_frame):
    # Hold each source exposure until the last integer frame which shows it.
    # Subframes may blend only after that final displayed frame.
    i=max(0,bisect_right(EXPOSURES,film_frame)-1)
    if i==len(EXPOSURES)-1 or film_frame<=EXPOSURES[i+1]-1:
        return _unit(i)
    u=ink.smooth(film_frame-(EXPOSURES[i+1]-1))
    return tuple(ink.mix(a,b,u) for a,b in zip(_unit(i),_unit(i+1)))


def _head_values(state):
    active=[(s,w) for s,w in zip(SHAPES,state) if w]
    rest=1-sum(w for _,w in active)
    return [tuple(coord*rest+sum(w*s[g][j] for s,w in active)
                  for j,coord in enumerate(group)) for g,group in enumerate(BASE)]


def _coords(form,x,y):
    cx,cy,_,_,a,*_=form
    a=math.radians(a)
    return cx+x*math.cos(a)-y*math.sin(a),cy+x*math.sin(a)+y*math.cos(a)


def _quiet_mouth(layer,form):
    x,y,rx,ry,angle,teeth,cavity=form
    if rx<.5 or ry<.5:
        return
    # A pinched near corner and raised far corner follow the jaw direction.
    # The open teal cavity is bounded above and below by the two tooth rows.
    def q(x,y):return _coords(form,x*rx,y*ry)
    shape=[
        ((-.98,-.22),(-.72,-.75),(-.47,-.67)),
        ((-.18,-.64),(.05,-.94),(.30,-.98)),
        ((.53,-1.05),(.82,-.77),(.94,-.54)),
        ((1.08,-.25),(1.04,.37),(.84,.55)),
        ((.48,.84),(.06,.57),(-.34,.73)),
        ((-.58,.87),(-.89,.91),(-.99,.49)),
        ((-1.06,.27),(-1.04,.02),(-.98,-.12))]
    color=tuple(round(ink.mix(a,b,teeth)) for a,b in zip((108,154,153),(250,247,230)))
    ink.skin(layer,q(-.98,-.12),[tuple(q(*v) for v in seg) for seg in shape],
             fill=color,outline=ink.INK,width=2.6)


def _anchors(forms,eyes):
    hull,le,re,mouth=forms
    pts=list(zip(hull[::2],hull[1::2]))
    for ear in (le,re):
        pts.extend(zip(ear[:6:2],ear[1:6:2]))
    pts.extend(held_eyes.anchors(eyes))
    pts.append(mouth[:2])
    return pts


BASE_ANCHORS=_anchors(BASE,held_eyes.pose((),()))


def _registered(base,forms,eyes):
    # Take the actual 09 drawing along with the moving cheek, ears and iris
    # centres. This also retains the slightly different held-to-fall base cel.
    if base.size!=ink.source_head.size:
        raise ValueError('Expected the original supersampled 09 canvas')
    targets=_anchors(forms,eyes)
    anchors=[(x,y,a-x,b-y) for (a,b),(x,y) in zip(BASE_ANCHORS,targets)]
    def uv(x,y):
        total=dx=dy=0.
        for ax,ay,vx,vy in anchors:
            w=1/((x-ax)**2+(y-ay)**2+8)**2
            total+=w;dx+=w*vx;dy+=w*vy
        return ((x+dx/total)*ink.S,(y+dy/total)*ink.S)
    divisions=list(range(0,ink.SIZE+1,8))
    mapped=[[uv(x,y) for x in divisions] for y in divisions]
    mesh=[]
    for j,y in enumerate(divisions[:-1]):
        for i,x in enumerate(divisions[:-1]):
            bbox=(x*ink.S,y*ink.S,(x+8)*ink.S,(y+8)*ink.S)
            quad=mapped[j][i]+mapped[j+1][i]+mapped[j+1][i+1]+mapped[j][i+1]
            mesh.append((bbox,quad))
    return base.transform(base.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)


DILATE=ImageMorph.MorphOp(op_name='dilation8')
ERODE=ImageMorph.MorphOp(op_name='erosion8')
HALF=[0]*128+[255]*128
STEP=[0]*128+[9]*128
FIELD_SIZE=(360,270)
FIELD_CROP=(0,0,ink.SIZE*ink.S,180*ink.S)


def _regions(image):
    reduced=image.crop(FIELD_CROP).resize(FIELD_SIZE,Image.Resampling.LANCZOS)
    red,green,blue,alpha=reduced.split()
    # Nested fields keep the two sides of one ink line on the same edge.
    inkfield=red.point(lambda x:255 if x>=43 else 0)
    white=blue.point(lambda x:255 if x>=192 else 0)
    ear=ImageChops.subtract(green,blue).point(lambda x:255 if x>=44 else 0)
    mouth=ImageChops.subtract(blue,red).point(lambda x:255 if x>=11 else 0)
    return [alpha]+[ImageChops.multiply(m,alpha) for m in (inkfield,white,ear,mouth)]


def _distance(mask):
    inner=outer=mask.point(HALF)
    field=Image.new('L',mask.size)
    for _ in range(12):
        field=ImageChops.add(field,inner.point(STEP))
        field=ImageChops.add(field,outer.point(STEP))
        inner=ERODE.apply(inner)[1];outer=DILATE.apply(outer)[1]
    return field


def _ink_transition(registered,vector,u):
    # Interpolate signed contour distances, then paint once. An eye, pupil or
    # skull has one boundary throughout, even if an old cel uses thicker ink.
    masks=[]
    for a,b in zip(_regions(registered),_regions(vector)):
        field=Image.blend(_distance(a),_distance(b),u)
        mask=field.point(lambda x:max(0,min(255,round(127.5+(x-108)*19.5))))
        masks.append(mask.resize((FIELD_CROP[2],FIELD_CROP[3]),Image.Resampling.LANCZOS))
    alpha,warm,white,ear,mouth=masks
    fused=Image.new('RGBA',alpha.size,ink.BLACK)
    for mask,rgb in ((warm,ink.INK),(white,(252,252,248)),(ear,(197,199,97)),(mouth,(113,155,151))):
        fused.paste(rgb,(0,0,*fused.size),mask)
    fused.putalpha(alpha)
    cel=ink.blank()
    cel.paste(fused,(0,0))
    # At either end the registered contour is already stationary. Retain its
    # original antialiasing and palette before and after crossing the join.
    if u<.13:
        return Image.blend(registered,cel,ink.smooth(u/.13))
    if u>.87:
        return Image.blend(cel,vector,ink.smooth((u-.87)/.13))
    return cel


def draw(expression,base_head):
    if not any(expression):
        return base_head
    forms=_head_values(expression)
    eyes=held_eyes.pose(EXPOSURES,expression)
    amount=sum(expression)
    if amount<.24:
        registered=_registered(base_head,forms,eyes)
        if amount<=.06:
            return registered
    hull,_,_,mouth=forms
    layer=ink.blank()
    held_cranium.draw_ears(layer,expression,EXPOSURES,BASE)
    held_cranium.draw_skull(layer,expression,EXPOSURES,BASE[0])
    groups=[sum(w for w,g in zip(expression,FRAME_GROUP) if g==i) for i in range(8)]
    eyes_layer=ink.blank()
    held_eyes.draw(eyes_layer,eyes)
    mask=held_cranium.face_mask(layer.size,expression,EXPOSURES,BASE[0])
    eyes_layer.putalpha(ImageChops.multiply(eyes_layer.getchannel('A'),mask))
    layer.alpha_composite(eyes_layer)
    tooth_weights=tuple(groups[i] for i in (1,5,6,7))
    if any(tooth_weights):
        # A tucked muzzle hides the bite under the cheeks. Its hidden share
        # controls the lip opening; only an actual resting mouth adds teal.
        hidden=sum(w for w,shape in zip(expression,SHAPES) if shape[-1][2]==0)
        held_mouth.draw(layer,mouth,tooth_weights,_coords,hidden)
    else:
        _quiet_mouth(layer,mouth)
    if amount<.24:
        return _ink_transition(registered,layer,ink.smooth((amount-.06)/.18))
    return layer
