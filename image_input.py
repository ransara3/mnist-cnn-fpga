"""Photo-to-MNIST preprocessing. No model predictions are used to choose a crop."""
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat


def load_photo(path):
    if isinstance(path, Image.Image):
        source = ImageOps.exif_transpose(path).convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA', source.size, 'white'), source).convert('RGB')
    with Image.open(path) as source:
        source = ImageOps.exif_transpose(source).convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA', source.size, 'white'), source).convert('RGB')


def _percentile(histogram, fraction):
    target = sum(histogram)*fraction
    count = 0
    for value, n in enumerate(histogram):
        count += n
        if count >= target:
            return value
    return 255


def _ink_component(image):
    """Find a central connected ink region, rejecting page-sized lines/borders."""
    small = image.copy()
    small.thumbnail((320, 320), Image.Resampling.LANCZOS)
    mask = small.point(lambda p: 255 if p > 80 else 0).filter(ImageFilter.MaxFilter(3))
    w, h = mask.size
    pixels = bytearray(mask.tobytes())
    candidates = []
    for start in range(w*h):
        if not pixels[start]:
            continue
        pixels[start] = 0
        pending = [start]
        area = sx = sy = 0
        x0, y0, x1, y1 = w, h, 0, 0
        while pending:
            n = pending.pop(); y, x = divmod(n, w)
            area += 1; sx += x; sy += y
            x0=min(x0,x); y0=min(y0,y); x1=max(x1,x); y1=max(y1,y)
            for nx, ny in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if 0 <= nx < w and 0 <= ny < h:
                    neighbor=ny*w+nx
                    if pixels[neighbor]:
                        pixels[neighbor]=0; pending.append(neighbor)
        if area < max(4, w*h//12000):
            continue
        cx,cy=sx/area/w,sy/area/h
        if x1-x0 > .75*w or y1-y0 > .85*h:
            continue
        if not (.1 < cx < .9 and .1 < cy < .9):
            continue
        distance=(cx-.5)**2+(cy-.5)**2
        score=area/(1+24*distance)
        candidates.append((score,(x0,y0,x1+1,y1+1),area))
    if not candidates:
        return None, 0
    candidates.sort(reverse=True)
    box=candidates[0][1]
    scale_x,scale_y=image.width/w,image.height/h
    box=(max(0,int((box[0]-2)*scale_x)),max(0,int((box[1]-2)*scale_y)),
         min(image.width,int((box[2]+2)*scale_x)),min(image.height,int((box[3]+2)*scale_y)))
    substantial=sum(c[0] >= candidates[0][0]*.35 for c in candidates)
    return box,substantial


def prepare_image(path, polarity='auto', center=None, crop_box=None, enhance=None,
                  cleanup=18, stroke='normal', deskew=None, return_details=False):
    """Preserve 28x28 vectors; clean, crop and normalize larger photos by default."""
    photo=load_photo(path)
    native=photo.size==(28,28) and crop_box is None
    center=(not native) if center is None else center
    enhance=(not native) if enhance is None else enhance
    deskew=(not native and center) if deskew is None else deskew
    if crop_box is not None:
        x0,y0,x1,y1=map(int,crop_box)
        x0=max(0,x0);y0=max(0,y0);x1=min(photo.width,x1);y1=min(photo.height,y1)
        if x1-x0 < 4 or y1-y0 < 4:
            raise ValueError('Select a larger crop around one complete digit')
        photo=photo.crop((x0,y0,x1,y1))
    photo.thumbnail((960,960),Image.Resampling.LANCZOS)
    gray=photo.convert('L')
    if polarity=='auto':
        w,h=gray.size
        edges=[gray.crop((0,0,w,1)),gray.crop((0,h-1,w,h)),gray.crop((0,0,1,h)),gray.crop((w-1,0,w,h))]
        invert=sum(ImageStat.Stat(edge).mean[0] for edge in edges)/4 > 127
    elif polarity in ('dark','light'):
        invert=polarity=='dark'
    else:
        raise ValueError('Polarity must be auto, dark or light')
    if enhance and invert:
        # The brightest RGB channel fades pale colored ruling while retaining dark ink.
        r,g,b=photo.split();gray=ImageChops.lighter(ImageChops.lighter(r,g),b)
    ink=ImageOps.invert(gray) if invert else gray
    if enhance:
        background=ink.filter(ImageFilter.GaussianBlur(max(8,max(ink.size)/22)))
        ink=ImageChops.subtract(ink,background)
        white=max(50,_percentile(ink.histogram(),.996))
        threshold=int(cleanup)
        ink=ink.point(lambda p: max(0,min(255,(p-threshold)*255//max(1,white-threshold))))
    regions=0
    if center:
        box,regions=_ink_component(ink)
        if box is None:
            raise ValueError('No clear digit found. Crop tightly around the ink or reduce Ink cleanup.')
        ink=ink.crop(box)
        bounds=ink.point(lambda p: 255 if p>35 else 0).getbbox()
        if bounds:
            ink=ink.crop(bounds)
        scale=20/max(ink.size)
        ink=ink.resize((max(1,round(ink.width*scale)),max(1,round(ink.height*scale))),Image.Resampling.LANCZOS)
        output=Image.new('L',(28,28),0)
        output.paste(ink,((28-ink.width)//2,(28-ink.height)//2))
        # Centre by intensity mass, matching the position convention used by MNIST.
        data=output.tobytes();mass=sum(data)
        if mass:
            cx=sum((i%28)*p for i,p in enumerate(data))/mass
            cy=sum((i//28)*p for i,p in enumerate(data))/mass
            shifted=Image.new('L',(28,28),0)
            shifted.paste(output,(round(13.5-cx),round(13.5-cy)))
            output=shifted
    else:
        output=ink.resize((28,28),Image.Resampling.LANCZOS) if ink.size!=(28,28) else ink.copy()
    if deskew:
        data=output.tobytes();mass=sum(data)
        if mass:
            cx=sum((i%28)*p for i,p in enumerate(data))/mass
            cy=sum((i//28)*p for i,p in enumerate(data))/mass
            covariance=sum(((i%28)-cx)*((i//28)-cy)*p for i,p in enumerate(data))
            variance=sum(((i//28)-cy)**2*p for i,p in enumerate(data))
            shear=max(-.6,min(.6,covariance/max(1,variance)))
            output=output.transform((28,28),Image.Transform.AFFINE,
                                    (1,shear,-shear*cy,0,1,0),
                                    resample=Image.Resampling.BICUBIC,fillcolor=0)
            if enhance:
                output=ImageOps.autocontrast(output)
    if stroke=='thicker':
        output=Image.blend(output,output.filter(ImageFilter.MaxFilter(3)),.5)
    elif stroke=='thinner':
        output=Image.blend(output,output.filter(ImageFilter.MinFilter(3)),.5)
    elif stroke!='normal':
        raise ValueError('Stroke must be normal, thicker or thinner')
    warnings=[]
    if regions>1:
        warnings.append('Several ink regions found. Use Crop photo to isolate one digit.')
    if not center and not native:
        warnings.append('Whole photo is being resized. Enable Centre digit or select a crop.')
    if output.getextrema()[1]<60:
        warnings.append('The digit is faint. Reduce Ink cleanup or choose a tighter crop.')
    info=dict(polarity='dark' if invert else 'light',center=bool(center),enhance=bool(enhance),
              crop_box=list(crop_box) if crop_box else None,cleanup=int(cleanup),stroke=stroke,
              deskew=bool(deskew),
              candidate_regions=regions,warnings=warnings)
    return (output,info) if return_details else output
