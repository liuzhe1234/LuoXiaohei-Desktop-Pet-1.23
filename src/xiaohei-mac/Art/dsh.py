"""Place each complete upstream clip on a common cell without changing its timing."""
from PIL import Image
from outline import white_rim


def decode(source, sitting):
    with Image.open(source) as gif:
        frames, spans = [], []
        for i in range(gif.n_frames):
            gif.seek(i)
            frames.append(gif.convert('RGBA'))
            spans.append(gif.info.get('duration', 2000) / 1000)
    boxes = [f.getbbox() for f in frames]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
    friend = source.stem == 'heixiu'
    scale = min((56 if friend else 220)/(right-left), (60 if friend else 194)/(bottom-top))
    size = (round((right-left)*scale), round((bottom-top)*scale))
    x = 175 if friend else (240-size[0])//2
    result = []
    for f in frames:
        cell = sitting.copy() if friend else Image.new('RGBA', (240,240))
        crop = f.crop((left,top,right,bottom)).resize(size,Image.Resampling.LANCZOS)
        layer=Image.new('RGBA',(240,240))
        layer.alpha_composite(crop,(x,222-size[1]))
        cell.alpha_composite(white_rim(layer))
        result.append(cell)
    return result,spans
