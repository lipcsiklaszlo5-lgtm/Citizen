"""Synthetic benchmark author. Truth remains outside input. No case IDs in documents."""
import random, json, csv, sys, io
from pathlib import Path
from datetime import date,timedelta
from docx import Document
from artifact_tool import Workbook,SpreadsheetFile
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from PIL import Image,ImageDraw,ImageFont
# Independently stated benchmark vocabulary (matches approved deployment registry).
ORG={'turizmus':'Turisztikai igazgatóság','varos':'Városüzemeltetési iroda','kultura':'Kulturális központ'}
SITE={'piac':'Városi Piac','sport':'Sporttelep','raktar':'Központi raktár','furdo':'Sárkányfürdő','kemping':'Kemping'}
WORK={'villany':'világítás javítása','viz':'csaptelep cseréje','zár':'zár javítása','festes':'fal festése'}
VENDOR={'a':'Fiktív Alfa Kft.','b':'Fiktív Béta Kft.','c':'Fiktív Gamma Kft.'}
ROLE={'request':'igénylés','order':'megrendelés','completion':'teljesítés','invoice':'számla'}
VERB={'request':'kezdeményezte','order':'megrendelték','completion':'elvégezte','invoice':'kiszámlázta'}
FIELDS=['org','site','work','vendor','role','date','amount']; DICTS=dict(org=ORG,site=SITE,work=WORK,vendor=VENDOR,role=ROLE)
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

def display(r,f,numeric=False):
 if f=='date':return r[f].replace('-','.') if int(r[f][-2:])%2 else r[f]
 if f=='amount':return r[f] if numeric else f'{r[f]:,}'.replace(',',' ')+' Ft'
 return DICTS[f][r[f]]
def prose(r,rng):
 o,s,w,v=[display(r,k) for k in FIELDS[:4]]; d=display(r,'date'); a=display(r,'amount'); role=ROLE[r['role']]; verb=VERB[r['role']]
 return rng.choice([f'{d} napján a {o} ügyében {role} történt. A helyszín: {s}; {w}. A vállalkozó {v}; nettó érték {a}.',f'{v} közreműködésével {w} – {s}. {o}, {d}; a dokumentált nettó összeg {a}. Az ügyet {verb}.',f'A {s} területén {w} volt napirenden. {role.upper()} a {o} részére, {v} közreműködésével, {a} nettó értékben ({d}).'])

def generate(root,seed,n=48):
 rng=random.Random(seed); root.mkdir(parents=True,exist_ok=True); feed=root/'input';feed.mkdir(exist_ok=True)
 rows={role:[] for role in ROLE}; truth={}; allrows=[]
 def add(cid,sig,base,scenario,price=None):
  price=price or rng.randrange(100,4000)*100; expected=[]
  skip=rng.choice(list(ROLE)[1:]) if scenario=='missing' else None
  change=rng.choice(list(ROLE)[1:]) if scenario=='conflict' else None
  for j,role in enumerate(ROLE):
   if role==skip:continue
   offset=[0,1,4,7][j]
   if scenario=='chronology' and role=='invoice':offset=2
   r=dict(zip(FIELDS[:4],sig))|{'role':role,'date':(base+timedelta(days=offset)).isoformat(),'amount':price+(500 if role==change else 0)}
   item=(cid,r); rows[role].append(item);allrows.append(item); expected.append(role)
   if scenario=='duplicate' and role=='invoice':rows[role].append(item);allrows.append(item)
  truth[cid]={'status':('ambiguous' if scenario in ('collision','duplicate') else 'conflict' if scenario=='chronology' else scenario),'roles':expected}
 # Unique identity combinations for ordinary cases; deliberately overlap institutions across same sites.
 combos=[(o,s,w,v) for o in ORG for s in SITE for w in WORK for v in VENDOR];rng.shuffle(combos)
 for i in range(n):
  scenario=['consistent','consistent','consistent','missing','conflict','chronology','duplicate'][i%7]
  add(f'case{i}',combos[i],date(2026,1,1)+timedelta(days=rng.randrange(200)),scenario)
 # Four genuine collisions (eight cases): same identity, same dates, amount cannot disambiguate by design.
 for j in range(4):
  sig=combos[n+j];base=date(2026,8,1)+timedelta(days=j)
  for k in range(2):add(f'collision{j}-{k}',sig,base,'collision',price=50000+1000*k)
 # Orphan with no request; unknown institution narrative, and scanned page.
 r=dict(zip(FIELDS[:4],combos[n+4]))|{'role':'invoice','date':'2026-09-10','amount':77000};rows['invoice'].append(('orphan',r));allrows.append(('orphan',r))
 names=rng.sample(range(10000,99999),4); formats=['csv','xlsx','docx','pdf']; rng.shuffle(formats); loc_truth={}; file_formats={}
 def remember(loc,item):loc_truth[loc]={'case':item[0],'fields':item[1]}
 for idx,(role,items) in enumerate(rows.items()):
  rng.shuffle(items);fmt=formats[idx]; name=f'irat_{names[idx]}.{fmt}';file_formats[name]=role;path=feed/name
  if fmt in ('csv','xlsx'):
   cols=rng.sample(FIELDS,len(FIELDS)); headers=[f'X{rng.randrange(10000,99999)}' for f in cols]+['Megjegyzés']; data=[headers]
   for item in items:
    data.append([display(item[1],f,fmt=='xlsx') for f in cols]+['belső']);remember(f'{name}'+('/Adatok' if fmt=='xlsx' else '')+f':{len(data)}',item)
   if fmt=='csv':
    with path.open('w',encoding='cp1250',newline='') as f:csv.writer(f,delimiter=';').writerows(data)
   else:
    wb=Workbook.create();sh=wb.worksheets.add('Adatok');sh.get_range_by_indexes(0,0,len(data),len(headers)).values=data;sh.get_range('A1:H1').format={'fill':'#253B50','font':{'bold':True,'color':'#FFFFFF'}};sh.get_range('A:H').format.column_width=25;SpreadsheetFile.export_xlsx(wb).save(str(path))
  elif fmt=='docx':
   doc=Document();doc.add_heading('Fiktív intézményi iratok',0)
   for i,item in enumerate(items,2):doc.add_paragraph(prose(item[1],rng));remember(f'{name}/paragraph:{i}',item)
   doc.add_paragraph('Ismeretlen szervezet: Külső intézmény. Ez a bekezdés hiányos.');doc.save(path)
  else:
   pdfmetrics.registerFont(TTFont('CitizenTest',FONT));c=canvas.Canvas(str(path),pagesize=(595,842))
   import textwrap
   for i,item in enumerate(items,1):
    c.setFont('CitizenTest',14);c.drawString(40,790,'Fiktív intézményi bizonylat');c.setFont('CitizenTest',11)
    for j,line in enumerate(textwrap.wrap(prose(item[1],rng),width=75)):c.drawString(40,750-j*19,line)
    c.showPage();remember(f'{name}/page:{i}',item)
   im=Image.new('RGB',(800,300),'white');draw=ImageDraw.Draw(im);draw.text((35,40),'Fiktív szkennelt bizonylat\nNem gépi szöveg; ellenőrizendő.\nÖsszeg: 77 000 Ft',font=ImageFont.truetype(FONT,24),fill='black');c.drawImage(ImageReader(im),40,560,width=510,height=190);c.showPage();c.save()
 (root/'oracle.json').write_text(json.dumps({'cases':truth,'records':loc_truth,'formats':file_formats},ensure_ascii=False,indent=2))
if __name__=='__main__':
 for seed in map(int,sys.argv[2:]):generate(Path(sys.argv[1])/str(seed),seed)
