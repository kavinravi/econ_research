from pathlib import Path
import pandas as pd, numpy as np
out=Path(__file__).resolve().parent
root=out.parents[1]/'data/crop_mechanism/raw'
panel=pd.read_csv(root/'district_quarter_panel.csv.gz').query('main_sample == True')
cross=pd.read_excel(root/'PhonePe and Kharif Rice.xlsx',sheet_name='District matches').iloc[:,[0,1,5,6,9]]
cross.columns=['state','name','State','District','rural']
cross=cross[cross.rural].dropna()
data=pd.read_csv(root/'apy_district.csv.gz',usecols=['State','District','Crop Year Code','Crop','Season','Metric','Value']).rename(columns={'Crop Year Code':'year'})
data=data[(data.Metric=='Production') & (data.year>=2018)]
data=data[~data.Crop.isin(['Total Oil Seeds','Total Pulses','Small Millets','Cereals','Total Food Grains','Shree Anna /Nutri Cereals','Nutri/Coarse Cereals','Other Pulses','Jute & Mesta'])]
keys=['state','name','year']
d=data.merge(cross,on=['State','District'],validate='m:1').merge(panel.loc[panel.quarter==3,keys+['id','dry_tail','wet_tail']],on=keys,validate='m:1')
assert not d.duplicated(['Season','Crop','year','id']).any()
assert len(d.query("Season=='Kharif' and Crop=='Rice' and Value>0"))==1413
rng=np.random.default_rng(812)
# Restricted score sign-flips by state. Global sign reversal is redundant.
def score(x,y,s):
    v=np.bincount(s,weights=x*y)
    v=v[abs(v)>1e-10]
    k=len(v)
    if k<2:return 1.,k
    if k<=14:
        signs=1-2*((np.arange(2**(k-1))[:,None]>>np.arange(k))%2)
        p=np.mean(abs((signs*v).sum(1))>=abs(v.sum())-1e-10)
    else:
        signs=rng.choice([-1.,1.],size=(19999,k))
        p=(1+np.sum(abs((signs*v).sum(1))>=abs(v.sum())-1e-10))/20000
    return p,k
def resid(y,x):
    return y-x@np.linalg.lstsq(x,y,rcond=None)[0]
def run(g,mode):
    g=g.dropna(subset=['Value','dry_tail','wet_tail','z','ln_count','ln_value'])
    if mode=='positive':g=g[g.Value>0]
    n=len(g)
    base=dict(n=n,districts=g.id.nunique(),states=g.state.nunique(),dry=int(g.dry_tail.sum()))
    def skip(reason):return [dict(**base,status=reason,outcome=o) for o in ['count','value']]
    if not n or not base['dry']:return skip('no dry observations or no usable production')
    x=g[['dry_tail','wet_tail','z','Value','ln_count','ln_value']].to_numpy(float, copy=True)
    x[:,3]=np.log(x[:,3]) if mode=='positive' else np.log1p(x[:,3]*100000)
    s=pd.factorize(g.state)[0]
    groups=[pd.factorize(g.id)[0],pd.factorize(pd.MultiIndex.from_frame(g[['state','year']]))[0]]
    for _ in range(1000):
        old=x.copy()
        for a in groups:
            b=np.zeros((a.max()+1,6))
            np.add.at(b,a,x)
            x-=(b/np.bincount(a)[:,None])[a]
        if abs(x-old).max()<1e-11:break
    else:raise RuntimeError('projection')
    controls=x[:,1:2] if q==3 and lag==0 else x[:,1:3]
    t=resid(x[:,0],controls); m=resid(x[:,3],controls)
    if t@t<1e-9:return skip('no independent deficit variation')
    alpha=t@m/(t@t)
    u=m-alpha*t
    if u@u<1e-9:return skip('no independent production variation')
    pa,ka=score(t,m,s)
    rows=[]
    for col,o in [(4,'count'),(5,'value')]:
        y=resid(x[:,col],controls)
        total=t@y/(t@t)
        beta=u@y/(u@u)
        pb,kb=score(u,y-total*t,s)
        pt,_=score(t,y,s)
        direct=total-alpha*beta
        assert np.isclose(direct,np.linalg.lstsq(np.column_stack([t,m]),y,rcond=None)[0][0])
        ok=n>=100 and base['dry']>=10 and min(ka,kb)>=6
        rows.append(dict(**base,status='tested' if ok else 'sparse',outcome=o,states_a=ka,states_b=kb,a=alpha,p_a=pa,b=beta,p_b=pb,total=total,p_total=pt,direct=direct,indirect=alpha*beta,p_joint=max(pa,pb),expected_direction=alpha<0 and beta>0))
    return rows
rows=[]
for season,q,lag in [('Kharif',4,0),('Rabi',2,1),('Summer',3,1),('Total',3,1),('Kharif',1,1),('Kharif',3,0)]:
    pay=panel.loc[panel.quarter==q,['id','year','z','ln_count','ln_value']].copy()
    pay.year-=lag
    frame=d[d.Season==season].merge(pay,on=['id','year'],validate='m:1',how='left')
    for crop,g in frame.groupby('Crop'):
        for mode in ['positive','include_zeros']:
            for row in run(g,mode):
                rows.append(dict(season=season,crop=crop,payment=f'Q{q}+{lag}',sample=mode,**row))
r=pd.DataFrame(rows)
r['family']=np.where(r.payment=='Q1+1','later_', np.where(r.payment=='Q3+0','same_', 'main_'))+r['sample'].astype(str)
for _,g in r[r.status=='tested'].groupby('family'):
    p=g.p_joint.sort_values()
    r.loc[p.index,'holm_joint']=np.minimum(1,np.maximum.accumulate(p.to_numpy()*np.arange(len(p),0,-1)))
r.to_csv(out/'all_tests.csv',index=False,float_format='%.8g')
main=r[r.family=='main_positive']
main.to_csv(out/'primary.csv',index=False,float_format='%.8g')
print(main.groupby(['season','status']).size(),main.crop.nunique())
for k,g in r.query("status=='tested'").groupby('family'):
    print(k,len(g),g.holm_joint.min(),g.p_joint.min())
    print(g[g.expected_direction==True].nsmallest(3,'p_joint')[['season','crop','outcome','n','dry','a','p_a','b','p_b','indirect','p_joint']].to_string(index=False))

summary=main[main.outcome=="count"].copy()
summary["production_change_pct"]=100*np.expm1(summary.a)
for col in ["total","direct","indirect"]:
    summary[col+"_count_pct"]=100*np.expm1(summary[col])
summary["indirect_value_pct"]=100*np.expm1(main[main.outcome=="value"].indirect.to_numpy())
summary["value_joint_p"]=main[main.outcome=="value"].p_joint.to_numpy()
summary[["season","crop","status","n","dry","production_change_pct","p_a","total_count_pct","direct_count_pct","indirect_count_pct","p_joint","indirect_value_pct","value_joint_p"]].to_csv(out/"summary.csv",index=False,float_format="%.5f")
print(len(summary),sorted(set(main.crop)-set(main[main.status=="tested"].crop)))
