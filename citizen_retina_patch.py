"""Citizen V0.51. Presentation only. Public original budget separated from synthetic operations."""
import argparse, base64, hashlib, io, json, re, urllib.request
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--photo',action='store_true',help='Optional Wikimedia original, verified SHA1; requires Pillow for local WebP conversion.')
a=parser.parse_args()
p=Path('work_ui.html'); original=p.read_text(); s=original
assert 'Citizen v50 shell' in s, 'V0.50 required'
if 'Citizen v51 retina' in s:
    print('CITIZEN | V0.51 already installed');raise SystemExit(0)

source='https://nyirbator.hu/app/webroot/images/uploads/files/8%202026%20%28III_04_%29%20Ny%C3%ADrb%C3%A1tor%20V%C3%A1ros%20%C3%96nkorm%C3%A1nyzata%202026_%20%C3%A9vi%20k%C3%B6lts%C3%A9gvet%C3%A9s%C3%A9r%C5%91l%20%C3%A9s%20a%20k%C3%B6lts%C3%A9gvet%C3%A9s%20v%C3%A9grehajt%C3%A1s%C3%A1nak%20%282%29.pdf#page=1'
budget={'city':'Nyírbátor','period':'2026','kind':'original_annual_budget_appropriation','as_of':'2026-03-04','document':'8/2026. (III.04.) önkormányzati rendelet, 1. § (1)','source':source,'unit':'HUF','revenue':9511241275,'expense':11516702965,'deficit':2005461690,'operating_deficit':14853671,'capital_deficit':1990608019,'financing_revenue':2515000000,'financing_expense':509538310,'total_revenue':12026241275,'total_expense':12026241275,'actuals':None,'latest_amended_budget_verified':False,'provenance':'Manually transcribed from the published original decree, page 1; not live or monthly actuals.'}
assert budget['expense']-budget['revenue']==budget['deficit']==budget['operating_deficit']+budget['capital_deficit']==budget['financing_revenue']-budget['financing_expense']
assert budget['revenue']+budget['financing_revenue']==budget['total_revenue']==budget['total_expense']==budget['expense']+budget['financing_expense']
# Resolution-independent artwork; no photographic claim. Original user-provided crest and logo are untouched.
svg='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1800 460"><defs><linearGradient id="b" x2="1" y2="1"><stop stop-color="#0c285b"/><stop offset=".55" stop-color="#1c65ba"/><stop offset="1" stop-color="#67c8d1"/></linearGradient><linearGradient id="w" x2="1" y2="1"><stop stop-color="#48bbff" stop-opacity=".48"/><stop offset="1" stop-color="#b9ffde" stop-opacity=".22"/></linearGradient><linearGradient id="v" x2="1" y2=".5"><stop stop-color="#bdd8ff" stop-opacity=".05"/><stop offset="1" stop-color="#e1e9ff" stop-opacity=".56"/></linearGradient></defs><path fill="url(#b)" d="M0 0h1800v460H0z"/><path fill="url(#w)" d="M600 460C930 465 1050 5 1390 60S1710 270 1800 10V460Z"/><path fill="url(#v)" d="M770 460C1120 400 1120 140 1450 155S1730 310 1800 200V460Z"/><path fill="none" stroke="#d8f6ff" stroke-opacity=".22" stroke-width="2" d="M900 460Q1230 0 1800 125M1080 460Q1480 50 1800 240"/></svg>'''
background='url("data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()+'")'
credit=''
if a.photo:
    try:
        from PIL import Image,ImageOps
        url='https://upload.wikimedia.org/wikipedia/commons/d/d5/View_of_the_reformed_church_in_Ny%C3%ADrb%C3%A1tor_from_the_castle.jpg'
        req=urllib.request.Request(url,headers={'User-Agent':'Citizen municipal demo installer/0.51 (Wikimedia Commons attribution)'})
        with urllib.request.urlopen(req,timeout=35) as f:raw=f.read(10_000_001)
        assert len(raw)<=10_000_000 and hashlib.sha1(raw).hexdigest()=='8d86bb9b4a7cc6e8ba99499ee6b6cd59dccb7bc3','photo checksum mismatch'
        im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB');im.thumbnail((3840,2880),Image.Resampling.LANCZOS)
        output=io.BytesIO();im.save(output,'WEBP',quality=89,method=4);photo=output.getvalue()
        background='linear-gradient(90deg,#0d2b63 0%,#174b8eef 37%,#174b8e63 66%,#174b8e14 100%),url("data:image/webp;base64,'+base64.b64encode(photo).decode()+'")'
        credit='Fotó: Szilas / Wikimedia Commons · CC BY-SA 4.0 · átméretezve, WebP-be alakítva; a megjelenítés vágott.'
        print('PHOTO PASS |',im.size,'|',len(photo),'bytes')
    except Exception as e:
        print('PHOTO unavailable; sharp vector artwork retained:',type(e).__name__,str(e)[:160])
