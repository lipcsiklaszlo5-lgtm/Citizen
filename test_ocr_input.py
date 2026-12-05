import io, shutil, pytest
from PIL import Image,ImageDraw,ImageFont
from citizen import Rejected
from corrections import CorrectionOps,source
from test_work import make,EXAMPLES
from test_analyst import O,P,raw
from ocr_input import extract_preview


def image_bytes(value=12345,fmt='PNG',org=O,angle=0):
    im=Image.new('RGB',(1250,600),'white');d=ImageDraw.Draw(im)
    font=ImageFont.truetype('DejaVuSans.ttf',40)
    d.multiline_text((70,65),f'Intézményazonosító: {org}\nHónap: {P}\nMutató: Energiaköltség\nMértékegység: Ft\nÉrték: {value}',font=font,fill='black',spacing=14)
    if angle:im=im.rotate(angle,fillcolor='white')
    b=io.BytesIO();im.save(b,format=fmt);return b.getvalue()

@pytest.mark.parametrize('fmt,suffix',[('PNG','.png'),('JPEG','.jpg'),('PDF','.pdf')])
def test_actual_ocr(fmt,suffix):
    k,w,a=make();d=w.s.a.data;original=image_bytes(fmt=fmt);bid=d.ingest_document(O,'c',P,original,suffix,2);b=source(d,O,'c',bid)
    assert b['raw']==original and b['body']['rows']==[] and b['body']['issues']
    assert b['body']['ocr']['pages'][0]['candidates'][0]['value']==12345
    assert d.snapshot(O,'c',P,2)['facts']['energy_cost']['value']==2500
    assert d.snapshot(O,'c',P,2)['issues'] and k.verify()

def test_work_and_correction():
    k,w,a=make();d=w.s.a.data;t=w.submit(O,'c',EXAMPLES[0],2,files=[{'name':'scan.png','period':P,'raw':image_bytes(value=2500)}]);r=w.run(O,'c',t,2)
    assert r['status']=='needs_input' and r['steps'][0]['sources'][0]['ocr']['pages'];bid=r['steps'][0]['sources'][0]['batch'];c=CorrectionOps(d)
    p=c.propose(O,'c',P,bid,raw([('energy_cost','HUF',2500)]),'.csv','Checked against original scan',3)
    with pytest.raises(Rejected):c.approve(O,'c',p,4)
    assert d.snapshot(O,'c',P,3)['issues'];c.approve(O,'r',p,4);assert not d.snapshot(O,'c',P,4)['issues'] and k.verify()
    t2=w.submit(O,'c',EXAMPLES[0],5,parent=t);assert w.run(O,'c',t2,5)['status']=='complete'

def test_wrong_scope():
    p=extract_preview(image_bytes(org='maintenance'),'.png',O,P);assert not p['pages'][0]['candidates'] and p['pages'][0]['parse_error']

def test_broken_and_unavailable(monkeypatch):
    k,w,a=make();d=w.s.a.data;bid=d.ingest_document(O,'c',P,b'not image','.png',2);assert source(d,O,'c',bid)['body']['ocr']['errors']
    monkeypatch.setattr(shutil,'which',lambda _:None);p=extract_preview(image_bytes(),'.png',O,P);assert p['errors'] and not p['pages']

def test_idempotent(monkeypatch):
    k,w,a=make();d=w.s.a.data;r=image_bytes();bid=d.ingest_document(O,'c',P,r,'.png',2);anchor=k.anchor();monkeypatch.setattr('ocr_input.recognize',lambda _:pytest.fail('OCR repeated'));assert d.ingest_document(O,'c',P,r,'.png',3)==bid and k.anchor()==anchor

def test_role():
    k,w,a=make();d=w.s.a.data
    with pytest.raises(Rejected):d.ingest_document(O,'r',P,image_bytes(),'.png',2)

def test_pixel_limit():
    b=io.BytesIO();Image.new('RGB',(2100,2100),'white').save(b,format='PNG');p=extract_preview(b.getvalue(),'.png',O,P);assert p['errors'] and not p['pages']

def test_strategy_blocked():
    k,w,a=make();t=w.submit(O,'c',EXAMPLES[1],2,files=[{'name':'scan.jpg','period':P,'raw':image_bytes(fmt='JPEG')}],assumptions=a);r=w.run(O,'c',t,2);assert r['status']=='needs_input' and 'proposal' not in r['data'] and not w.u.inbox(O,'c')
