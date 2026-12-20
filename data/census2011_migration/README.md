# Census 2011 migration and working-age sex ratios, by district

District measures of how many migrants a district hosts, and proxies for how many workers it sends
away, for the 640 districts of the 2011 Census. Rebuild with `analysis/fetch_census2011_migration.py`
(network) and then `analysis/prepare_census2011_migration.py`.

## Sources

All workbooks are Wayback Machine captures of the originals on censusindia.gov.in (the census site
refuses connections from this network). `sources_rows.csv` lists every file with its capture address
and checksum.

| Table | Content | Workbooks held |
|---|---|---|
| D-2 | Migrants by place of last residence, sex and duration of residence | India and 30 of 35 states and UTs (586 districts) |
| D-3 | Migrants by place of last residence, duration of residence and reason for migration | 25 of 35 states and UTs (359 districts) |
| C-14 | Population in five-year age groups by residence and sex | India and 29 of 35 states and UTs (584 districts) |
| Primary Census Abstract | Population and children aged 0-6 by sex and residence | all 640 districts, already in `data/census2011_districts/raw/` |
| Economic Survey 2016-17, chapter 12 "India on the Move and Churning", Appendix I Table 1 | Districts with extreme cohort-based net migration scores, 2001-11 | PDF from indiabudget.gov.in |

## Definitions

- A **migrant** is a person whose place of last residence is not the place where the census counted
  them. Every count belongs to the district of enumeration, so these are measures of **hosting**.
  Counts cover rural and urban parts of the district together.
- **Duration** is the number of years lived in the place of enumeration. `all` includes people who
  did not state a duration, so `all` is larger than `0_9y` plus `10y_plus`.
- **Reason** is the reason given for the move. `work` is "work/employment"; `business` is separate.
  Most female migrants give marriage as the reason, so the male columns are the cleaner measure of
  labour migration. Dependants who "moved with household" are not in the work or business columns.
- **Origin**: `same_district` (elsewhere in the district of enumeration), `other_district` (another
  district of the same state), `other_state` (another state or UT of India), `abroad`.

## Files

### `district.csv`, one row per 2011 district (640)

- Keys: `census2011_code` (1-640), `state` (present-day state in Pulse spelling),
  `census2011_state_code`, `census2011_state`, `census2011_district`.
- Population, from the abstract, for all 640 districts: `pop_p_total`, then
  `pop_{m,f}_{total,rural,urban}` for all ages and `age0_6_{m,f}_{total,rural,urban}`.
- Working ages, from C-14: `age15_59_{m,f}_{total,rural,urban}` and
  `age20_39_{m,f}_{total,rural,urban}`. Empty where `has_c14` is 0. Women per 1,000 men at ages
  20-39 is `1000 * age20_39_f_total / age20_39_m_total`.
- Migrants of all reasons, from D-2: `mig_{origin}_{p,m}_{band}` with origin `any`,
  `other_district` or `other_state`; `p` persons, `m` males; band `all`, `lt1y`, `1_4y`, `5_9y`,
  `0_9y` or `10y_plus`. Empty where `has_d2` is 0.
- Migrants by reason, from D-3: `work_{origin}_{p,m}_{band}` and `business_{origin}_{p,m}_{band}`
  with origin `other_district` or `other_state`. Empty where `has_d3` is 0.
- `has_d2`, `has_d3`, `has_c14`: 1 where the state's workbook of that table is held. All three are
  1 for 357 districts.
- `survey_high_in_migration`, `survey_high_out_migration`: 1 for districts the Economic Survey lists
  with a cohort-based migration score above 15 per cent (31 districts) or below minus 15 per cent
  (73 districts) for 2001-11.

### `district_origin_state.csv`, one row per district and state of last residence

Each district's migrants from every other state or UT (`last_state_code` 1-35) and from outside
India (`last_state_code` 0): `mig_`, `work_` and `business_` counts for persons and males, bands
`all` and `0_9y`. Covers the 586 districts with D-2; `work_` and `business_` are empty for districts
without D-3. This is the closest the census comes to origin: it names the origin state of each
district's migrants, never the origin district.

### `state_matrix.csv`, one row per state of enumeration and state of last residence

