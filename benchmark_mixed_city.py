"""Synthetic mixed-format end-to-end benchmark; independent scenario labels."""
import csv, io, random, json, sys, hashlib
from pathlib import Path
from docx import Document
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from artifact_tool import Workbook,SpreadsheetFile
from nyirbator_security import demo
from strategic import StrategicOps
from contract_ops import ContractOps
from citizen import Rejected,digest
from analyst import UNITS

H=['Intézményazonosító','Hónap','Mutató','Mértékegység','Érték']
O='tourism'; P='2026-11'; PRE='2026-10'
KINDS=['clean','duplicate','conflict','missing','wrong_unit','foreign_scope','broken_pdf','formula','no_budget','stale','wrong_period','bad_value']

def make(path,rows,rng,formula=False):
    p=path;order=rng.sample(range(5),5);header=[H[i] for i in order]; rr=[[row[i] for i in order] for row in rows];suffix=p.suffix
    if suffix=='.csv':
        with p.open('w',encoding='utf-8-sig',newline='') as f:w=csv.writer(f,delimiter=';');w.writerow(header);w.writerows(rr)
    elif suffix=='.xlsx':
        wb=Workbook.create();sh=wb.worksheets.add('Havi adatok');sh.get_range_by_indexes(0,0,len(rr)+1,5).values=[header]+rr;sh.get_range('A:E').format.column_width=25;sh.get_range('A1:E1').format.font.bold=True
        if formula:sh.get_cell(1,order.index(4)).formulas=[['=1+1']]
        SpreadsheetFile.export_xlsx(wb).save(str(p))
    elif suffix=='.docx':
        doc=Document();t=doc.add_table(rows=1,cols=5);t.style='Table Grid'
        for c,h in zip(t.rows[0].cells,header):c.text=h
        for row in rr:
            for c,x in zip(t.add_row().cells,row):c.text=str(x)
        doc.save(p)
    elif suffix=='.pdf':
        pdfmetrics.registerFont(TTFont('DVS','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'));c=canvas.Canvas(str(p));c.setFont('DVS',11);y=790
        for row in rr:
            for h,x in zip(header,row):c.drawString(40,y,f'{h}: {x}');y-=16
            c.drawString(40,y,'---');y-=22
        c.save()

def run(root,seed):
    rng=random.Random(seed); root.mkdir(parents=True,exist_ok=True);results=[]
    for kind in KINDS:
        folder=root/kind;folder.mkdir(exist_ok=True);k,u,sec,x=demo(contract_review=True);s=StrategicOps(u)
        # Independent operational sources, not invented from document data.
        c=ContractOps(u);c.provision({'id':'synthetic-guarding','provider':'security_provider','client':O,'rate':3500,'mode':'sandbox','windows':[{'site':'demo-facility','start':0,'end':60}]})
        sec.note('dispatch','c','demo-public','waste-demo','waste','synthetic',1);sec.route('dispatch','c','demo-public','waste-demo',1)
        sec.note('security_provider','g1','demo-facility','maintenance-demo','maintenance','synthetic',1);sec.route('security_provider','c','demo-facility','maintenance-demo',1)
        energy=rng.randrange(2000,3000);maint=rng.randrange(1000,1500);cost=energy+maint+7000;budget=cost*2 if kind!='no_budget' else cost-1000
        def rows(period,items):return [[O,period,m,UNITS[m],v] for m,v in items.items()]
        previous=rows(PRE,{'energy_cost':energy*3//4,'maintenance_cost':maint,'operating_cost':cost-500})
        a=rows(P,{'energy_cost':energy,'operating_cost':cost}); b=rows(P,{'maintenance_cost':maint,'operating_budget':budget}); d=rows(P,{'receivables':100000,'security_required':60,'security_verified':50})
        if kind=='duplicate':b.append(a[0].copy())
        if kind=='conflict':b.append(a[0][:-1]+[energy+10])
        if kind=='missing':d=d[1:]
        if kind=='wrong_unit':b[0][3]='EUR'
        if kind=='foreign_scope':b[0][0]='maintenance'
        if kind=='wrong_period':b[0][1]=PRE
        if kind=='bad_value':d[0][-1]='1,000'
        files=[('prior.csv',previous,PRE),('current.xlsx',a,P),('budget.docx',b,P),('security.pdf',d,P)]
        for filename,rs,period in files:
            p=folder/filename;make(p,rs,rng,formula=(kind=='formula' and p.suffix=='.xlsx'))
            if kind=='broken_pdf' and p.suffix=='.pdf':p.write_bytes(b'broken PDF')
            s.a.data.ingest_document(O,'c',period,p.read_bytes(),p.suffix,2)
        snap=s.a.report(O,'c',P,2);assumptions={'stress_pct':10,'future_budgets':[budget,budget],'capacity':[10,10],'basis':'synthetic scenario','options':[{'id':'energy-efficiency','bucket':'energy','cost':[100,0],'hours':[1,0],'savings':{'normal':[0,500],'stress':[0,300]},'group':'','approved_candidate':True,'service_unchanged':True}]}
        status='blocked'; reason='';iid=None
        try:
            rid,dossier=s.propose(O,'c',P,assumptions,2)
            if kind=='stale':s.a.data.ingest_csv(O,'c',P,f'org;period;metric;unit;value\n{O};{P};energy_cost;HUF;{energy+1}\n'.encode(),3)
            iid=s.approve_review(O,'r',rid,4);status='review_queued'
        except Rejected as e:reason=str(e)
        expected='review_queued' if kind in {'clean','duplicate'} else 'blocked'
        closed=[];now=5
        while True:
            offers=u.offer('c',now)
            if not offers:break
            for tid,_ in offers:
                j=u._job(tid);u.accept(j['org'],'c',tid,now);u.close(j['org'],'r',tid,'synthetic review only',now+1);closed.append(j['category'])
            now+=1
        valid=k.verify();results.append({'kind':kind,'expected':expected,'status':status,'reason':reason,'current_facts':len(snap['current']['facts']),'issues':len(snap['current']['issues']),'conflicts':len(snap['current']['conflicts']),'duplicates':snap['current']['duplicates'],'findings':snap['findings'],'closed':closed,'audit_events':k.anchor()[0],'chain_valid':valid,'correct':expected==status and valid})
        k.db.close()
    return {'seed':seed,'synthetic':True,'cases':results,'files':4*len(results),'correct':sum(x['correct'] for x in results),'audit_events':sum(x['audit_events'] for x in results),'closed':sum(len(x['closed']) for x in results),'live_actions':0}
if __name__=='__main__':
    root=Path(sys.argv[1]);seed=int(sys.argv[2]);print(json.dumps(run(root,seed),indent=2,ensure_ascii=False))
