import csv,math,statistics as st,collections as co,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
INPUTS=HERE/'inputs'
ag=[]
with (INPUTS/'kharif_rice_bihar.csv').open() as f:
 for x in csv.DictReader(f):
  ag.append([int(x['harvest_year']),x['source_district'],int(x['rice_area_ha']),int(x['rice_production_tonnes']),int(x['rice_yield_kg_ha'])])
canon=lambda s:re.sub('[^a-z]','',s.lower().replace(' district',''))
aliases={'rohats':'rohtas','echamparan':'purbichamparan','wchamparan':'pashchimchamparan','kaimurbhabua':'kaimur','purnia':'purnea','sheikpura':'sheikhpura'}
key=lambda s:aliases.get(canon(s),canon(s))
p=INPUTS/'phonepe_bihar.csv'
pp={}; ids={}
for x in csv.DictReader(p.open()):
 if x['state']=='bihar':
  k=key(x['district']); y=int(x['year']); q=int(x['quarter'])
  assert (k,y,q) not in pp
  pp[k,y,q]=int(float(x['results']))
  if x['viirs_census_district_id']: ids[k]=int(float(x['viirs_census_district_id']))
assert len(ids)==38
p=INPUTS/'chirps_bihar.csv'
rain=co.defaultdict(dict); lgd={}
for x in csv.DictReader(p.open()):
 ident=int(x['id'])
 if not 188<=ident<=224 and key(x['label'])!='arwal': continue
 k=key(x['label']); assert k in ids
 assert lgd.setdefault(k,ident)==ident
 y,m=map(int,x['date'].split('-')[:2])
 if m in (6,7,8,9) and x['mm'] and float(x['coverage'])>=0.95: rain[k,y][m]=float(x['mm'])
assert set(ids)==set(lgd)
assert len(set(lgd.values()))==38
imd={}
p=INPUTS/'imd_bihar.csv'
imap={v:k for k,v in ids.items()}
for x in csv.DictReader(open(p)):
 if x['census_2011_state_code']=='10' and x['quarter']=='3' and x['days_in_quarter']==x['days_observed']:
  k=imap[int(x['census_2011_district_code'])]; y=int(x['year'])
  assert (k,y) not in imd
  imd[k,y]=float(x['rainfall_mm'])
def total(k,y,months):
 d=rain[k,y]
 return sum(d[m] for m in months) if all(m in d for m in months) else None
def zscore(k,y,months):
 val=total(k,y,months); bas=[v for j in range(1991,2021) if (v:=total(k,j,months)) is not None]
 assert len(bas)==30 and val is not None
 return (val-st.mean(bas))/st.stdev(bas)
panel=[]
for y,name,ha,t,kg in ag:
 k=key(name); assert k in ids
 assert t>0 and ha>0 and abs(1000*t/ha-kg)<2,(name,y,ha,t,kg)
 z=zscore(k,y,(6,7,8,9)); zs=zscore(k,y,(7,8,9))
 ib=[imd[k,j] for j in range(2018,2025) if (k,j) in imd]
 iz=(imd[k,y]-st.mean(ib))/st.stdev(ib) if (k,y) in imd and len(ib)==7 else None
 n=[pp[k,y,3],pp[k,y,4],pp[k,y+1,1]]
 panel.append(dict(year=y,district=k,census_code=ids[k],lgd_code=lgd[k],area=ha,production=t,yield_kg_ha=kg,rain_jjas=total(k,y,(6,7,8,9)),z=z,z_jas=zs,imd_z_jas_short=iz,q3=n[0],q4=n[1],next_q1=n[2],p=math.log(t),larea=math.log(ha),ly=math.log(kg),lq3=math.log(n[0]),lq4=math.log(n[1]),lq1=math.log(n[2])))
assert len({(r['district'],r['year']) for r in panel})==228

fields=dict(district='district_key',census_code='census_2011_district_code',lgd_code='lgd_district_code',year='harvest_year',area='rice_area_ha',production='rice_production_tonnes',yield_kg_ha='rice_yield_kg_ha',rain_jjas='chirps_jun_sep_mm',z='chirps_jun_sep_z',z_jas='chirps_jul_sep_z',rain_group='jun_sep_group',imd_z_jas_short='imd_jul_sep_z_2018_2024',q3='phonepe_q3',q4='phonepe_q4',next_q1='phonepe_next_q1')
with (HERE/'bihar_rice_rain_phonepe.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fields.values(),lineterminator='\n')
 w.writeheader()
 for r in sorted(panel,key=lambda r:(r['year'],r['district'])):
  r['rain_group']='dry' if r['z'] < -1 else 'wet' if r['z'] > 1 else 'normal'
  w.writerow({out:r[k] for k,out in fields.items()})
print(f"Wrote {len(panel)} matched district-years.")