# Remove old low-resolution raster rather than keeping it in CSS.
s,n=re.subn(r"url\('data:image/png;base64,[A-Za-z0-9+/=]+\'\)","none",s,count=1)
assert n==1,'old hero asset missing'
css='''/* Citizen v51 retina */
:root{--ink:#11203a;--muted:#51647d;--line:#e4ebf6;--shadow:0 10px 32px #1f458414}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;background:radial-gradient(ellipse at 94% 0%,#dcecff,transparent 52%),radial-gradient(ellipse at 10% 100%,#d5f3e8,transparent 40%),#f4f7fc;color:var(--ink)}
main{max-width:1920px;padding-inline:clamp(16px,2.2vw,40px)}
.premium-hero,.v50-home .premium-hero,.v51-demo .premium-hero{background:__BG__ !important;background-size:cover!important;background-position:center 46%!important;min-height:164px;border-radius:22px;position:relative;overflow:hidden;border:1px solid #ffffff55;box-shadow:0 12px 26px #173a7420;padding:24px 28px;color:white}
.premium-hero h2,.v50-home .premium-hero h2{font-size:clamp(28px,3vw,44px);font-weight:720;letter-spacing:-.045em;line-height:1.12;text-wrap:balance;color:white}.premium-hero p{color:#f2f7ff!important;max-width:65ch;font-size:14px;line-height:1.5}.premium-hero .brief-kicker{color:#e0edff;font-size:11px;letter-spacing:.11em;font-weight:650}
.premium-card,.brief-stat,.premium-scenario{border:1px solid #fff;box-shadow:var(--shadow);border-radius:20px}.premium-card{padding:clamp(16px,1.55vw,24px);background:#ffffffed}.premium-card h3{font-size:16px;letter-spacing:-.025em}.brief-grid{gap:14px}.brief-stat{min-height:102px;padding:17px 18px}.brief-number{font-variant-numeric:tabular-nums;letter-spacing:-.045em;font-size:clamp(24px,2.15vw,36px);line-height:1.1}.brief-stat small{font-size:12px;line-height:1.3}.brief-row{font-size:13px;font-variant-numeric:tabular-nums;gap:12px}.brief-track{height:9px;border-radius:99px;background:#e9eef8}.brief-bar{border-radius:99px;background:linear-gradient(90deg,#ffb552,#ee5061);transition:width .25s ease}.premium-card details{border:1px solid #e8edf6;border-radius:14px;padding:11px;background:#f8faff}.premium-card details:hover{background:#f1f6ff}.premium-ring{font-variant-numeric:tabular-nums}.v50-nav button{transition:background .16s ease,box-shadow .16s ease}.v50-nav button:focus-visible,button:focus-visible,a:focus-visible{outline:2px solid #2b76e9;outline-offset:3px}.v51-public .composer,.v51-public .experience-tools,.v51-public>small{display:none!important}.v51-public #feed{min-height:0}.v51-switch{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 12px}.v51-switch span{font-size:12px;color:var(--muted)}.v51-switch button{font-weight:600}.v51-source{font-size:12px;line-height:1.55;overflow-wrap:anywhere;color:var(--muted)}.v51-source a{color:#185bc4}.v51-missing{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:12px}.v51-missing>div{border:1px solid #e3eaf5;border-radius:12px;padding:12px;background:#f6f9fd}.v51-missing strong{display:block;font-size:13px;color:var(--ink)}.v51-missing small{color:var(--muted);font-size:12px}.v51-public .brief-stat{min-width:0}.v51-public .brief-stat .brief-number{font-size:clamp(20px,2vw,32px)}.v51-public .brief-stat .v51-exact{display:block;font-size:11px;color:#425875;font-variant-numeric:tabular-nums;margin-top:4px}.v51-public .brief-grid{margin-top:14px}.v51-public .premium-panels{margin-top:16px}.v51-credit{display:block;margin:6px 0;color:#526481;font-size:10px;overflow-wrap:anywhere}.v51-credit a{color:inherit}.v51-public .premium-card .sub{line-height:1.5}.v51-public .brief-note{margin-top:13px}.v51-public .brief-row>span:last-child{white-space:nowrap}.v51-public .brief-bar{background:linear-gradient(90deg,#48a5fc,#235ddc)}
@media(min-width:1200px){.premium-panels{grid-template-columns:minmax(0,1.18fr) minmax(0,1fr)}}
@media(max-width:800px){main{padding-inline:12px}.premium-hero,.v50-home .premium-hero,.v51-demo .premium-hero{padding:18px;min-height:135px}.brief-grid{gap:8px}.brief-stat{padding:12px;min-height:85px}.v51-public .brief-stat .brief-number{font-size:20px}.v51-public .brief-stat .v51-exact{font-size:10px}.v51-missing{grid-template-columns:1fr}}
@media(max-width:380px){.v51-public .brief-grid{grid-template-columns:1fr}.v51-public .brief-row{flex-wrap:wrap}.v51-public .brief-row>span:last-child{white-space:normal}.premium-hero p{font-size:12px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
'''.replace('__BG__',background)
js='''// Citizen v51 public budget, never merged into synthetic operational records.
const budget51=__BUDGET__;
const photoCredit51=__CREDIT__;
function credit51(){const c=el('div',undefined,'v51-credit');if(photoCredit51){c.append(el('span',photoCredit51+' '));for(const [label,url] of [['Eredeti kép','https://commons.wikimedia.org/wiki/File:View_of_the_reformed_church_in_Ny%C3%ADrb%C3%A1tor_from_the_castle.jpg'],['Licenc','https://creativecommons.org/licenses/by-sa/4.0/']]){const a=el('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';c.append(a,document.createTextNode(' · '))}}return c}
function modeSwitch51(publicView){const x=el('div',undefined,'v51-switch');x.append(el('span',publicView?'Nyilvános, ellenőrizhető forrás · eredeti éves terv':'Mesterséges operációs tesztadatok · elkülönített demó'),btn(publicView?'Operációs demó megnyitása':'Nyilvános költségvetés',()=>navigate50(publicView?'demo':'home')));return x}
function publicBudget51(){const b=budget51,c=el('section',undefined,'brief');c.append(modeSwitch51(true));const hero=el('header',undefined,'premium-hero');hero.append(el('div','NYÍRBÁTOR · EREDETI ÉVES KÖLTSÉGVETÉS · 2026','brief-kicker'),el('h2','Döntési áttekintés'),el('p','A kihirdetett költségvetési rendelet alapján. Nem aktuális teljesítési adat.'));c.append(hero);const grid=el('div',undefined,'brief-grid');for(const [v,label,i] of [[b.revenue,'Költségvetési bevétel','layers'],[b.expense,'Költségvetési kiadás','tasks'],[b.deficit,'Hiány finanszírozás előtt','alert'],[b.total_expense,'Főösszeg finanszírozással','contract']]){const k=el('div',undefined,'brief-stat'),ico=el('span',undefined,'premium-icon'),t=el('div');ico.append(icon50(i));const n=el('div',(v/1e9).toLocaleString('hu-HU',{minimumFractionDigits:2,maximumFractionDigits:2})+' Mrd','brief-number');n.title=moneyHu(v);t.append(n,el('small',label),el('span',moneyHu(v),'v51-exact'));k.append(ico,t);grid.append(k)}c.append(grid);const panels=el('div',undefined,'premium-panels'),fin=el('section',undefined,'premium-card'),missing=el('section',undefined,'premium-card');fin.append(heading50('Költségvetés és finanszírozás','chart'),el('p','Eredeti 2026. évi előirányzatok, forintban.','sub'));for(const [label,v] of [['Költségvetési bevétel',b.revenue],['Költségvetési kiadás',b.expense],['Finanszírozási bevétel',b.financing_revenue],['Finanszírozási kiadás',b.financing_expense]]){const row=el('div',undefined,'brief-row');row.append(el('span',label),el('span',moneyHu(v)));const track=el('div',undefined,'brief-track'),bar=el('div',undefined,'brief-bar');bar.style.width=(100*v/b.total_expense)+'%';track.append(bar);fin.append(row,track)}fin.append(el('p','A finanszírozási többlet a költségvetési hiányt az eredeti tervben kiegyenlíti.','sub'));missing.append(heading50('Operációs adatok állapota','shield'),el('p','A város valós működéséről csak forrással igazolt adat jelenhet meg.','sub'));const items=el('div',undefined,'v51-missing');for(const [label,detail] of [['Létesítmények','Havi keret és tényköltség'],['Vagyonvédelem','Szerződéses és igazolt órák'],['Városrendészet','Aktuális nyitott ügyek'],['Energetika','Mért fogyasztás'],['Karbantartás','Határidők és státuszok'],['Szerződések','Érvényes kötelezettségek']]){const x=el('div');x.append(el('strong',label),el('small',detail+' · nincs bekötve'));items.append(x)}missing.append(items);panels.append(fin,missing);c.append(panels);const src=el('section',undefined,'premium-card');src.append(heading50('Forrás és értelmezés','reports'));const ref=el('p',b.document+' · 2026. március 4. · kézzel ellenőrzött átvétel. ','v51-source'),link=el('a','Eredeti rendelet megnyitása');link.href=b.source;link.target='_blank';link.rel='noopener noreferrer';ref.append(link);src.append(ref,el('p','Nem a decemberi hatályos módosított keret és nem tényleges kiadás. Az évközi módosítások nincsenek feldolgozva. A létesítményi költségvetési forgatókönyvek valós adatok nélkül nem számíthatók.','brief-note'));c.append(src);return c}
'''.replace('__BUDGET__',json.dumps(budget,ensure_ascii=False)).replace('__CREDIT__',json.dumps(credit,ensure_ascii=False))

