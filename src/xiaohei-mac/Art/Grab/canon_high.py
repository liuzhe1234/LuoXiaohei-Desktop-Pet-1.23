"""High release production cels. The two bookends belong to the 09 painter.

Frames 5 and 9 preserve the upshot in TV episode 4 (01:51.92, 01:52.17).
Frames 17, 20, 23 and 29 preserve the pillar catch in episode 3, 03:52.96
through 03:53.21. The two shots are joined by newly drawn in-betweens; the
cropped tips on the first and third source keys are completed in the sprite.
high-key-inks.png holds the six camera keys, ordered across the first row
then the second. high-fall-ink.png holds their prepared in-betweens. Both
masters contain unoutlined ink at the original 240 px drawing size.
"""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFilter

import bake


@lru_cache(maxsize=2)
def _ink(name):
    path = Path(__file__).with_name(name)
    with Image.open(path) as image:
        return image.convert('RGBA')


def render_frame(index):
    if not 0 <= index < 39:
        raise IndexError(index)
    if index in (0, 38):
        return bake.render(bake.HELD if index == 0 else bake.SIT)
    camera_keys = (5, 9, 17, 20, 23, 29)
    if index in camera_keys:
        slot, columns = camera_keys.index(index), 3
        sheet = _ink('high-key-inks.png')
    else:
        slot, columns = index, 6
        sheet = _ink('high-fall-ink.png')
    x, y = slot % columns * 240, slot // columns * 240
    tile = sheet.crop((x, y, x + 240, y + 240))
    # Round off the single-pixel stair steps of the film source before
    # outlining the whole silhouette as one 09-style white sticker.
    tile.putalpha(tile.getchannel('A').filter(ImageFilter.GaussianBlur(.40)))
    matte = tile.getchannel('A').point(lambda a: 255 if a >= 112 else 0)
    rim = Image.new('RGBA', tile.size, 'white')
    rim.putalpha(matte.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.4)))
    rim.alpha_composite(tile)
    baseline = rim.getchannel('A').point(lambda a: 255 if a >= 128 else 0).getbbox()[3]
    cel = Image.new('RGBA', rim.size)
    cel.alpha_composite(rim, (0, 224 - baseline))
    return cel
