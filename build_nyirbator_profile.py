import json
from pathlib import Path
BASE='https://nyirbator.hu/'
S={
 'org':BASE+'a-szervezeti-struktura', 'institutions':BASE+'koltsegvetesi-szervek',
 'assets':BASE+'nyirbatori-vagyonkezelo-es-szolgaltato-intezmeny',
 'tourism':BASE+'nyirbatori-sport-es-turisztikai-nonprofit-kft-',
 'reports':BASE+'20260325', 'report':BASE+'app/webroot/images/uploads/files/4_%20napirend%202025_%20%C3%A9vi%20besz%C3%A1mol%C3%B3%20Vagyonkezel%C5%91%20Int%C3%A9zm%C3%A9ny.pdf',
 'budget':BASE+'2026-evi-rendeletek-', 'intake':BASE+'online-lakossagi-bejelentes',
 'services':BASE+'kozszolgaltatasok', 'szmsz_draft':BASE+'app/webroot/images/uploads/files/11_%20napirend%20el%C5%91terjeszt%C3%A9s%202025_%20%C3%A9vi%20PH%20SZMSZ%20m%C3%B3dos%C3%ADt%C3%A1s.pdf', 'budget_amendment':BASE+'app/webroot/images/uploads/files/25%202026%20%28XI_05_%29%20Ny%C3%ADrb%C3%A1tor%20V%C3%A1ros%20%C3%96nkorm%C3%A1nyzata%202026_%20%C3%A9vi%20k%C3%B6lts%C3%A9gvet%C3%A9s%C3%A9r%C5%91l%20%C3%A9s%20a%20k%C3%B6lts%C3%A9gvet%C3%A9s%20v%C3%A9grehajt%C3%A1sa%20szab%C3%A1lyair%C3%B3l%20sz%C3%B3l%C3%B3%208%202026_%20%28III_04_%29%20%C3%B6nkorm%C3%A1nyzati%20rendelet%20m%C3%B3dos%C3%ADt%C3%A1s%C3%A1r%C3%B3l.pdf'}
orgs=[]
def org(id,name,kind,source,parent=None):orgs.append(dict(id=id,name=name,kind=kind,source=source,parent=parent))
org('city','Nyírbátor Város Önkormányzata','municipality','institutions')
org('office','Nyírbátori Polgármesteri Hivatal','budgetary_body','institutions','city')
for i,n,p in [('authority','Hatósági Iroda','office'),('social_admin','Szociális Csoport','authority'),('municipal_office','Önkormányzati Iroda','office'),('cabinet','Kabinet','municipal_office'),('tax','Adó csoport','municipal_office'),('finance','Költségvetési csoport','municipal_office'),('city_management','Városgazdálkodási Osztály','office'),('development','Városfejlesztési csoport','city_management'),('asset_admin','Városüzemeltetési és vagyongazdálkodási csoport','city_management')]:org(i,n,'office_unit','org',p)
for i,n,k in [('social','Nyírbátor Város Szociális Szolgálata','budgetary_body'),('culture','Nyírbátori Művelődési Központ és Könyvtár','budgetary_body'),('kindergarten','Nyírbátori Kerekerdő Óvoda','budgetary_body'),('maintenance','Nyírbátori Vagyonkezelő és Szolgáltató Intézmény','budgetary_body'),('vfm','Nyírbátori Városfejlesztő és Működtető Kft.','company'),('tourism','Nyírbátori Sport- és Turisztikai Nonprofit Kft.','company')]:org(i,n,k,'institutions','city' if k=='budgetary_body' else None)
# Functional demo center is not claimed to be an official organizational unit.
fac=[]
for i,n,a in [('incubator','Nyírbátori Inkubátorház és Szolgáltató Központ','Ipari Park utca 8.'),('community','Multifunkciós Közösségi tér','Édesanyák útja 7.'),('market','Városi Piac','Váci utca 11.'),('sports','Városi Sporttelep','Sport utca 4–6.'),('depot','Városüzemeltetési telep','József Attila utca 25.')]:fac.append(dict(id=i,name=n,address='4300 Nyírbátor, '+a,operator='maintenance',source='assets'))
for i,n in [('bath','Sárkány Wellness és Gyógyfürdő'),('camp','Sárkány Apartman és Kemping'),('visitor','Látogatói Központ'),('local_shop','Helyi Termékek Boltja')]:fac.append(dict(id=i,name=n,address=None,operator='tourism',source='tourism'))
for i,n,a,o in [('office_site','Polgármesteri Hivatal','Szabadság tér 7.','office'),('social_site','Szociális Szolgálat székhely','Vár utca 1.','social'),('culture_site','Művelődési Központ és Könyvtár','Szabadság tér 24.','culture'),('kindergarten_site','Kerekerdő Óvoda székhely','Iskola utca 5.','kindergarten')]:fac.append(dict(id=i,name=n,address='4300 Nyírbátor, '+a,operator=o,source='institutions'))
metrics=[]
def metric(id,value,unit,period,source,page=None,approx=False):metrics.append(dict(id=id,value=value,unit=unit,period=period,source=source,page=page,approximate=approx))
for y,vals in [(2024,[5512092,2934501,31689]),(2025,[9283712,5718733,1203850])]:
 for cat,v in zip(['housing','incubator','nonresidential'],vals):metric(f'arrears_{y}_{cat}',v,'HUF',f'{y}-12-31','report',40 if y==2024 else 41)
 metric(f'arrears_{y}_total',sum(vals),'HUF',f'{y}-12-31','report',40 if y==2024 else 41)
