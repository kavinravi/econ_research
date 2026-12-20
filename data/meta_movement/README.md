# How far people move from home each day, by district (Meta Movement Distribution)

**Only three months exist.** Meta began this series in December 2022, but since March 2026 its download page keeps roughly the last 90 days and deletes the rest. On 19 December 2026 the page held 1 September to 1 December 2026, and that is all this folder has. Pulse ends at 2026 Q3, so the overlap today is September 2026 alone. Nothing here covers 2023, 2024 or 2025. The folder is still worth keeping current: every run of the fetch script adds the newest files, and a file missed is a file lost.

- **Source.** [Movement Distribution](https://data.humdata.org/dataset/movement-distribution), Data for Good at Meta, on the Humanitarian Data Exchange (HDX); described at [ai.meta.com](https://ai.meta.com/ai-for-good/datasets/movement-distribution-maps/) and in Meta's readme (`raw/movement-distribution-readme-data-for-good-at-meta.pdf`, dated 13 December 2022). Retrieved 19 December 2026 by `analysis/fetch_meta_movement.py`, without a login or key.
- **Licence.** Creative Commons Attribution (CC BY), as stated on the HDX page. Credit "Data for Good at Meta".
- **What it measures.** The sample is people who use the Facebook mobile app with Location Services switched on. Each person gets a home: the map tile where their phone usually is between 8 pm and 6 am. Each day Meta draws one location reading per person at random, from any hour, and measures its distance from home. For every region and day it publishes the share of the region's residents whose reading was: in the home tile (`share_0km`), away but under 10 km (`share_0_10km`), 10 to under 100 km (`share_10_100km`), 100 km or more (`share_100km_plus`). It is a share of people, not a count of trips, and the number of people behind a share is not published.
- **Regions.** India is reported for 644 districts as drawn in GADM version 3.6 (level 2), roughly the districts of 2014. Every identifier and name in the files matches GADM 3.6 exactly. GADM 3.6 has 666 Indian districts; the 22 missing are all of Jammu and Kashmir including Leh and Kargil. The HDX page says data are not available "for sensitive geographies" and names none.
- **Coverage.** 92 days, 1 September to 1 December 2026, all 644 regions on every day, no gaps. `district_month.csv` has September, October and November complete and December with one day. `district_quarter.csv` has 2026 Q3 with 30 of 92 days (September only) and 2026 Q4 with 62 of 92. Use `days` against `days_in_month` or `days_in_quarter` before using a row.
- **How current.** HDX lists the update frequency as every two weeks. In practice each half-month file appears one to four weeks after its last day (the file ending 1 December was posted on 9 December; the file ending 16 October on 12 November). Each file overlaps the next by one day; the copies are identical and are counted once.
- **Where the history went.** The HDX page says: "Effective March 2026, the Movement Distribution Maps Dataset is being updated. Polygon changes mean some previously available areas may no longer be included. [...] The dataset will also now update biweekly, retaining up to 90 days of data." Monthly files from December 2022 to February 2026 used to be on the page. Their links now return "not found" (checked for the February 2026 file), the Internet Archive lists the links but holds no copy of any file, and searches found no mirror. Meta's own page points only to HDX.

## Files

| File | Rows | What a row is |
|---|---|---|
| `district_month.csv` | 2,576 | a GADM region in a month: mean daily share in each of the four categories, `days` with data, `days_in_month` |
| `district_quarter.csv` | 1,288 | the same for a calendar quarter, with `days_in_quarter` |
| `district_crosswalk.csv` | 790 | a Pulse district and the GADM region that stands for it |
| `raw/india_<first day>_<last day>_<id>.csv.gz` | 6 files, 247,296 rows | Meta's India rows unchanged: region, day, category, share |
| `raw/extracts.csv` | 6 | each extract and the global file it was cut from (size, sha256, date posted) |
| `sources_rows.csv` | 7 | the raw files in the format of `data/sources.csv` |

In the month and quarter tables `state` is the Pulse spelling of the region's state and `pulse_districts` lists the Pulse districts the region stands for, separated by `; `. To attach shares to Pulse districts, join `district_crosswalk.csv` to these tables on `gadm_id`. Pulse districts that share a region then carry identical values, so collapse to `gadm_id` or cluster on it.

The global files (160 to 200 MB each, 1.07 GB for the six) are not stored. Neither is the GADM shapefile, because GADM's licence allows non-commercial use but not passing its files on; the fetch script downloads it again from [gadm.org's server](https://geodata.ucdavis.edu/gadm/gadm3.6/shp/gadm36_IND_shp.zip) (17,520,295 bytes, sha256 `cdc1a30635b01595642666ad3b4cff58bdf1b7ca08e39c3eba1d00f636914154`).

## Matching regions to Pulse districts

Of the 790 Pulse districts, 788 are given a GADM region and 766 are given one that has data.

- **By name within the state: 664.** 560 exact, 56 through a known old name or spelling (Allahabad for Prayagraj, Gurgaon for Gurugram), 48 close spellings that were each read and accepted (Ahmadabad, Darjiling, Hardwar).
- **By map overlap: 121.** A district that GADM does not know, almost always one created after 2014, takes the region that holds most of its area. For 115 of them that region holds over 80% of the district. The other six were cut from more than one old district: Kra Daadi, Majuli, Saitual, Jayashankar Bhupalpally, Siddipet and Vikarabad (55% to 79%).
- **Delhi.** GADM 3.6 draws the whole of Delhi as one region, which it names "West". All 14 Pulse districts of Delhi point to it, including the three that have no polygon in this repository (Central North, Old Delhi, Outer North).
- **No region: 2.** Mirpur and Muzaffarabad (Pakistan-administered Kashmir).
- **A region but no data: 22.** The 20 other Pulse districts of Jammu and Kashmir, and Kargil and Leh in Ladakh.
- **GADM regions left without a Pulse district: none.**

Because the regions are older than Pulse's districts, 204 Pulse districts share their region with at least one other: 562 regions stand for one Pulse district, 62 for two, 13 for three, 3 for four, 3 for five, and Delhi's for 14.

`area_share` in the crosswalk is the part of the Pulse district's present-day polygon that lies inside its region. It is below 0.8 for 61 districts, mostly name matches whose borders have moved since 2014 (Namsai 0.32, Gir Somnath 0.45, Hyderabad 0.54). For very small or coastal territories (Mahe, Yanam, Puducherry, Diu, Lakshadweep) a low value only reflects two maps drawn at different detail.

## Caveats

- **Who is counted.** Only Facebook app users who share their location. The mix of such users differs across districts and changes over time as people join, leave or change phone settings, and Meta publishes no user counts with which to check. A change in a share can be a change in who is counted.
- **Small regions are dropped.** A region appears on a day only if its user count, after random noise is added, exceeds 10. All 644 Indian regions cleared that bar on all 92 days, but this cannot be assumed of future files.
- **Noise.** Meta adds random noise to protect privacy. It makes 1.2% of daily `100 km or more` values slightly negative, and the four shares of a region-day sum to between 0.98 and 1.02. Nothing was clipped or rescaled; means over a month are little affected.
- **Narrow range.** Across regions the October means run from 0.33 to 0.44 for staying in the home tile and from 0.00 to 0.04 for 100 km or more.
- **Days are Pacific Time days.** A "day" runs from about 1 pm Indian time to 1 pm the next day. Months and quarters are built from those days as labelled.
- **Not comparable with earlier files.** Meta changed its polygons in March 2026 and warned of gaps that month. If older files are ever obtained, check the regions before joining them to these.
- **Meta's readme is partly out of date.** It says the files are updated daily and that `country` is a two-letter code; the files now come twice a month and use three-letter codes.

## Rebuilding

```
.venv/bin/python -I analysis/fetch_meta_movement.py      # adds new files; never removes old extracts
.venv/bin/python -I analysis/prepare_meta_movement.py    # rebuilds the three tables from raw/
```

Both take the cache folder for the large downloads as an option (`--cache`, `--gadm`); it defaults to `.cache_raw/meta_movement/`. Once HDX deletes a global file, its extract in `raw/` cannot be rebuilt, so `raw/` must be kept. Run the fetch at least every two months.

## Other sources checked for district mobility after 2022

- **Meta Movement Range Maps** (HDX): the predecessor. Ends 24 May 2022.
- **Other Meta datasets on HDX:** none measures movement after 2022.
- **IHMCL monthly FASTag reports** ([ihmcl.co.in/etc-transaction-reports](https://ihmcl.co.in/etc-transaction-reports/)): "VC Wise Monthly ETC FASTag Report", monthly, 2022 to November 2026, as PDF (Excel from April 2026; yearly zip files for 2022 to 2024). Search excerpts of these files show one row per toll plaza (code, name, state) with transaction count and amount by vehicle class; the files themselves were not opened. No login. No reuse licence is stated ("All Rights Reserved", with a disclaimer that figures may be revised). Counts vehicles on tolled highways, and plazas would have to be placed in districts. Not downloaded.
- **ISB "High-Resolution Datasets" hub:** nothing on movement of people, and access is by request form.