def rep(old,new):
    global s
    assert old in s, 'Missing anchor: '+old[:100]
    s=s.replace(old,new,1)
rep('</style>',css+'\n</style>')
rep('const nav50=',js+'\nconst nav50=')
rep("['home','Vezérlőpult','home'],['work'", "['home','Vezérlőpult','home'],['demo','Operációs demó','chart'],['work'")
rep("document.querySelector('main').classList.toggle('v50-home',v==='home');", "document.querySelector('main').classList.toggle('v50-home',v==='home'||v==='demo');document.querySelector('main').classList.toggle('v51-public',v==='home');document.querySelector('main').classList.toggle('v51-demo',v==='demo');const label=document.querySelector('.top .banner');if(label)label.textContent=v==='home'?'Nyilvános éves terv · nem élő':'Mesterséges adatok · nem éles';")
rep("feed.append(root);for(const [v,count]", "feed.append(root);if(view50==='home'){for(const badge of document.querySelectorAll('.v50-count'))badge.hidden=true;root.append(publicBudget51());return}for(const [v,count]")
rep("if(view50==='home'){if(b){root.append(briefPanel(b),metadata,", "if(view50==='demo'){root.append(modeSwitch51(false));if(b){root.append(briefPanel(b),metadata,")
# Explicit dataset label on every integrated demo report, including Work results.
rep("document.querySelector('.top').append(tools);setView50('home');", "document.querySelector('.top').append(tools);if(photoCredit51)document.querySelector('.top').after(credit51());setView50('home');")
rep("'VÁROSVEZETŐI HELYZETKÉP · '+b.period", "'OPERÁCIÓS DEMÓ · '+b.period")
rep("'A konfigurált létesítmények pénzügyi adatai és az aktuális operációs ügyek.'", "'Mesterséges létesítményadatok és operációs tesztügyek; nem Nyírbátor tényleges működési adatai.'")
# Keep data and backend unchanged; source snapshot is separately inspectable.
backup=p.with_suffix('.html.pre-retina.bak');backup.write_text(original)
p.write_text(s)
d=Path('docs/data');d.mkdir(parents=True,exist_ok=True);(d/'nyirbator_original_budget_2026.json').write_text(json.dumps(budget,ensure_ascii=False,indent=2)+'\n')
print('CITIZEN | V0.51 RETINA INSTALLED | public original budget separated | database unchanged')