metric('waste_removal',7000000,'HUF','2025','report',38,True)
metric('payment_notices',250,'count','2025','report',40,True)
for i,v in [('electrical_safety',5),('touch_protection',1),('lightning_protection',3)]:metric(i,v,'count','2025','report',40)
for i,v in [('budget_revenue',8986657539),('budget_expense',11013133513),('financing_revenue',2536014284),('financing_expense',509538310),('total_revenue',11522671823),('total_expense',11522671823)]:metric(i,v,'HUF','2026-11-05 amendment','budget_amendment',1)
process=[]
def proc(i,name,owner,source,page,needs):process.append(dict(id=i,name=name,owner=owner,source=source,page=page,activation='review_only',missing=needs))
proc('weekly_meters','Heti közüzemi leolvasás','maintenance','report',39,['meter_inventory','historical_readings','tariffs'])
proc('utility_invoices','Közüzemi számlaegyeztetés','maintenance','report',39,['invoices','readings','tariffs'])
proc('obligations','Szerződés- és felülvizsgálati határidők','maintenance','report',40,['contracts','certificates','approved_due_dates'])
proc('arrears','Bérleti befizetések egyeztetése','maintenance','report',40,['ledger_export','payment_export','access_policy'])
proc('waste','Illegális hulladék felszámolása','maintenance','report',38,['case_log','job_costs','jurisdiction'])
proc('shared_maintenance','Intézményközi karbantartás és szállítás','maintenance','report',33,['staff_skills','availability','sharing_approval'])
proc('public_intake','Lakossági bejelentés','maintenance','intake',None,['approved_import','routing_policy'])
proc('tourism_operations','Fürdő és kemping üzemeltetése','tourism','tourism',None,['work_orders','security_contract','approved_data_access'])
proc('fleet','Üzemanyagelszámolás','maintenance','report',39,['vehicle_register','fuel_records'])
proc('winter','Téli síkosságmentesítés','maintenance','report',28,['current_contract','shift_roster','approved_road_priority'])
proc('green','Zöldfelület-kezelés','maintenance','report',33,['service_zones','contract','asset_availability'])
proc('finance_link','Vagyonkezelő gazdasági feladatainak hivatali ellátása','office','assets',None,['approved_finance_workflow','access_policy'])
proc('dispatch_coordination','Diszpécser és közbiztonsági koordináció (SZMSZ-tervezet)','office','szmsz_draft',15,['current_adopted_szmsz','approved_dispatch_policy','data_minimization'])
proc('office_services','Hivatali ellátás és portaszolgálat (SZMSZ-tervezet)','office','szmsz_draft',15,['current_adopted_szmsz','approved_security_policy'])
profile=dict(city='Nyírbátor',version='0.15',research_date='2026-12-05',sources=S,organizations=orgs,facilities=fac,metrics=metrics,processes=process,notes=['A közzétett lista nem teljes vagyonkataszter.','Az SZMSZ előterjesztés tervezet, nem igazolt hatályos jogkör. A két kapcsolódó folyamat csak felülvizsgálati jelölt.','A sporttelep telephelyi felsorolása nem jelenti valamennyi sporttevékenység irányítását.','A 2026. novemberi rendelet előirányzat, nem szabad pénz vagy teljesítés.','A források eltérő időpontúak; a jogi és operatív jogosultság nem következik a nyilvános szervezeti ábrából.'])
Path('nyirbator_public.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2)+'\n')
