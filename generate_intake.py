"""Synthetic randomized fixtures; oracle outside input directory."""
import csv,json,random,sys
from pathlib import Path
from docx import Document
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from artifact_tool import Workbook,SpreadsheetFile
LABELS=[['Ügyazonosító','Típus','Összeg','Helyszín'],['Ügyszám','Bizonylat','Nettó érték','Telephely'],['Hivatkozás','Iratfajta','Nettó összeg','Létesítmény'],['Ügyiratszám','Típus','Érték (Ft)','Telephely']]
ROLE=['Igény','Megrendelés','Teljesítés','Számla']
SITES=['Kemping','Sárkányfürdő','Városi Piac','Sporttelep','Inkubátorház']
def generate(root,seed,n=40):
 rng=random.Random(seed); root.mkdir(parents=True,exist_ok=True); feed=root/'input';feed.mkdir(exist_ok=True)
 rows=[[] for _ in range(4)]; oracle={}; invalid=0
 for idx in rng.sample(range(100000,999999),n):
  key=f'NB-{idx}'; price=rng.randrange(15,2400)*100; site=rng.choice(SITES)
  scenario=rng.choices(['consistent','conflict','missing','duplicate'],[55,17,18,10])[0]
  skip=rng.randrange(1,4) if scenario=='missing' else -1; change=rng.randrange(1,4) if scenario=='conflict' else -1
  for k in range(4):
   if k==skip: continue
   cost=price+(rng.choice([-100,100,500,1000]) if k==change else 0)
   ref=key.lower() if rng.random()<.25 else key
   val=cost if k==1 else f'{cost:,}'.replace(',',' ')+rng.choice([' Ft',' HUF',''])
   row=[ref,ROLE[k],val,site.upper() if rng.random()<.25 else site];rows[k].append(row)
   if scenario=='duplicate' and k==3: rows[k].append(row.copy())
  oracle[key]={'status':'consistent' if scenario=='duplicate' else scenario,'duplicates':int(scenario=='duplicate')}
 rows[3].append(['',ROLE[3],'150 000 Ft','Kemping']); invalid+=1
 for r in rows:rng.shuffle(r)
 orders=[rng.sample(range(4),4) for _ in range(4)]
 headers=[[LABELS[(seed+k)%4][j] for j in orders[k]] for k in range(4)]
 def perm(k,r):return [r[j] for j in orders[k]]
 names=rng.sample(range(1000,9999),4)
 with (feed/f'export_{names[0]}.csv').open('w',encoding='cp1250' if seed%2 else 'utf-8-sig',newline='') as f:
  w=csv.writer(f,delimiter=';' if seed%2 else ',');w.writerow(headers[0]);w.writerows(perm(0,r) for r in rows[0])
 wb=Workbook.create();sh=wb.worksheets.add('Nyilvántartás'); data=[['Belső használatra','','',''],headers[1]]+[perm(1,r) for r in rows[1]]
 sh.get_range_by_indexes(0,0,len(data),4).values=data; sh.get_range('A2:D2').format={'fill':'#20354B','font':{'bold':True,'color':'#FFFFFF'}};sh.get_range('A:D').format.column_width=24
 SpreadsheetFile.export_xlsx(wb).save(str(feed/f'lista_{names[1]}.xlsx'))
 doc=Document();doc.add_heading('Teljesítési nyilvántartás – TESZT',0)
 if seed%2:
  table=doc.add_table(rows=1,cols=4);table.style='Light Shading Accent 1'
  for c,v in zip(table.rows[0].cells,headers[2]):c.text=v
  for r in rows[2]:
   for c,v in zip(table.add_row().cells,perm(2,r)):c.text=str(v)
 else:
  for r in rows[2]:
   for h,v in zip(headers[2],perm(2,r)):doc.add_paragraph(f'{h}: {v}')
   doc.add_paragraph('---')
 doc.save(feed/f'jegyzokonyv_{names[2]}.docx')
 pdfmetrics.registerFont(TTFont('DejaVu','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
 c=canvas.Canvas(str(feed/f'irattar_{names[3]}.pdf'),pagesize=(595,842))
 for start in range(0,len(rows[3]),10):
  c.setFont('DejaVu',13);c.drawString(40,804,'Számlakivonat – mesterséges tesztadatok');c.setFont('DejaVu',9); y=778
  for r in rows[3][start:start+10]:
   for h,v in zip(headers[3],perm(3,r)):
    c.drawString(40,y,f'{h}: {v}');y-=13
   c.drawString(40,y,'---');y-=20
  c.showPage()
 c.save()
 (root/'oracle.json').write_text(json.dumps({'cases':oracle,'invalid':invalid,'records':sum(map(len,rows))-invalid},ensure_ascii=False,indent=2))
if __name__=='__main__':
 for s in (613,914,1207):generate(Path(sys.argv[1])/str(s),s)
