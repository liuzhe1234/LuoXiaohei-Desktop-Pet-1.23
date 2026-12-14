"""Retarget the four tooth drawings visible in the film close-up, in jaw space."""
from PIL import Image, ImageDraw, ImageChops

import bake as ink


# Cross sections measured perpendicular to the bite in ep691033 at frames
# 839, 867, 870 and 875. Each stores the top lip, lower lip and tooth seam.
# The open drawing carries two edges of the visible turquoise mouth instead.
X = (-.99,-.94,-.82,-.65,-.45,-.25,0,.25,.45,.65,.82,.94,.99)
LIFT = (
    (.28,.17,-.33,-.61,-.85,-.97,-.98,-.87,-.78,-.59,-.38,-.11,.09),
    (.60,.79,.93,1.,.99,.93,.84,.80,.81,.79,.71,.60,.37),
    (.31,.34,.47,.42,-.04,-.09,-.08,-.055,.005,.09,.12,.15,.20))
# The near upper tooth projects into the open mouth. Sampled lip and enamel
# boundaries stay independent; a smooth, constant-width ring loses that tip.
OPEN = (
    (.06,-.24,-.66,-.76,-.78,-.79,-.85,-.87,-.80,-.64,-.36,-.04,.15),
    (.16,.44,.87,.96,1.02,1.05,1.13,1.14,1.13,1.04,.85,.56,.30),
    (.10,-.04,-.09,-.42,-.55,-.58,-.59,-.66,-.55,-.40,-.16,.09,.20),
    (.11,.31,.55,.70,.81,.85,.86,.82,.77,.66,.49,.35,.24))
CLENCH = (
    (-.04,-.61,-.98,-.93,-.95,-.92,-.95,-1.,-.99,-.93,-.67,-.33,.11),
    (.24,.50,.60,.73,.88,.91,.96,.96,.99,.94,.89,.57,.34),
    (.09,.08,-.06,-.23,-.13,-.12,-.09,-.15,-.14,.015,.17,.06,.10))
TILT = (
    (.01,-.38,-.70,-.77,-.73,-.80,-.91,-.98,-.98,-.90,-.64,-.25,.08),
    (.25,.44,.60,.74,.83,.90,.96,.99,.98,.97,.82,.58,.28),
    (.12,.12,.17,-.07,-.11,-.13,-.06,-.13,-.06,.26,.28,.04,.12))
QUIET = (
    (-.07,-.35,-.58,-.76,-.89,-.97,-1.,-.97,-.89,-.76,-.58,-.35,-.07),
    (.07,.35,.58,.76,.89,.97,1.,.97,.89,.76,.58,.35,.07),
    (0.,)*13)


def _curve(points, closed=False):
    """Round the sampled contours without faceting on a scaled-up pet."""
    path=[]
    count=len(points)
    for i in range(count if closed else count-1):
        a,b=points[i],points[(i+1)%count]
        before=points[(i-1)%count] if closed or i else a
        after=points[(i+2)%count] if closed or i+2<count else b
        c=tuple(a[j]+(b[j]-before[j])/6 for j in (0,1))
        d=tuple(b[j]-(after[j]-a[j])/6 for j in (0,1))
        arc=ink.bez(a,c,d,b,6)
        path.extend(arc[1:] if path else arc)
    return path


def draw(layer, form, weights, coords, hidden=0.):
    # Sink the enamel behind the closing lips. A hidden cel carries no
    # mouth pigment, so exclude it before blending the visible materials.
    if hidden>=.76:
        return
    if hidden:
        weights=tuple(w/(1-hidden) for w in weights)
    upper, opened, clench, tilt=weights
    quiet=max(0.,1-sum(weights))
    forms=((QUIET,quiet),(LIFT,upper),(OPEN,opened),(CLENCH,clench),(TILT,tilt))
    def profile(row):
        return [sum(w*s[min(row,len(s)-1)][i] for s,w in forms) for i in range(len(X))]
    # In a shut mouth the two inner curves coincide, articulating the small
    # hooks at the corners. Opening separates them into two solid tooth rows.
    top,bottom,seam,lower=(profile(i) for i in range(4))
    if hidden:
        opening=1-ink.smooth(hidden/.76)
        # Follow the local bite line as the corners shut. Moving the lips
        # over the existing tooth seam keeps its corner folds recognisable.
        middle=[(a+b)*.5 for a,b in zip(seam,lower)]
        top,bottom,seam,lower=(
            [ink.mix(mid,y,opening) for mid,y in zip(middle,edge)]
            for edge in (top,bottom,seam,lower))
    _,_,rx,ry,*_=form
    def path(values):
        return [coords(form,x*rx,y*ry) for x,y in zip(X,values)]
    top,bottom,seam,lower=map(path,(top,bottom,seam,lower))
    outline=_curve(top+bottom[::-1],True)
    visible=sum(weights)
    papercool=tuple(round(a*quiet+b*upper+c*(opened+clench+tilt))
                    for a,b,c in zip((111,155,151),(248,248,242),(233,246,237)))
    pen=ImageDraw.Draw(layer)
    pen.polygon(ink.scaled(outline),fill=papercool)
    # A dark, narrow lip against the black fur. The pale teeth and darker
    # dividing line must remain distinct at the actual 140 px desktop scale.
    border=tuple(round(ink.mix(a,b,visible)) for a,b in zip(ink.INK,(49,50,43)))
    pen.line(ink.scaled(outline+[outline[0]]),fill=border,width=round(2*ink.S),joint='curve')
    if visible<.01:
        return
    top_edge=_curve(seam)
    bottom_edge=_curve(lower)
    inset=Image.new('RGBA',layer.size)
    art=ImageDraw.Draw(inset)
    seam_color=tuple(round(ink.mix(a,b,visible)) for a,b in zip(papercool,(73,91,84)))
    if hidden:
        # When both lips meet, the last thin line belongs to the muzzle.
        seam_color=tuple(round(ink.mix(a,b,opening)) for a,b in zip((48,31,21),seam_color))
    if opened>.01:
        art.polygon(ink.scaled(top_edge+bottom_edge[::-1]),fill=(95,167,155))
        art.line(ink.scaled(bottom_edge),fill=seam_color,width=max(1,round(2.3*opened*ink.S)),joint='curve')
    art.line(ink.scaled(top_edge),fill=seam_color,width=max(1,round((2.4+.7*tilt)*visible*ink.S)),joint='curve')
    mask=Image.new('L',layer.size)
    ImageDraw.Draw(mask).polygon(ink.scaled(outline),fill=255)
    inset.putalpha(ImageChops.multiply(mask,inset.getchannel('A')))
    layer.alpha_composite(inset)
