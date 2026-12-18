"""Two foreground paw cels cut from frame zero of the selected 09 GIF."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw

# Paths in source pixels. The open ink lines where wrist and palm meet are part of the cel.
PAWS={
    'raised': ((83,170),[(65,159),(66,155),(69,151),(73,148),(78,145),(84,144.7),
              (89,145.6),(93,148),(96,152),(98,157),(100,164),(100,172),(98,176),
              (97,186),(96,190),(92,193),(87,195.8),(81,196),(76,195),(71,191),
              (67.5,185),(65.4,179),(64.5,171)]),
    'down': ((124,209),[(109,185),(110,180),(113,176),(118,174),(124,173),(131,174),(137,176),(141,180),(143.5,185),
              (143,194),(142,204),(140,211),(137,215),(132,218.5),(127,220),(121,220),
              (115,219),(110,217),(107,213),(106.7,208)])
}

@lru_cache(maxsize=4)
def paw_cel(name,scale):
    anchor,path=PAWS[name]
    source=Path(__file__).resolve().parents[1]/'Original'/'licking the claw.gif'
    with Image.open(source) as im:
        original=im.convert('RGBA')
    # Tight crop plus a transparent rotation margin. Anchor stays at the center.
    x,y=anchor
    radius=30
    crop=original.crop((x-radius,y-radius,x+radius,y+radius)).resize((2*radius*scale,)*2,Image.Resampling.BICUBIC)
    mask=Image.new('L',crop.size)
    ImageDraw.Draw(mask).polygon([((px-x+radius)*scale,(py-y+radius)*scale) for px,py in path],fill=255)
    crop.putalpha(mask)
    return crop

@lru_cache(maxsize=128)
def moving_palm(right,phase,scale):
    """Interpolate a single opaque outline from lifted to planted along matching rows."""
    from PIL import ImageOps
    up=paw_cel('raised',scale);down=paw_cel('down',scale)
    if right:up=ImageOps.mirror(up)
    else:down=ImageOps.mirror(down)
    if phase==0:return up
    if phase==32:return down
    u=phase/32
    am=up.getchannel('A');bm=down.getchannel('A')
    ay,az=am.getbbox()[1::2];by,bz=bm.getbbox()[1::2]
    y0=round(ay*(1-u)+by*u);y1=round(az*(1-u)+bz*u)
    palm=Image.new('RGBA',up.size)
    for y in range(y0,y1):
        f=(y-y0+.5)/(y1-y0)
        ya=min(az-1,int(ay+f*(az-ay)));yb=min(bz-1,int(by+f*(bz-by)))
        a=up.crop((0,ya,up.width,ya+1));b=down.crop((0,yb,down.width,yb+1))
        boxa=a.getbbox();boxb=b.getbbox()
        if not boxa or not boxb:continue
        x0=round(boxa[0]*(1-u)+boxb[0]*u);x1=round(boxa[2]*(1-u)+boxb[2]*u)
        size=(max(1,x1-x0),1)
        a=a.crop(boxa).resize(size,Image.Resampling.BICUBIC)
        b=b.crop(boxb).resize(size,Image.Resampling.BICUBIC)
        palm.paste(Image.blend(a,b,u),(x0,y))
    return palm


def foreleg(right, shoulder, tip, scale, *, plant=None, air=0, splay=0, weight=0):
    """Return one opaque limb, its offset and the centre of the visible paw.

    The planted 09 cel ends at an open wrist. Continue its two sides up to
    the shoulder before layering the cheek. The lifted cel folds towards
    the chest instead, keeping the elbow below the paw even when it crosses
    the eye. A cuff must never be drawn as a second, detached capsule.
    """
    import math
    from PIL import ImageFilter
    x,y=tip
    sx,sy=shoulder
    u=min(1,max(0,(y-169)/34)) if plant is None else plant
    if plant is None:
        u=u*u*(3-2*u)
    u+=air*(1-u)
    cx=x+(0 if right else 3)*(1-u)
    cy=y+2*(1-u)
    angle=max(-28,min(28,(x-(124 if right else 80))*.48))
    angle+=(math.degrees(math.atan2(sx-cx,cy-sy))-angle)*splay
    # The wrist follows the inside of the bent arm. An extended foot is
    # centred above the point where the toe rests on the ledge.
    palm=moving_palm(right,round(u*32),scale)
    if abs(angle)>.05:
        palm=palm.rotate(-angle,resample=Image.Resampling.BICUBIC)
    left=math.floor(min(sx,cx)-36)
    top=math.floor(min(sy,cy)-37)
    size=((math.ceil(max(sx,cx))+36-left)*scale,(math.ceil(max(sy,cy))+48-top)*scale)
    mask=Image.new('L',size)
    pos=(round((cx-left-30)*scale),round((cy-top-30)*scale))
    mask.paste(palm.getchannel('A').point(lambda v:255 if v>=128 else 0),pos)
    pen=ImageDraw.Draw(mask)
    # The elbow bends inwards as the wrist rises. Cover the wrist opening
    # with a tapered stroke whose cap is fully inside the opaque palm.
    ax=sx+(1-u)*(2 if right else -2)
    ay=sy+max(0,180-sy)*(1-u)
    ex=cx+(1-u)*(-4 if right else 5)
    ey=cy+8-20*u
    # Round the wrist along the palm axis. Its open horizontal crop must
    # stay entirely inside the new arm even on a diagonally planted paw.
    if u>.15:
        a=math.radians(angle)
        for h in range(18,25):
            x0=(cx+math.sin(a)*h-left)*scale
            y0=(cy-math.cos(a)*h-top)*scale
            r=(15.6*min(1,(u-.15)/.58))*scale
            pen.ellipse((x0-r,y0-r,x0+r,y0+r),fill=255)
    for i in range(49):
        t=i/48
        px=ax+(ex-ax)*t+(1 if right else -1)*(3+20*(1-u))*t*(1-t)
        py=ay+(ey-ay)*t+14*t*(1-t)*(1-u)
        r=(12.8+u*1.7)*(1-t)+(14+u*1.7)*t
        a=(px-left)*scale;b=(py-top)*scale;r*=scale
        pen.ellipse((a-r,b-r,a+r,b+r),fill=255)
    if weight:
        # The upper foreleg bends about the wrist under the sniffing head.
        # Move the outline before inking, tapering the offset to zero at the
        # planted wrist so there is no seam through the palm.
        for row in range(max(0,round((176-top)*scale))):
            bend=min(1,max(0,(176-top-row/scale)/19))
            dx=round(weight*scale*bend*bend*(3-2*bend))
            if dx:mask.paste(mask.crop((0,row,size[0],row+1)),(dx,row))
    # Draw a single contour around the union. Reuse the approved 09 palm
    # texture only on the closed end, away from its original cut line.
    mask=mask.filter(ImageFilter.GaussianBlur(scale*1.65)).point(lambda x:255 if x>=120 else 0)
    body=Image.new('RGBA',size,(83,53,34))
    body.putalpha(mask)
    core=mask.filter(ImageFilter.MinFilter(2*round(3.3*scale)+1))
    body.paste((0,0,0,255),(0,0,*size),core)
    if u<.08 or (u>.92 and abs(cx-sx)<8 and not air):
        texture=palm.copy()
        gate=Image.new('L',palm.size)
        d=ImageDraw.Draw(gate)
        if u<.08:
            # A small gap in the original outline opened into the chest.
            # Close it when the hand is lifted clear of the body.
            d.rectangle((0,0,60*scale,60*scale),fill=255)
            d.rectangle(((0 if right else 38)*scale,26*scale,(22 if right else 60)*scale,46*scale),fill=0)

        else:
            d.rectangle((0,7*scale,60*scale,60*scale),fill=255)
        from PIL import ImageChops
        texture.putalpha(ImageChops.multiply(texture.getchannel('A'),gate))
        body.alpha_composite(texture,pos)
    return body,(left*scale,top*scale),(cx,cy)
