"""Read the exposed dark-side eye rims on finished 240 px and 140 px cels."""
from itertools import groupby
from statistics import median

from PIL import Image

# Vertical sections through the dark pupil-to-fur boundary, in the film crop
# (x, first y, last y). The anchor is the position of film pixel (73, 90) in
# the delivered 240 px cel. This registration is independent of the renderer.
# At 3×, the original film's median ridge widths on these probes are 7, 5,
# and 4.5 px. Compression spreads them. In the original 09 idle cel, y=110,
# the pupil contours near x=82 and x=155 are 3 px, the outer rims near x=96
# and x=173 are 4 px. A 3 px line projects to 1.75 px at desktop width.
PROBES = (
    (854, 864, (110, 140), ((73, 78, 87), (76, 78, 87)),
     ((93, 71, 82), (95, 71, 82), (98, 71, 82))),
    (867, 869, (110, 145), ((58, 70, 80), (60, 68, 78)),
     ((79, 63, 71), (82, 62, 71))),
    (870, 872, (110, 152), ((58, 69, 79), (60, 68, 78)),
     ((79, 62, 71), (82, 61, 70))),
)


def rim_width(image, anchor, probe):
    x, top, bottom = probe
    scale = image.width / 240
    col = round((anchor[0] + 3 * (x - 73) + .5) * scale - .5)
    start, end = (round((anchor[1] + 3 * (y - 90) + .5) * scale - .5)
                  for y in (top, bottom))
    strip = [image.getpixel((col, row)) for row in range(start, end + 1)]
    gray = [.299*r + .587*g + .114*b for r, g, b in strip]
    fur = min(gray)
    # A contiguous run of warm 09 ink. White sclera, separate antialias specks
    # and teeth in a nearby row cannot add their widths to a weak eye contour.
    hits = (luma - fur > 29 and r > g + 10 and g > b + 5
            for luma, (r, g, b) in zip(gray, strip))
    return max((sum(1 for _ in run) for on, run in groupby(hits) if on),
               default=0)


def check_ink(fetch):
    differences = []
    measurements = {}
    for first, last, anchor, left, right in PROBES:
        samples = {}
        for frame in range(first, last + 1):
            native = fetch(frame).convert('RGB')
            if native.width != 240:
                raise ValueError(f'Expected a 240 px review cel, got {native.size}')
            desktop = native.resize((140, round(native.height * 140 / 240)),
                                    Image.Resampling.LANCZOS)
            for image in (native, desktop):
                for side, lines in (('left', left), ('right', right)):
                    widths = [rim_width(image, anchor, probe) for probe in lines]
                    samples.setdefault((side, image.width), []).append(widths)
        for (side, width), rows in samples.items():
            key = f'f{first}–{last} {side} at {width}px'
            narrowest = min(min(row) for row in rows)
            typical = min(median(row) for row in rows)
            measurements[key] = {'minimum': narrowest, 'lowest_median': typical}
            # Permit one pixel of taper at an individual crossing.
            # Both eyes still need a readable 09 line on every filmed exposure.
            required = 3 if width == 240 else 2
            if typical < required or narrowest < required - 1:
                differences.append(f'{key}: dark-side eye ink median {typical:g}px, '
                                   f'minimum {narrowest}px; expected ≥{required}px '
                                   f'and ≥{required-1}px')
    return measurements, differences
