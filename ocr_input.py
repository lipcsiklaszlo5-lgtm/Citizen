"""Bounded local OCR, proposal only. OCR is never an authoritative metric source."""
import csv, io, hashlib, json, os, shutil, subprocess, warnings
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageOps
from citizen import digest, canonical
from analyst import require, month

IMAGE_TYPES={'.png','.jpg','.jpeg'}
MAX_PIXELS=4_000_000
MAX_PAGES=4

def is_scan(raw):
    import fitz
    try:
        with fitz.open(stream=raw,filetype='pdf') as doc:
            return not doc.needs_pass and any(p.get_images(full=True) or not p.get_text().strip() for p in doc)
    except Exception:
        return False

def pages(raw,suffix):
    if suffix in IMAGE_TYPES:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as im:
                if im.format != ({'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG'}[suffix]) or im.width*im.height>MAX_PIXELS or getattr(im,'n_frames',1)!=1:
                    raise ValueError('image format, dimensions or frame limit')
                yield ImageOps.exif_transpose(im).convert('RGB')
    else:
        import fitz
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if doc.needs_pass or not 1<=len(doc)<=MAX_PAGES:raise ValueError('OCR PDF page limit or encryption')
            for p in doc:
                scale=min(200/72,(MAX_PIXELS/(p.rect.width*p.rect.height))**0.5*0.98)
                pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
                if pix.width*pix.height>MAX_PIXELS:raise ValueError('render pixel limit')
                yield Image.frombytes('RGB',(pix.width,pix.height),pix.samples)

def prepare(im):
    """One deterministic small-angle deskew; no repeated OCR calls."""
    import numpy as np
    gray=ImageOps.grayscale(im);sample=gray.copy();sample.thumbnail((700,700))
    def score(angle):
        x=sample.rotate(angle,resample=Image.Resampling.BILINEAR,fillcolor=255)
        ink=(np.asarray(x)<160).sum(axis=1).astype(float)
        return float(np.var(ink))
    base=score(0);best=max(range(-8,9),key=score)
    angle=best if base>0 and score(best)>base*1.25 else 0
    if angle:gray=gray.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=255)
    scale=min(3,max(1,1000/gray.width),(MAX_PIXELS/(gray.width*gray.height))**0.5)
    if scale>1.05:gray=gray.resize((int(gray.width*scale),int(gray.height*scale)),Image.Resampling.LANCZOS)
    return ImageOps.autocontrast(gray),{'rotation_degrees':angle,'scale':round(scale,4),'source_size':[im.width,im.height],'boxes_in':'processed_image'}

def recognize(im):
    exe=shutil.which('tesseract')
    if not exe:raise ValueError('local Tesseract unavailable')
    with TemporaryDirectory() as d:
        p=Path(d)/'input.png';im.save(p)
        env=dict(os.environ,OMP_THREAD_LIMIT='1')
        r=subprocess.run([exe,str(p),'stdout','-l','hun+eng','--psm','6','tsv'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12,env=env)
        if r.returncode or len(r.stdout)>500_000:raise ValueError('OCR engine failure or output limit')
    lines={};words=[]
    for row in csv.DictReader(io.StringIO(r.stdout.decode('utf-8')),delimiter='\t',quoting=csv.QUOTE_NONE):
        if row['level']!='5' or not row['text'].strip():continue
        key=tuple(row[k] for k in ('block_num','par_num','line_num'))
        lines.setdefault(key,[]).append(row['text'])
        words.append({'text':row['text'],'confidence':float(row['conf']),'box':[int(row[k]) for k in ('left','top','width','height')]})
    return {'text':'\n'.join(' '.join(s) for s in lines.values()),'words':words,'width':im.width,'height':im.height}

def extract_preview(raw,suffix,org,period):
    from mixed_metrics import labeled,extract
    out=[];errors=[]
    try:
        for n,im in enumerate(pages(raw,suffix),1):
            processed,transform=prepare(im);page=recognize(processed);page['transform']=transform;page['page']=n;page['candidates']=[];page['parse_error']=None
            try:
                for rec,i,loc in labeled(page['text'].splitlines(),f'ocr/page{n}'):
                    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=['org','period','metric','unit','value'],delimiter=';');w.writeheader();w.writerow(rec)
                    rows,issues=extract(buf.getvalue().encode(),'.csv',org,period)
                    if issues:raise ValueError('candidate schema/scope/value mismatch')
                    page['candidates'] += [{**x,'row':i,'locator':loc} for x in rows]
            except Exception as e:page['candidates']=[];page['parse_error']=str(e)[:160]
            out.append(page)
    except Exception as e:
        errors.append(type(e).__name__+': '+str(e)[:160])
    return {'engine':'tesseract-hun+eng','status':'review_required','pages':out,'errors':errors}

def ingest(data,org,actor,period,raw,suffix,now):
    from corrections import archive,reject_retired_source,source
    data.u._role(org,actor,{'coordinator'});data.u._time(now);month(period)
    require(isinstance(raw,bytes) and 0<len(raw)<=2_000_000,'file limit')
    require(suffix in IMAGE_TYPES|{'.pdf'},'OCR file type')
    sha=hashlib.sha256(raw).hexdigest();adapter='ocr-review-v1'+suffix;bid=digest([org,period,sha,adapter])
    old=data.db.execute('SELECT 1 FROM analyst_batches WHERE org=? AND id=?',(org,bid)).fetchone()
    if old:source(data,org,actor,bid);return bid
    preview=extract_preview(raw,suffix,org,period)
    body={'source_sha256':sha,'period':period,'rows':[],'issues':[{'row':0,'locator':'ocr','reason':'OCR requires independent review; submit verified structured replacement'}],'adapter':adapter,'assertion_status':'unverified_import','ocr':preview};h=digest(body)
    with data.db:
        data.db.execute('BEGIN IMMEDIATE');reject_retired_source(data,org,period,sha)
        require(not data.db.execute('SELECT 1 FROM analyst_batches WHERE org=? AND id=?',(org,bid)).fetchone(),'concurrent OCR import; retry')
        data.db.execute('INSERT INTO analyst_batches VALUES(?,?,?,?,?,?)',(org,bid,period,canonical(body),h,now));archive(data,org,bid,raw)
        data.k._append(org,'analyst:batch:'+bid,{'kind':'data_staging','hash':h,'actor':actor,'at':now})
    return bid
