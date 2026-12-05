import hashlib,json,pytest
from pathlib import Path
from citizen import Rejected,digest
from strategic import StrategicOps
from nyirbator_security import demo
from mixed_metrics import extract
from benchmark_mixed_city import O,P,PRE

ROOT=Path(__file__).parent/'fixtures_mixed'/'23119'
def setup():
 k,u,*_=demo(contract_review=True);return k,u,StrategicOps(u)
def load(s,kind='clean'):
 for f in sorted((ROOT/kind).iterdir()):s.a.data.ingest_document(O,'c',PRE if f.suffix=='.csv' else P,f.read_bytes(),f.suffix,1)
 return s.a.report(O,'c',P,2)
@pytest.mark.parametrize('name,period,metric',[('prior.csv',PRE,'energy_cost'),('current.xlsx',P,'operating_cost'),('budget.docx',P,'maintenance_cost'),('security.pdf',P,'receivables')])
def test_original_hash_and_locator(name,period,metric):
 k,u,s=setup();p=ROOT/'clean'/name;raw=p.read_bytes();s.a.data.ingest_document(O,'c',period,raw,p.suffix,1);a=s.a.data.snapshot(O,'c',period,2);f=a['facts'][metric]['sources'][0];assert f['sha256']==hashlib.sha256(raw).hexdigest() and f['locator'].startswith(p.suffix[1:]);assert k.verify()
def test_retry():
 k,u,s=setup();p=ROOT/'clean'/'current.xlsx';a=s.a.data.ingest_document(O,'c',P,p.read_bytes(),p.suffix,1);b=s.a.data.ingest_document(O,'c',P,p.read_bytes(),p.suffix,2);assert a==b and len(s.a.data.snapshot(O,'c',P,2)['batches'])==1 and k.verify()
def test_duplicates():
 k,u,s=setup();a=load(s,'duplicate');assert a['current']['duplicates']==1 and not a['current']['conflicts'] and len(a['current']['facts']['energy_cost']['sources'])==2
@pytest.mark.parametrize('kind,name',['wrong_unit,budget.docx'.split(','),['foreign_scope','budget.docx'],['broken_pdf','security.pdf'],['formula','current.xlsx'],['wrong_period','budget.docx'],['bad_value','security.pdf']])
def test_atomic_quarantine(kind,name):
 p=ROOT/kind/name;rows,issues=extract(p.read_bytes(),p.suffix,O,P);assert not rows and issues
@pytest.mark.parametrize('actor',['g1','r','d'])
def test_role(actor):
 k,u,s=setup();pytest.raises(Rejected,s.a.data.ingest_document,O,actor,P,b'', '.pdf',1);assert not s.a.data.snapshot(O,'c',P,2)['batches']
def test_scope():
 k,u,s=setup();load(s);assert not s.a.data.snapshot('maintenance','c',P,2)['facts']
def test_unknown_type():
 k,u,s=setup();pytest.raises(Rejected,s.a.data.ingest_document,O,'c',P,b'', '.png',1)
def test_size():
 k,u,s=setup();pytest.raises(Rejected,s.a.data.ingest_document,O,'c',P,b'x'*2000001,'.csv',1)
def test_malformed_header():
 rows,issues=extract(b'org;period;metric;unit;value;extra\ntourism;2026-11;energy_cost;HUF;10;0','.csv',O,P);assert not rows and issues
def test_no_partial_data():
 rows,issues=extract(b'org;period;metric;unit;value\ntourism;2026-11;energy_cost;HUF;10\ntourism;2026-11;maintenance_cost;EUR;10','.csv',O,P);assert not rows and issues
def test_locale_integer():
 rows,issues=extract('org;period;metric;unit;value\ntourism;2026-11;Energiaköltség;Ft;1 234 567'.encode(),'.csv',O,P);assert not issues and rows[0]['value']==1234567
def test_conflict():
 k,u,s=setup();a=load(s,'conflict');assert 'energy_cost' in a['current']['conflicts'] and 'energy_cost' not in a['current']['facts']
def test_tamper():
 k,u,s=setup();load(s);u.db.execute("UPDATE analyst_batches SET body='{}'");pytest.raises(Rejected,s.a.report,O,'c',P,2)
def test_scanned_page_no_ocr():
 import fitz
 with fitz.open() as d:
  d.new_page();raw=d.tobytes()
 rows,issues=extract(raw,'.pdf',O,P);assert not rows and issues
@pytest.mark.parametrize('seed',[23119,52913])
def test_benchmark_oracle(seed):
 # Replay committed fixture documents rather than trusting saved metrics.
 for kind in ['clean','duplicate','conflict','missing','wrong_unit','foreign_scope','broken_pdf','formula','wrong_period','bad_value']:
  k,u,s=setup();folder=ROOT.parent/str(seed)/kind
  for p in sorted(folder.iterdir()):s.a.data.ingest_document(O,'c',PRE if p.suffix=='.csv' else P,p.read_bytes(),p.suffix,1)
  r=s.a.report(O,'c',P,2);a=r['current']; assert k.verify()
  if kind in {'clean','duplicate'}:assert len(a['facts'])==7 and not a['issues'] and not a['conflicts']
  elif kind=='missing':assert 'receivables' in a['missing']
  elif kind=='conflict':assert 'energy_cost' in a['conflicts']
  else:assert a['issues']
  k.db.close()

def test_multiple_institutions_same_database():
 k,u,s=setup();load(s)
 for org,metric,unit,value in [('maintenance','maintenance_cost','HUF',1200),('public_safety','waste_cases','count',29)]:
  raw=f'org;period;metric;unit;value\n{org};{P};{metric};{unit};{value}\n'.encode();s.a.data.ingest_document(org,'c',P,raw,'.csv',1)
  r=s.a.report(org,'c',P,2);assert set(r['current']['facts'])=={metric} and r['current']['facts'][metric]['value']==value
 assert len(s.a.report(O,'c',P,2)['current']['facts'])==7 and k.verify()
def test_mixed_image_pdf_rejected():
 import fitz
 with fitz.open() as d:
  p=d.new_page();p.insert_text((40,40),'org: tourism\nperiod: 2026-11\nmetric: energy_cost\nunit: HUF\nvalue: 20');pix=fitz.Pixmap(fitz.csRGB,fitz.IRect(0,0,2,2),False);pix.clear_with(255);p.insert_image(fitz.Rect(20,200,40,220),pixmap=pix);raw=d.tobytes()
 rows,issues=extract(raw,'.pdf',O,P);assert not rows and any('OCR' in i['reason'] for i in issues)
