"""Segment a single line of separated handwritten digits, without model guesses."""
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat
from image_input import load_photo, prepare_image, _percentile


def prepare_number(path, polarity='auto', cleanup=18):
    """Return source preview, left-to-right boxes and normalized FPGA inputs.

    Boxes use coordinates in the returned preview. Blank columns separate digits;
    touching digits cannot be reliably split by this method.
    """
    photo = load_photo(path)
    photo.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    gray = photo.convert('L')
    w, h = gray.size
    if polarity == 'auto':
        edges = [gray.crop(b) for b in ((0, 0, w, 1), (0, h-1, w, h),
                                       (0, 0, 1, h), (w-1, 0, w, h))]
        dark = sum(ImageStat.Stat(e).mean[0] for e in edges)/4 > 127
    elif polarity in ('dark', 'light'):
        dark = polarity == 'dark'
    else:
        raise ValueError('Polarity must be auto, dark or light')
    if dark:
        r, g, b = photo.split()
        gray = ImageChops.lighter(ImageChops.lighter(r, g), b)
    ink = ImageOps.invert(gray) if dark else gray
    background = ink.filter(ImageFilter.GaussianBlur(max(8, max(ink.size)/22)))
    ink = ImageChops.subtract(ink, background)
    white = max(50, _percentile(ink.histogram(), .996))
    ink = ink.point(lambda p: max(0, min(255, (p-cleanup)*255//max(1, white-cleanup))))
    mask = ink.point(lambda p: 255 if p > 60 else 0)
    bounds = mask.getbbox()
    if bounds is None:
        raise ValueError('No ink found. Choose a clear, tightly cropped number.')
    # Require an empty vertical gap. Do not invent splits inside touching glyphs.
    columns = [mask.crop((x, 0, x+1, h)).getbbox() is not None for x in range(w)]
    spans = []
    start = None
    for x, occupied in enumerate(columns + [False]):
        if occupied and start is None:
            start = x
        elif not occupied and start is not None:
            spans.append((start, x))
            start = None
    boxes, digits = [], []
    for x0, x1 in spans:
        local = mask.crop((x0, 0, x1, h)).getbbox()
        if local is None:
            continue
        y0, y1 = local[1], local[3]
        if y1-y0 < max(4, (bounds[3]-bounds[1])*.25):
            continue
        box = (x0, y0, x1, y1)
        glyph = ink.crop(box)
        pad = max(4, round(max(glyph.size)*.2))
        padded = ImageOps.expand(glyph, border=pad, fill=0)
        digit = prepare_image(padded, polarity='light', center=True, enhance=False,
                              deskew=True, cleanup=0)
        boxes.append(box)
        digits.append(digit)
    if not digits:
        raise ValueError('No clear digits found.')
    if len(digits) > 20:
        raise ValueError('More than 20 regions found. Crop to one number on plain paper.')
    return photo, boxes, digits
