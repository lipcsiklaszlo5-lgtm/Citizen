import pytest,json
from pathlib import Path
from discovery import narrative,table,reconcile,extract,run,amount
from benchmark_discovery import evaluate

def rec(role='request',source='a',org='varos',date='2026-01-01',amount=1000,**kw):
 return dict(role=role,source=source,org=org,date=date,amount=amount,site='piac',work='villany',vendor='a')|kw

def sample(money='257\n500 Ft'):
 return 'Városüzemeltetési iroda, Városi Piac, világítás javítása, Fiktív Alfa Kft. Megrendelés 2026.01.01. Nettó '+money

def test_wrapped_amount():
 r,e=narrative(sample(),'p'); assert not e and r['amount']==257500
@pytest.mark.parametrize('bad',['0 Ft','100 EUR','100 Ft és 200 Ft'])
def test_reject_amount(bad):
 r,e=narrative(sample(bad),'p');assert not r and e

def test_ambiguous_org():
 r,e=narrative(sample()+' Kulturális központ','p');assert not r and e

def test_unknown_org():
 r,e=narrative(sample().replace('Városüzemeltetési iroda','Másik iroda'),'p');assert not r and e

def test_unknown_columns():
 values=['Városüzemeltetési iroda','Városi Piac','világítás javítása','Fiktív Alfa Kft.','igénylés','2026.01.01','1000 Ft']
 r,e=table([list('abcdefg'),values,values],'s');assert not e and len(r)==2 and r[0]['amount']==1000

def test_ambiguous_columns():
 v=['Városüzemeltetési iroda','Városi Piac','világítás javítása','Fiktív Alfa Kft.','igénylés','2026.01.01','1000 Ft','2000 Ft'];r,e=table([v,v],'s');assert not r and e

def test_cross_organization():
 x=reconcile([rec(),rec('invoice','b',org='kultura')]);assert x['cases'][0]['status']=='missing' and len(x['unlinked'])==1

def test_ambiguous_identity():
 x=reconcile([rec(),rec(source='b'),rec('invoice','c')]);assert len(x['unlinked'])==1 and all(c['status']=='ambiguous' for c in x['cases'])

def test_duplicate_stage():
 x=reconcile([rec(),rec('invoice','b'),rec('invoice','c')]);assert len(x['unlinked'])==2 and x['cases'][0]['status']=='ambiguous'

def test_no_anchor():
 x=reconcile([rec('invoice')]);assert not x['cases'] and x['unlinked'][0]['reason']=='no_anchor'
@pytest.mark.parametrize('day',['2025-12-31','2026-01-16'])
def test_time_window(day):
 x=reconcile([rec(),rec('invoice','b',date=day)]);assert x['unlinked'][0]['reason']=='no_anchor'

def test_amount_is_not_identity():
 x=reconcile([rec(),rec('invoice','b',amount=2000)]);assert x['cases'][0]['status']=='conflict' and len(x['cases'][0]['records'])==2

def test_never_approve():
 x=reconcile([rec(),rec('order','b'),rec('completion','c'),rec('invoice','d')]);assert x['cases'][0]['status']=='consistent' and x['auto_approved']==0
@pytest.mark.parametrize('seed',['1731','2909','4817','6011','7927'])
def test_documents(seed):
 r=evaluate(Path(__file__).parent/'fixtures_v07'/seed);assert r['correct_fields']==r['total_fields'] and r['cases_correct']==r['cases_total'];assert r['wrong_links']==r['wrong_consistent']==r['unexpected_records']==0;assert r['eligible_links_found']==r['eligible_links'];assert r['issue_reasons']['image_only_or_empty_page']==1
