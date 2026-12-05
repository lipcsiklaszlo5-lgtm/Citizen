import pytest
from pathlib import Path
from intake import record,extract,intake,reconcile,tabular

def row(**kw):
 return dict(ref='NB-123456',role='Igény',amount='12 300 Ft',site='Városi Piac')|kw
@pytest.mark.parametrize('bad',[{'ref':''},{'ref':'NB-123'},{'amount':'1,200'},{'amount':'100 EUR'},{'amount':'0'},{'amount':'=SUM(A1:A5)'},{'role':'unknown'},{'site':''}])
def test_invalid(bad):
 with pytest.raises(ValueError): record(row(**bad),'x','h')
def test_normalization():
 r=record(row(ref=' nb–123456 ',amount='12\u00a0300 HUF',site='VÁROSI PIAC'),'a','b'); assert (r['ref'],r['amount'],r['site'])==('NB-123456',12300,'varosi piac')
def test_conflicting_site():
 a=record(row(),'a','x'); b=record(row(role='Számla',site='Kemping'),'b','y'); assert reconcile([a,b])[a['ref']]['status']=='conflict'
def test_duplicates_not_completion():
 a=record(row(),'a','x'); r=reconcile([a,a])[a['ref']]; assert r['status']=='missing' and r['duplicates']==1
@pytest.mark.parametrize('name,data',[('broken.xlsx',b'not a workbook'),('broken.pdf',b'not a PDF'),('broken.docx',b'bad document'),('unknown.csv',b'alpha;beta\n1;2\n')])
def test_quarantine(tmp_path,name,data):
 p=tmp_path/name;p.write_bytes(data); found,issues=extract(p); assert not found and issues
@pytest.mark.parametrize('seed',['613','914','1207'])
def test_mixed_files(seed):
 import json
 batch=Path(__file__).parent/'fixtures'/seed; truth=json.loads((batch/'oracle.json').read_text()); res=intake(batch/'input'); assert res['records']==truth['records']; assert len(res['issues'])==truth['invalid']; assert res['auto_approved']==0
 assert {k:{'status':v['status'],'duplicates':v['duplicates']} for k,v in res['cases'].items()}==truth['cases']
 assert all(len(e['sha256'])==64 for c in res['cases'].values() for e in c['evidence'])
def test_unknown_column():
 with pytest.raises(ValueError): list(tabular([['ügyazonosító','típus','valami','helyszín']], 'x'))
def test_no_invented_case(tmp_path):
 assert intake(tmp_path)['cases']=={}
