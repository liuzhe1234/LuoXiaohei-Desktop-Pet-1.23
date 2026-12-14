"""Compare shipped pixels to measured animation cels. No rig or drawing imports."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median
from PIL import Image, ImageChops, ImageFilter, ImageStat

from check_face_ink import check_ink

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / 'film_eye_reference.json'
# Inspection windows on the 240 px pet. The connected pupil and white are
# located in the actual image; these points only select which eye to measure.
PET_EYES = {
    854: (((50,30,133,137),(103,82),(76,82)),((125,30,188,123),(157,80),(139,79))),
    867: (((37,49,99,112),(72,87),(54,84)),((94,34,169,95),(133,69),(107,75))),
    870: (((37,49,99,112),(72,87),(54,84)),((94,32,169,94),(133,68),(110,75))),
}
FILM_EYES = {
    854: (((57,55,82,85),(74,72),(63,70)),((82,52,102,80),(96,68),(85,68))),
    867: (((49,62,65,78),(59,69),(52,69)),((65,52,92,70),(83,61),(71,62))),
    870: (((49,61,65,78),(59,69),(52,69)),((65,51,91,69),(83,61),(71,62))),
}


def component(im, window, seed, test, max_span=None):
    px=im.load()
    x0,y0,x1,y1=window
    pts={(x,y) for y in range(y0,y1) for x in range(x0,x1)
         if test(px[x,y]) and px[x,y][3]>220}
    result=[]
    while pts:
        a=pts.pop()
        queue=[a]
        for x,y in queue:
            for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if p in pts:
                    pts.remove(p)
                    queue.append(p)
        if len(queue) < 4:
            continue
        # The pupil must form a discrete region. Outside fur can surround
        # an eye, but it intersects the inspection-window boundary.
        if min(px[q][0] for q in queue)<50 and any(
            x in (x0,x1-1) or y in (y0,y1-1) for x,y in queue): continue
        if max_span is not None:
            left, top, right, bottom = bbox(queue)
            if max(right-left, bottom-top) > max_span:
                continue
        distance=min((x-seed[0])**2+(y-seed[1])**2 for x,y in queue)
        result.append((distance,-len(queue),queue))
    if not result:
        raise ValueError(f'missing feature at {seed}')
    return min(result,key=lambda r:r[:2])[2]


def bbox(pts):
    xs, ys = zip(*pts)
    return min(xs), min(ys), max(xs), max(ys)


def eye(im, args):
    window, dark_seed, white_seed=args
    max_span = None
    if im.width == 240:
        # Follow translated features on the larger 09 face. Reject the outer
        # white contour and black fur by spatial extent, not artist coordinates.
        window = (8, 1, im.width-8, 151)
        max_span = 90
    if max_span is None:
        pupil = component(im, window, dark_seed, lambda c: max(c[:3]) < 33)
    else:
        # The narrow antialiased outline can connect a dark pupil to the
        # black coat at 33/255. Isolate its black core, then recover its
        # one-pixel fringe at the original threshold without flooding the coat.
        core = component(im,window,dark_seed,lambda c:max(c[:3])<10,max_span)
        pix = im.load()
        pupil = set(core)
        for x,y in core:
            for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if pix[q][3]>220 and max(pix[q][:3])<33:
                    pupil.add(q)
        pupil = list(pupil)
        im = im.copy()
        im.putalpha(im.getchannel('A').filter(ImageFilter.MinFilter(11)))
    if max_span is not None:
        left,top,right,bottom = bbox(pupil)
        white_seed = (left-.14*(right-left),(top+bottom)/2)
    # The visible arc above a pupil may be attached through one compressed
    # grey edge pixel (notably f867). Grow a connected support first, then
    # measure only its bright, neutral core for both film and desktop art.
    support=component(im,window,white_seed,
                      lambda c:min(c[:3])>120 and max(c[:3])-min(c[:3])<55,max_span)
    pixels=im.load()
    white=[p for p in support if min(pixels[p][:3])>151
           and max(pixels[p][:3])-min(pixels[p][:3])<50]
    aperture=white+pupil
    x0,y0,x1,y1=bbox(aperture)
    px0,py0,px1,py1=bbox(pupil)
    width = x1 - x0 + 1
    height = y1 - y0 + 1
    envelope = {}
    for x,y in aperture:
        envelope[x] = min(envelope.get(x,y),y)
    def lid(u):
        x=round(x0+u*(width-1))
        top=envelope[x]
        # 09 has a darker, wider outline around its pupil. That interior ink
        # interrupts the threshold mask where pupil meets upper lid. Bridge
        # local notches only, interpolating the two neighbouring rim columns.
        if max_span is not None:
            radius=max(1,round(width*.075))
            l,r=max(x0,x-radius),min(x1,x+radius)
            if l in envelope and r in envelope:
                top=min(top,(envelope[l]+envelope[r])/2)
        return top
    yl,yc,yr=map(lid,(.18,.5,.82))
    return {
        'white_fraction':len(white)/len(aperture),
        'pupil_y':((py0+py1)/2-y0+.5)/height,
        'pupil_x':((px0+px1)/2-x0+.5)/width,
        'lower_white':(y1-py1)/height,
        'lid_rise':(yl-yr)/height, # positive when the screen-right side is higher
        'lid_arch':((yl+yr)/2-yc)/height,
        'width_height':width/height,
    }


def crown_above_chest(image, film):
    pixels = image.convert('RGBA').load()
    x0, y0, x1, y1 = (40, 35, 118, 109) if film else (14, 1, 219, 148)

    def fur(color):
        return max(color[:3]) < 72 and color[0] >= color[1] - 2 and color[3] > 222

    shape = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if fur(pixels[x, y])]
    # A lower percentile suppresses isolated compression noise above the crown.
    crown = sorted(y for _, y in shape)[int(len(shape) * .012)]
    width = 48 if film else 145  # observed median head width at each scale
    rows = {}
    for x, y in shape:
        if crown + width * .20 < y < crown + width * .60:
            rows.setdefault(y, []).append(x)
    center = median((min(xs) + max(xs)) / 2 for xs in rows.values())

    if film:
        def band(x, y):
            r, g, b, _ = pixels[x, y]
            return 80 < g < 192 and g - r > 22 and abs(b - g) < 13

        body = [(x, y) for x in range(43, 90) for y in range(80, 120) if band(x, y)]
    else:
        # The trunk can move inside this window; its swinging tail is outside.
        body = [(x, y) for x in range(72, 163) for y in range(152, 186) if fur(pixels[x, y])]
    return (center - mean(x for x, _ in body)) / width, (crown - mean(y for _, y in body)) / width


def decode(n, meta, atlas):
    cell = meta['frames'][meta['loopStart'] + n - 828]['i']
    size, height = meta['size'], meta['cellHeight']
    x = cell % meta['columns'] * size
    y = cell // meta['columns'] * height
    return atlas.crop((x, y, x + size, y + height)).convert('RGBA')


def collect_eyes(fetch, specs):
    return {str(n):[eye(fetch(n),args) for args in both] for n,both in specs.items()}


# Sample the central part of each line. Trimming its ends avoids the cheek
# contour and the mouth. Coordinates select scan columns, not line heights.
CLOSED_SCANS = {
    851: (((61,64,67,70,73),56,77),((82,85,88,91,93),55,76),
          ((70,78,86,94,102),42,140),((143,148,153,158,163),40,103)),
    865: (((58,62,66,70,72),69,87),((81,84,87,90,93),67,88),
          ((70,78,86,94,102),55,143),((136,142,148,154,160),49,137)),
    873: (((51,54,57,60,62),64,74),((69,73,77,81,85),48,72),
          ((49,56,63,70,77),63,111),((121,130,139,148,157),45,99)),
}


def closed_slope(im, spec, gap):
    xs,y0,y1=spec
    pix=im.convert('RGBA').load()
    points=[]
    for x in xs:
        candidates=[]
        for y in range(y0,y1):
            r,g,_,a=pix[x,y]; above=pix[x,y-gap]; below=pix[x,y+gap]
            if min(a,above[3],below[3])<210 or max(above[1],below[1])>75 or g>140: continue
            contrast=r-(above[0]+below[0])/2
            if contrast>6: candidates.append((contrast,y))
        if candidates: points.append((x,max(candidates)[1]))
    slopes=[(b[1]-a[1])/(b[0]-a[0]) for a in points for b in points
            if b[0]-a[0]>=max(1,(xs[-1]-xs[0])*.35)]
    if len(points)<3 or not slopes: raise ValueError('closed eyelid stroke is missing')
    return math.degrees(math.atan(median(slopes)))


def landmarks(fetch, source):
    eyes=collect_eyes(fetch,FILM_EYES if source else PET_EYES)
    lids={}
    for n,windows in CLOSED_SCANS.items():
        draw=fetch(n); specs=windows[:2] if source else windows[2:]
        lids[str(n)]=[closed_slope(draw,win,2 if source else 6) for win in specs]
    start=crown_above_chest(fetch(830),source);end=crown_above_chest(fetch(840),source)
    return {'eyes':eyes,'closed_lid_degrees':lids,
            'crown_shift_in_head_widths':[b-a for a,b in zip(start,end)]}


def compare(observed, reference):
    differences=[]
    def match(label, current, target, threshold):
        if abs(current-target)>threshold:
            differences.append(f'{label}: {current:.3f}, film {target:.3f} ± {threshold:.3f}')
    for n,eyes in observed['eyes'].items():
        for i,metrics in enumerate(eyes):
            for name,value in metrics.items():
                match(f'f{n} eye {i+1} {name}', value, reference['eyes'][n][i][name],
                      reference['tolerances'][name])
    for n,angles in observed['closed_lid_degrees'].items():
        for i,angle in enumerate(angles):
            match(f'f{n} closed eyelid {i+1} angle',angle,reference['closed_lid_degrees'][n][i],
                  reference['tolerances']['closed_lid_degrees'])
    for i,(observed_axis,source_axis) in enumerate(zip(observed['crown_shift_in_head_widths'],
                                               reference['crown_shift_in_head_widths'])):
        match(f'f830→840 crown/chest {"xy"[i]} shift',observed_axis,source_axis,
              reference['tolerances']['crown_shift_in_head_widths'])
    return differences


def check_turned_chin(fetch):
    # Lower-cheek probes are registered to the same fixed film camera. Seek the
    # warm lower ink, not the body alpha: the desktop pet has no metal collar.
    errors=[]
    levels={}
    for frame,film_y in ((875,(93.7,93.8,93.8)),(879,(93.5,93.6,93.6))):
        im=fetch(frame)
        measured=[]
        for film_x,target in zip((74,75,76),film_y):
            x=110+3*(film_x-73)
            y0=148+3*(86-90)
            values=[]
            for y in range(y0,148+3*(97-90)+1):
                r,g,b,a=im.getpixel((x,y))
                values.append(r if a>210 and r>g+9 and g>b+4 else 0)
            ridges=[i for i in range(1,len(values)-1) if values[i]>=40 and
                    values[i-1]<=values[i] and values[i+1]<values[i]]
            lower=90+(y0+ridges[-1]-148)/3 if ridges else None
            measured.append(lower)
            if lower is None or abs(lower-target)>1.1:
                errors.append(f'f{frame} chin at x={film_x}: {lower}, expected {target} ± 1.1 film px')
        levels[str(frame)]=measured
    return levels, errors


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--assets',type=Path,default=HERE.parents[1]/'Sprites'/'Grab')
    ap.add_argument('--reference-crops',type=Path,
                    help='Measure film PNGs instead of running acceptance. Crop (0,222,184,400) in the 360×640 source video; filenames denote zero-based decoded frame.')
    ap.add_argument('--report',action='store_true')
    args=ap.parse_args()
    if args.reference_crops:
        def source(n):
            with Image.open(args.reference_crops/f'{n}.png') as im: return im.convert('RGBA')
        print(json.dumps(landmarks(source,True),indent=2))
        return
    reference=json.loads(REFERENCE.read_text())
    meta=json.loads((args.assets/'hold.json').read_text())
    differences=[]
    if meta['fps']!=reference['film']['fps']: differences.append('film exposure rate changed')
    with Image.open(args.assets/'hold.png') as atlas:
        def fetch(n): return decode(n,meta,atlas)
        observed=landmarks(fetch,False)
        differences.extend(compare(observed,reference))
        observed['dark_side_eye_ink'], ink_failures = check_ink(fetch)
        differences.extend(ink_failures)
        observed['turned_chin'], chin_failures = check_turned_chin(fetch)
        differences.extend(chin_failures)
        if args.report: print(json.dumps(observed,indent=2))
        # The consecutive film cels include mild H.264 noise and a small
        # contour adjustment at f871. Compare mean pixel change instead of
        # requiring byte-identical faces. The ROI excludes moving paws/tail.
        def probe(n):
            return fetch(n).crop((52, 40, 160, 103)).convert('RGB')

        def change(a, b):
            return mean(ImageStat.Stat(ImageChops.difference(a, b)).mean)

        for first, last in reference['eye_exposures']:
            key = probe(first)
            for n in range(first + 1, last + 1):
                if change(probe(n), key) > reference['tolerances']['exposure_pixel_change']:
                    differences.append(f'f{n}: eye drawing changes during {first}..{last} exposure')
                    break
            if min(change(probe(first-1), key), change(probe(last+1), key)) < 3.0:
                differences.append(f'{first}..{last}: eye exposure starts or ends on wrong frame')
    if differences:
        raise SystemExit('\n'.join(differences))
    print('Film eye geometry, 09 eye ink at 240/140 px, eyelid strokes, turned chin, relative head motion and exposures passed.')


if __name__=='__main__':
    main()
