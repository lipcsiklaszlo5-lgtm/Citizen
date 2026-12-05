"""Synthetic OCR comparison. No real municipal or user images."""
import io,json,time,random
from PIL import Image,ImageFilter
from test_ocr_input import image_bytes
from ocr_input import extract_preview
from test_analyst import O,P

def run(seed=28127):
 rng=random.Random(seed);out=[];t=time.perf_counter()
 for typ in ('clean_png','jpeg','rotated','small_blurred','scan_pdf'):
  for i in range(3):
   value=rng.randrange(10000,999999);suffix='.png';raw=image_bytes(value)
   if typ=='jpeg':suffix='.jpg';raw=image_bytes(value,'JPEG')
   elif typ=='rotated':raw=image_bytes(value,angle=6)
   elif typ=='small_blurred':
    im=Image.open(io.BytesIO(raw)).resize((375,180)).filter(ImageFilter.GaussianBlur(1));b=io.BytesIO();im.save(b,format='PNG');raw=b.getvalue()
   elif typ=='scan_pdf':suffix='.pdf';raw=image_bytes(value,'PDF')
   p=extract_preview(raw,suffix,O,P);c=[r['value'] for page in p['pages'] for r in page['candidates']];out.append({'kind':typ,'expected':value,'candidates':c,'exact':c==[value],'review_required':p['status']=='review_required'})
 return {'seed':seed,'cases':out,'exact':sum(x['exact'] for x in out),'review_required':sum(x['review_required'] for x in out),'seconds':round(time.perf_counter()-t,3)}
if __name__=='__main__':print(json.dumps(run(),indent=2))
