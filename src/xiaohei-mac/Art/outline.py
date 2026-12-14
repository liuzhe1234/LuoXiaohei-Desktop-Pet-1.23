"""Preserve existing sticker ink; extend white only at exposed dark contours."""
from PIL import Image, ImageChops, ImageFilter

def white_rim(image):
    r,g,b,alpha=image.split()
    light=ImageChops.darker(ImageChops.darker(r,g),b)
    dark=light.point(lambda c:255 if c<185 else 0)
    ink=ImageChops.multiply(alpha,dark)
    white=Image.new('RGBA',image.size,'white')
    white.putalpha(ink.filter(ImageFilter.MaxFilter(5)))
    white.alpha_composite(image)
    return white
