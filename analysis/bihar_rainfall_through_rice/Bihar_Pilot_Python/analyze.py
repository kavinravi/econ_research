"""Reproduce reported estimates and sensitivity checks, then save tables."""
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
D = pd.read_csv(HERE/'bihar_rice_rain_phonepe.csv')
assert D.shape[0] == 228 and not D.duplicated(['district_key','harvest_year']).any()
OUT = HERE/'results'
OUT.mkdir(exist_ok=True)
windows = {'Jun-Sep': 'chirps_jun_sep_z', 'Jul-Sep': 'chirps_jul_sep_z'}
outcomes = ['rice_production_tonnes', 'rice_yield_kg_ha', 'rice_area_ha']
def adjust(v, data=D, year=True):
    assert data.groupby('district_key').size().nunique() == 1
    assert data.groupby('harvest_year').size().nunique() == 1
    v = pd.Series(v, index=data.index)
    out = v - v.groupby(data.district_key).transform('mean')
    return out - v.groupby(data.harvest_year).transform('mean') + v.mean() if year else out

def corr(x,y,d=D,adjustment='district_year'):
    if adjustment=='raw':
        return float(np.corrcoef(x,y)[0,1])
    return float(np.corrcoef(adjust(x,d,adjustment=='district_year'),
                             adjust(y,d,adjustment=='district_year'))[0,1])

group_results=[]
cont_results=[]
leave_out=[]
for name,k in windows.items():
    z=D[k]
    flags={'dry': z.lt(-1), 'wet': z.gt(1)}
    counts={g:int(v.sum()) for g,v in flags.items()}
    counts['normal']=len(z)-sum(counts.values())
    for o in outcomes:
        log=np.log(D[o])
        for mode in ('raw','district','district_year'):
            cont_results.append({'window':name,'outcome':o,'adjustment':mode,'pearson_r':corr(z,log,adjustment=mode)})
        for year in sorted(D.harvest_year.unique()):
            sub=D[D.harvest_year!=year]
            leave_out.append({'window':name,'outcome':o,'omitted_year':year,
                              'pearson_r':corr(sub[k],np.log(sub[o]),sub)})
        for mode in ('district','district_year'):
            two=mode=='district_year'
            X=np.column_stack([adjust(v.astype(float),year=two) for v in flags.values()])
            beta=np.linalg.lstsq(X,adjust(log,year=two),rcond=None)[0]
            for g,b in zip(flags,beta):
                group_results.append({'window':name,'outcome':o,'adjustment':mode,'group':g,
                   'group_n':counts[g],'normal_n':counts['normal'],'log_coef':b,'pct_vs_normal':100*np.expm1(b)})
payment_results=[]
for o in outcomes[:2]:
    for q in ('phonepe_q3','phonepe_q4','phonepe_next_q1'):
        for mode in ('raw','district','district_year'):
            payment_results.append({'crop_outcome':o,'quarter':q,'adjustment':mode,
                'pearson_r_log_log':corr(np.log(D[o]),np.log(D[q]),adjustment=mode)})
raw_levels=[{'quarter':q,'pearson_r_levels':corr(D.rice_production_tonnes,D[q],adjustment='raw')}
            for q in ('phonepe_q3','phonepe_q4','phonepe_next_q1')]
payment_sensitivity=[]
for o in outcomes[:2]:
    for q in ('phonepe_q3','phonepe_q4','phonepe_next_q1'):
        for year in sorted(D.harvest_year.unique()):
            sub=D[D.harvest_year!=year]
            payment_sensitivity.append({'crop_outcome':o,'quarter':q,'omitted_year':year,
                'pearson_r_log_log':corr(np.log(sub[o]),np.log(sub[q]),sub)})
growth_results=[{'quarter':q,'pearson_r_adjusted':corr(np.log(D.rice_production_tonnes),
                  np.log(D[q])-np.log(D.phonepe_q3))} for q in ('phonepe_q4','phonepe_next_q1')]
S=D.dropna(subset=['imd_jul_sep_z_2018_2024'])
imd_results=[{'outcome':o,'n':len(S),'imd_r':corr(S.imd_jul_sep_z_2018_2024,np.log(S[o]),S),
              'chirps_same_rows_r':corr(S.chirps_jul_sep_z,np.log(S[o]),S)} for o in outcomes]
for name,rows in [('rainfall_groups',group_results),('continuous_rainfall',cont_results),
                  ('rainfall_leave_one_year_out',leave_out),('rice_phonepe',payment_results),
                  ('rice_phonepe_raw_levels',raw_levels),('rice_phonepe_leave_one_year_out',payment_sensitivity),
                  ('rice_phonepe_growth_from_q3',growth_results),('imd_sensitivity',imd_results)]:
    pd.DataFrame(rows).to_csv(OUT/f'{name}.csv',index=False)
G=pd.DataFrame(group_results)
P=pd.DataFrame(payment_results)
np.testing.assert_allclose(G.query("outcome=='rice_production_tonnes' and adjustment=='district_year'").pct_vs_normal,
                           [-10.4628,9.41715,1.20517,1.47679],atol=0.0001)
np.testing.assert_allclose(P.query("crop_outcome=='rice_production_tonnes' and quarter=='phonepe_q4'").pearson_r_log_log.iloc[[0,2]],
                           [0.329161,-0.044993],atol=0.000001)
print('Wrote 8 result tables. Headline results verified.')