The same twelve counts for whole states. The `mig_` columns come from the India workbook of D-2 and
cover all 35 states of enumeration (54,264,749 inter-state migrants in all). The `work_` and
`business_` columns are filled only for the 25 states of enumeration with D-3. Summing a
`last_state_code` over states of enumeration gives the people who left that state for the rest of
India; for work and business that sum leaves out the ten destination states without D-3.

### `district_age.csv`, one row per district and C-14 age group

Males and females by residence for every five-year age group, for other cohort measures. Covers the
584 districts with C-14.

### `district_crosswalk.csv`

The Census 2011 to PhonePe Pulse links made for `data/census2011_districts/`, copied unchanged:
one row per Pulse district label with its parent 2011 district (785 Pulse rows, 638 of the 640
census districts; New Delhi and Central are the parent of no Pulse label).

## Checks run by the prepare script

Every check below is an assertion and passes on the workbooks held.

- D-2, each of the 30 state workbooks: the districts add up to the state row for every origin, sex
  and duration; the state row equals that state's block in the India workbook; the duration bands
  add up to the total; persons equal males plus females; in every district the 35 states of last
  residence add up to "other states". In the India workbook the 35 states add up to the India row.
- D-3, each of the 25 state workbooks: the districts add up to the state row; the seven reasons add
  up to all migrants; the all-reason counts equal D-2 in every duration band (15,360 rows compared,
  no differences). There is no India workbook of D-3 to compare the state rows with.
- C-14, each of the 29 state workbooks: the districts add up to the state row; the state row equals
  the India workbook; the age groups add up to all ages; population by sex and residence equals the
  Primary Census Abstract in all 584 districts. In the India workbook the 35 states add up to India.

## Gaps

Workbooks not held, by table. Districts of these states keep empty cells for that table.

| Table | Not held | Districts | Why |
|---|---|---|---|
| D-2 | Lakshadweep (31), Kerala (32), Tamil Nadu (33), Puducherry (34), Andaman & Nicobar Islands (35) | 54 | download stopped before reaching them; the archive lists captures |
| D-3 | India (00), Rajasthan (08), Uttar Pradesh (09), Bihar (10), Madhya Pradesh (23), Maharashtra (27) | 227 | the Wayback Machine has no capture of these workbooks |
| D-3 | Lakshadweep (31), Kerala (32), Tamil Nadu (33), Puducherry (34), Andaman & Nicobar Islands (35) | 54 | download stopped before reaching them; the archive lists captures |
| C-14 | Goa (30), Lakshadweep (31), Kerala (32), Tamil Nadu (33), Puducherry (34), Andaman & Nicobar Islands (35) | 56 | download stopped before reaching them; the archive lists captures |
| D-5 | every workbook | all | the Wayback Machine has no capture; the table is not used |

Running `fetch_census2011_migration.py` again tries every workbook that is not held and keeps the
rest; `prepare_census2011_migration.py` then fills the columns for whatever arrived.

Two files in `raw/` (the D-3 workbook for Dadra & Nagar Haveli and the Economic Survey PDF) were
fetched by hand from the addresses the fetch script uses and added to `sources_rows.csv`.

## Caveats

- **No origin districts.** The census does not tabulate out-migrants by the district they left.
  What stands in for sending: women per 1,000 men at working ages (men who leave raise it), with
  the 0-6 ratio as the baseline for son preference; the origin state of each hosting district's
  migrants; and the Economic Survey flags.
- **The Economic Survey published a list, not a table.** Only districts beyond plus or minus 15 per
  cent are named, with no scores. The survey worked on 2001 districts in the major states and UTs
  and left out Kerala; a flag is given to the 2011 district of the same name, and to all nine
  districts of Delhi, which the survey treats as one unit.
- **Seasonal workers are mostly missing.** The census counts people where they usually live, so a
  worker away for a few months is counted at home and is not a migrant at the destination.
- **A stock from 2011.** Migrants are everyone living in the district who last lived elsewhere,
  whenever they came; the `0_9y` band (arrived 2001-2011) is the nearest to a flow.
- **2011 boundaries.** Telangana is inside Andhra Pradesh and Ladakh inside Jammu & Kashmir in the
  census columns; `state` gives the present-day state. A Pulse district carved from a 2011 district
  inherits its parent's values through the crosswalk.
