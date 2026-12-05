from pathlib import Path
import re, shutil

CSS = r'''
/* Citizen experience v1 — presentation only */
:root{--accent:#1769d2;--line:#e7e8eb;--soft:#f4f5f7;--muted:#626870}
#layout{grid-template-columns:248px minmax(0,1fr);align-items:start}
aside{position:sticky;top:0;height:100dvh;background:#f7f8fa;padding:24px 18px;overflow:auto}aside h1.brand img{width:155px}aside .mini{font-size:11px;letter-spacing:.055em}#identityLabel{margin-top:20px}#new{font-weight:600;background:white;border:1px solid var(--line);margin:18px 0}main{max-width:980px;padding:24px 44px 40px;margin:0 auto;width:100%}.top{margin-bottom:24px}.welcome{padding:80px 0 42px}.welcome h2{font-size:40px;font-weight:650;letter-spacing:-.05em}.user{max-width:78%;margin:16px 0 20px auto;background:#f2f4f7;border-radius:20px 20px 5px 20px}.answer>h2{font-size:17px;letter-spacing:-.02em}.composer{padding:16px 18px;position:sticky;bottom:12px;z-index:3;box-shadow:0 12px 40px #172b4214;background:#fff}.composer textarea{min-height:62px}.controls #send{margin-left:auto;border-radius:14px;padding:10px 18px}.composer .controls label{cursor:pointer}.experience-tools{margin:8px 0 12px;color:var(--muted);font-size:12px}.experience-tools summary{padding:7px 0}.experience-tools .chip{font-size:12px}#examples{padding-top:6px}.answer>details{font-size:13px;color:var(--muted);margin:14px 0}.answer>details pre{color:var(--ink)}.brief{border:1px solid var(--line);border-radius:24px;padding:24px;box-shadow:0 6px 24px #172b4207}.brief h2{font-size:26px;letter-spacing:-.04em;margin:4px 0 8px}.brief h3{font-size:16px;margin:25px 0 12px;letter-spacing:-.015em}.brief-kicker{font-size:11px;color:var(--muted);letter-spacing:.09em;text-transform:uppercase}.brief-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:20px 0}.brief-stat{background:#f6f7f9;border-radius:15px;padding:14px 12px;min-width:0}.brief-number{font-size:28px;letter-spacing:-.045em;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.2}.brief-stat small{display:block;font-size:12px;margin-top:6px}.brief-row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;font-size:13px}.brief-row span:last-child{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}.brief-track{height:7px;border-radius:8px;background:#eef0f3;overflow:hidden}.brief-bar{height:100%;background:#3978cc;border-radius:8px}.brief-bar.alt{background:#9daabd}.brief details{border-top:1px solid var(--line);padding:12px 0;font-size:14px}.brief details summary{font-weight:600}.brief-note{font-size:12px;color:var(--muted);background:#f6f7f9;border-radius:12px;padding:12px;margin:18px 0 0}.brief-table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}.brief-table th,.brief-table td{padding:10px 6px;text-align:right;border-bottom:1px solid var(--line)}.brief-table th:first-child,.brief-table td:first-child{text-align:left}.brief-table th{color:var(--muted);font-weight:500}.proposal{padding:16px;border:1px solid #dce5f2;background:#f8faff;border-radius:16px;margin:12px 0}.proposal p{margin:8px 0 14px}.proposal button{font-weight:600}.dot-heading{margin-top:22px;font-weight:600}.watch{border-radius:10px;background:white;padding:10px;margin-top:8px}#status{font-size:12px}.technical-controls{font-size:12px;color:var(--muted);margin-top:8px}.technical-controls .controls{margin-top:8px}#send:disabled{opacity:.55}
@media(max-width:850px){main{padding:20px 24px}.brief-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:680px){#layout{display:block}aside{position:static;height:auto;padding:16px}main{padding:16px}.brief{padding:16px}.welcome{padding:34px 0}.welcome h2{font-size:30px}.composer{position:static}.brief-table th,.brief-table td{padding:8px 3px;font-size:12px}}
'''
JS = r'''
const experienceOrg={dispatch:'Városvezetés',maintenance:'Városüzemeltetés',tourism:'Turisztikai Kft.',public_safety:'Városrendészet',security_provider:'Vagyonvédelem'};
const experienceRole={director:'Vezető',coordinator:'Koordinátor',reviewer:'Ellenőrző',guard:'Vagyonőr',recipient:'Átvevő'};
const briefLabels={source_quality:'Hiányzó vagy ellentmondó adatok',budget_gap:'Keret feletti költség',guard_coverage_difference:'Őrzési óraszám eltérése',cost_bridge:'Költségváltozás bontása',operational_review:'Operációs ellenőrzés'};
const moneyHu=v=>Number(v).toLocaleString('hu-HU')+' Ft';
function briefPanel(b){
 const c=el('section',undefined,'brief'),cov=b.simulation.coverage,find=b.findings;
 const names=new Map(b.sites.map(s=>[JSON.stringify([s.org,s.site]),s.name]));
 const loc=f=>names.get(JSON.stringify(f.scope))||f.scope.map(x=>experienceOrg[x]||x).join(' / ');
 c.append(el('div','VÁROSVEZETŐI HELYZETKÉP · '+b.period,'brief-kicker'),el('h2','Döntési áttekintés'),el('p','A konfigurált létesítmények pénzügyi adatai és az aktuális operációs ügyek.','muted'));
 const g=el('div',undefined,'brief-grid');
 for(const [v,label] of [[cov.complete_sites+'/'+cov.configured_sites,'Költség- és keretadattal'],[find.length,'Ellenőrzendő megállapítás'],[b.capacity.overdue_count,'Lejárt ügy'],[b.contracts.length,'Szerződés']]){const x=el('div',undefined,'brief-stat');x.append(el('div',String(v),'brief-number'),el('small',label));g.append(x)}c.append(g);
 c.append(el('p',b.capacity.open_count+' nyitott ügy · '+b.capacity.overdue_count+' lejárt ügy','muted'));
 const budget=find.filter(f=>f.kind==='budget_gap').sort((a,b)=>b.difference_huf-a.difference_huf);
 if(budget.length){c.append(el('h3','Költségkeretet túllépő létesítmények'));const max=Math.max(...budget.map(f=>f.difference_huf));for(const f of budget){const row=el('div',undefined,'brief-row');row.append(el('span',loc(f)),el('span',moneyHu(f.difference_huf)));const track=el('div',undefined,'brief-track'),bar=el('div',undefined,'brief-bar');bar.style.width=(100*f.difference_huf/max)+'%';track.append(bar);c.append(row,track)}}
 c.append(el('h3','Költségvetési forgatókönyvek'));
 if(b.simulation.scenarios.length){const table=el('table',undefined,'brief-table'),head=el('thead'),hr=el('tr');for(const v of ['Keretcsökkentés','Fedezeti hiány','Elméleti közös keret hiánya'])hr.append(el('th',v));head.append(hr);table.append(head);const tbody=el('tbody');for(const z of b.simulation.scenarios){const row=el('tr');for(const v of [z.cut_pct+'%',moneyHu(z.uniform_gap_huf),moneyHu(z.pooled_gap_huf)])row.append(el('td',v));tbody.append(row)}table.append(tbody);c.append(table)}else c.append(el('p','Nem számítható: hiányos vagy ellentmondó költség- és keretadatok.','muted'));
 c.append(el('small','Elméleti, korlátozás nélküli átcsoportosítás; nem engedélyezett intézkedés vagy bizonyított megtakarítás.'));
 c.append(el('h3','Ellenőrzési részletek'));
 for(const kind of new Set(find.map(f=>f.kind))){const entries=find.filter(f=>f.kind===kind),d=el('details');d.append(el('summary',(briefLabels[kind]||'Egyéb megállapítás')+' · '+entries.length));for(const f of entries){const row=el('div',undefined,'brief-row');row.append(el('span',loc(f)));const v=f.difference_huf!==undefined?moneyHu(f.difference_huf):f.difference_minutes!==undefined?f.difference_minutes+' perc':'';if(v)row.append(el('span',v));d.append(row)}c.append(d)}
 c.append(el('p','Kizárólag döntési javaslat. Nem igazolt ok-okozat, szolgáltatásminőség vagy megtakarítás. A pénzügyi adatok időszaka és az aktuális ügylista eltérő. A források a részletes eredményben érhetők el.','brief-note'));return c;
}
'''

def install(root):
 p=root/'work_ui.html'; s=p.read_text(encoding='utf-8')
 if 'Citizen experience v1' in s: print('CITIZEN | EXPERIENCE ALREADY INSTALLED');return
 def replace(old,new):
  nonlocal s
  if s.count(old)!=1:raise SystemExit('Unexpected UI structure; no changes: '+old[:100])
  s=s.replace(old,new,1)
 replace('</style></head>',CSS+'</style></head>')
 replace('function show(t){',JS+'\nfunction show(t){')
 start=s.index('if(d.city_brief){'); end=s.index('if(d.city_scenario){',start)
 s=s[:start]+"if(d.city_brief)a.append(briefPanel(d.city_brief));"+s[end:]
 replace('<div id="examples"></div>','<details class="experience-tools"><summary>Feladatminták</summary><div id="examples"></div></details>')
 replace('<p class="mini">Dot · Folyamatos feladatok</p>','<p class="dot-heading">Dot · Folyamatos feladatok</p>')
 replace("el('option',m.org+' · '+m.role)","el('option',(experienceOrg[m.org]||m.org)+' · '+(experienceRole[m.role]||m.role))")
 replace("j.username+' · '+j.org+' · '+j.role","j.username+' · '+(experienceOrg[j.org]||j.org)+' · '+(experienceRole[j.role]||j.role)")
 if "if(d.suggestion){const proposal=el('div',undefined,'artifact semanticProposal');proposal.append(el('h2','Így értelmeztem a kérésed'),el('p',d.suggestion),el('small','Ez még csak javaslat. Az időszakot és a kiválasztott intézményt ellenőrizd. Az átfogó szimuláció a rendelkezésre álló forgatókönyveket mutatja, nem feltétlenül a kért egyedi százalékot.'),btn('Használom ezt a feladatot',()=>{$('task').value=d.suggestion;$('task').focus()},'primary'));a.append(proposal)}" in s:replace("if(d.suggestion){const proposal=el('div',undefined,'artifact semanticProposal');proposal.append(el('h2','Így értelmeztem a kérésed'),el('p',d.suggestion),el('small','Ez még csak javaslat. Az időszakot és a kiválasztott intézményt ellenőrizd. Az átfogó szimuláció a rendelkezésre álló forgatókönyveket mutatja, nem feltétlenül a kért egyedi százalékot.'),btn('Használom ezt a feladatot',()=>{$('task').value=d.suggestion;$('task').focus()},'primary'));a.append(proposal)}","if(d.suggestion)a.append(btn('Javasolt értelmezés: '+d.suggestion,()=>{$('task').value=d.suggestion;$('task').focus()},'chip'));")
 replace("if(d.suggestion)a.append(btn('Javasolt értelmezés: '+d.suggestion,()=>{$('task').value=d.suggestion;$('task').focus()},'chip'));","if(d.suggestion){const proposal=el('div',undefined,'proposal');proposal.append(el('small','Így értelmeztem a kérésedet'),el('p',d.suggestion),el('small','Ellenőrizd a javasolt feladatot, időszakot és a kiválasztott intézményi munkateret.'),btn('Feladat jóváhagyása és indítása',()=>{if(busy)return;if($('task').value.trim()||selected.length){showStatus('Előbb küldd el vagy töröld a jelenlegi piszkozatot.',true);return;}$('task').value=d.suggestion;$('send').click()},'primary'));a.append(proposal)}")
 # Keep all raw evidence accessible in the existing technical details. Don't display unknown_intent after a valid proposal.
 fast="if(d.reason==='unknown_intent'){if(!d.suggestion)a.append(el('p','Ezt a kérést még nem tudtam biztosan értelmezni. Adj meg konkrét feladatot és időszakot.','muted'));}else if(d.reason)a.append(el('p',"
 if fast in s:replace(fast,"if(d.reason)a.append(el('p',")
 replace("if(d.reason)a.append(el('p',", "if(d.reason&&!(d.reason==='unknown_intent'&&d.suggestion))a.append(el('p',")
 replace(":d.reason,'error'));if(d.outcome_brief)",":d.reason==='unknown_intent'?'Nem sikerült egyértelműen értelmeznem a feladatot. Kérlek, fogalmazd meg pontosabban.':d.reason,'error'));if(d.outcome_brief)")
 replace("statusNames[r.status]||r.status,'muted'", "(d.suggestion&&r.status==='needs_input'?'Megerősítésre vár':statusNames[r.status]||r.status),'muted'")
 backup=p.with_suffix('.html.pre-experience')
 if not backup.exists():shutil.copy2(p,backup)
 p.write_text(s,encoding='utf-8')
 print('CITIZEN | EXPERIENCE UI INSTALLED | backend and database unchanged')

if __name__=='__main__':install(Path.cwd())
