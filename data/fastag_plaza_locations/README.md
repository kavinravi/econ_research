# Places for the FASTag toll plazas that had none

`python3 analysis/fetch_fastag_plaza_locations.py && python3 -I analysis/prepare_fastag_plaza_locations.py` (the second from `analysis/`, about 25 seconds) rebuilds every table here. Nothing under `data/fastag_tolls` is changed. The prepare script reads `data/fastag_tolls/plazas.csv` and `plaza_month.csv`, the district polygons in `data/boundaries`, the two IHMCL files under `raw/ihmcl/` (not in the repository, the fetch script downloads them: two requests) and the two OpenStreetMap files that `fetch_fastag_tolls.py` saved under `data/fastag_tolls/raw/osm/` (also not in the repository).

`data/fastag_tolls/plazas.csv` has 1,345 toll plazas; 569 of them, with 3,247,258,235 transactions (19.7% of all), had no coordinates and no district. This folder gives a place to 433 of the 569, which carry 95.7% of those transactions:

| what was found | plazas | share of the 569's transactions |
|---|---|---|
| a point, high confidence | 186 | 65.5% |
| a point, medium confidence | 27 | 5.2% |
| a point, low confidence | 11 | 2.6% |
| a district but no point, a page read by hand names it (medium) | 2 | 0.8% |
| a district but no point, only the list names it (low) | 207 | 21.7% |
| nothing (`plazas_not_located.csv`) | 136 | 4.3% |

So 224 plazas (73.3% of the transactions) have coordinates. **The 207 low district-only rows should not be used without checking**: see "How good is each grade".

## Sources

- **IHMCL "Plaza Master" workbook.** Indian Highways Management Company Ltd, the company that prints the monthly FASTag reports. Address: https://ihmcl.co.in/wp-content/uploads/2023/03/Plaza-Master-for-IHMCL.xlsx, linked from https://ihmcl.co.in/etc-infrastructure/ ("Currently the program is live on 1200+ toll plazas across the country. Please click here to view the complete list."). 1,233 plazas: plaza code, name, town, state, a latitude,longitude pair, type (852 national, 342 state, 39 ministry), date it went live. The file was last changed on 23 February 2023 and its latest live date is that day. It is IHMCL's own copy of the plaza list of the national electronic toll system; the same list is also published at npci.org.in, which was not used.
- **IHMCL "National Highway (NH) Fee Plazas" list.** Address: https://ihmcl.co.in/wp-content/uploads/2025/09/NH-Fee-Plaza.pdf (found through a web search; no page read here links it). 17 pages, made 12 September 2025, 1,173 plazas: plaza code (missing for the 31 newest rows), name, state, district, highway section, highway number, project unit, regional office. No coordinates.
- **OpenStreetMap**, © OpenStreetMap contributors, Open Database Licence (https://www.openstreetmap.org/copyright): the 4,224 toll booths and the 24,469 named settlements near them that `fetch_fastag_tolls.py` had already saved. Nothing new was fetched from OpenStreetMap (see "Sites not used").
- **Pages read by hand** for 2 plazas, the address in `hand_matches.csv`: goodreturns.in (Kiratpur: the unit and the nearest police station and hospital, at Akrabad) and Onmanorama (Olavanna, datelined Kozhikode).
- **Terms.** Public pages, no login or key. ihmcl.co.in/robots.txt (22 December 2026) allows ordinary automated reading and bars only named "training" crawlers. No open licence is stated; the footer reads "© Copyright 2012 - 2026 | IHMCL Website | All Rights Reserved", so the two files are not copied into the repository (`.gitignore`); `sources_rows.csv` has their address, date, size and SHA-256. The tables here are facts compiled from them: credit IHMCL, and ask IHMCL before redistributing its files.
- **How current.** These are two one-off lists, not a series: the workbook stops at February 2023, the list at September 2025. A plaza that first reports later is in neither: 106 of the 136 plazas not located first appear in October 2025 or later.

## How a plaza is placed (`analysis/prepare_fastag_plaza_locations.py`)

1. The report's name is looked up in the list (same name, or a close spelling under the same project unit) and in the workbook (same name, close spelling, or the list row's plaza code). Names are compared without "toll plaza", highway numbers and km stones, as in `prepare_fastag_tolls.py`.
2. A workbook point is taken if it passes the acceptance rule below. Coordinates the workbook repeats under differently named plazas are not used unless something else points there.
3. If the workbook has no usable point: an OpenStreetMap toll booth or a settlement beside a mapped booth with the plaza's name (the report's spelling or the list's), and only inside the district the list names when the list has the plaza.
4. If there is still no point but the list names one district: a district-only row, without coordinates.
5. `hand_matches.csv` (10 lines, 10 plazas) holds what a person decided: 7 pairings of a report name with a list row spelt differently (Kaichachkoot = Kachkoot, 6 ML = Six ml, Jawr = Jawar ...), 2 districts read from a page, 1 workbook point thrown out (Nagpur Bypass Check: the point is near Warora, off the highway).

**Acceptance rule** (`acceptance_rule`, `km_to_nearest_located_plaza_of_office`), as in `prepare_fastag_tolls.py`: the point lies within 150 km of an already-located plaza of the same project unit (`project_unit`, 385 plazas); or, for a same-name match only, of the same regional office (`regional_office`, 33); or the unit has no located plaza in `plazas.csv` and the nearest is a plaza this script placed with high confidence (`project_unit_new`, 15, mostly the ministry's Rajasthan plazas, which therefore lean on each other). A name that fits two places more than 10 km apart is not used unless the list's district picks one. For a district-only row the district must reach within 150 km of the unit's located plazas; the regional office is allowed only when the unit has none or a page read by hand names the district. Letting the list's district lean on the regional office was tried: it added nine plazas, seven of them in a district far from the unit's own town (a Jodhpur unit's plaza in Sawai Madhopur), so it is not done.

**Confidence.**

- `high`: two independent sources agree. The workbook point lies in the district the list names; or a settlement of the plaza's name is on OpenStreetMap within 10 km of it; or a page read by hand names its district; or OpenStreetMap maps a toll booth within 2 km of it and the list does not name a district more than 15 km away; or an OpenStreetMap same-name point lies in the district the list names.
- `medium`: one source and nothing against it (a workbook point with no list row, or the list names the adjoining district); or a workbook point with a mapped booth beside it while the list names another district; or an OpenStreetMap match on a close spelling or one word, inside the list's district; or a district-only row whose district a page read by hand names.
- `low`: a workbook point that the list contradicts and nothing supports; or a district-only row that rests on the list alone.

`state`, `district` and `polygon_name` are filled as in `plazas.csv`: the geoBoundaries district polygon holding the point, and every PhonePe Pulse district that shares that polygon, joined with "|". The script first checks that its own reading of the polygons reproduces `state`, `district` and `polygon_name` of all 776 plazas already placed (it does).

## Files

- `plazas_located.csv` — one row per plaza placed (433). `plaza_id`, `names_printed`, `piu`, `ro`, `transactions_total` as in `plazas.csv`; `latitude`, `longitude` (empty for district-only rows); `location_source` (`ihmcl_plaza_master_2023`, `ihmcl_fee_plaza_list_2025`, `osm_toll_booth`, `osm_place_near_booth`, `page_read_by_hand`); `source_url`; `match_kind` (`same_name`, `close_spelling`, `paired_by_hand`, `one_word_of_name`, `district_only`); `matched_name`; `confidence`; `state`, `district`, `polygon_name`; `acceptance_rule`, `km_to_nearest_located_plaza_of_office`; `agreeing_sources`; `km_to_osm_toll_booth`; `netc_code`, `list_name`, `list_state`, `list_district`, `list_highway` (what the list says, as printed); `note`; `evidence_url`, `hand_note` (from `hand_matches.csv`).
- `plazas_not_located.csv` — the 136 others, busiest first, with the reason.
- `hand_matches.csv` — the decisions made by hand, each with an address and a sentence. `hand_check_top40.csv` — the hand check below.
- `checks.csv` — share of each year's transactions placed, before and after. `checks_lists.csv` — how good the two lists are. `checks_backtest.csv` — how good each grade is. `earlier_placements_in_doubt.csv` — plazas already in `plazas.csv` whose district the new evidence contradicts.
- `sources_rows.csv`, `.gitignore`, `raw/ihmcl/`.

## Checks

**Share of each year's transactions with a place** (`checks.csv`).

| year | before | after, all rows | after, rows with coordinates | after, high and medium | after, high only | still nowhere |
|---|---|---|---|---|---|---|
| 2022 | 86.4% | 99.8% | 99.6% | 99.0% | 98.0% | 0.2% |
| 2023 | 83.4% | 99.7% | 98.6% | 98.1% | 97.1% | 0.3% |
| 2024 | 80.9% | 99.6% | 96.1% | 95.7% | 94.5% | 0.4% |
| 2025 | 77.9% | 99.4% | 92.4% | 92.0% | 90.8% | 0.6% |
| 2026 (Jan–Nov) | 75.5% | 97.7% | 89.4% | 89.4% | 88.0% | 2.3% |
| 2022–2026 | 80.3% | 99.2% | 94.8% | 94.4% | 93.2% | 0.8% |

The gap between "all rows" and the rest grows by year because newer plazas are not in the 2023 workbook and get only the list's district.

**How good are the two lists** (`checks_lists.csv`), measured on plazas `plazas.csv` had already placed and that appear under one name:

- Workbook point against the earlier point, 649 plazas: 80.7% within 1 km, 89.2% within 10 km, 91.2% in the same district polygon. For the 469 that the earlier pass took from the highway authority's own list by the same name: 83.2%, 91.5%, 94.2%.
- The list's district against the earlier point's polygon, 662 plazas: 76.1% the same (77.9% for 443 from the authority's list; 81.5% for 480 where workbook and earlier point lie within 1 km). Part of the gap is district names of different years, part is plain error: the district column sometimes holds the project unit's name or the district of another town of the same name.
- 587 already-placed plazas are in both lists: both agree with the earlier polygon for 75.3%, only the workbook for 16.5%, only the list for 2.6%, neither for 5.6%.

**How good is each grade** (`checks_backtest.csv`): the same rules were run on the 776 plazas already placed, as if they had no place and without counting a plaza among its own unit's located plazas.

| grade given | plazas | same district polygon as the earlier placement | within 10 km |
|---|---|---|---|
| high, a point | 632 | 94.6% | 93.4% |
| medium, a point | 87 | 80.5% | 78.2% |
| low, a point | 13 | 69.2% | 61.5% |
| low, district only (the list alone) | 28 | 14.3% | — |
| not placed | 16 | — | — |

On the 496 placed earlier from the authority's list by the same name (the earlier placements least likely to be wrong, and independent of the sources used here): high 97.0% of 439, medium 77.8% of 36, low points 69.2% of 13, district-only 2 of 3. The 14.3% for district-only rows is partly unfair to the list: 25 of those 28 earlier placements were themselves OpenStreetMap name matches, several plainly wrong (a Pandharpur unit's plaza put in Valsad, Gujarat). But reading the 28 pairs, the list's district is also wrong in many (Devikulam in Kannur, Takoli in Shimla, Chechat in Sawai Madhopur). Treat a low district-only row as a hint.

**Hand check of the 40 busiest placements** (`hand_check_top40.csv`; they carry 47.3% of the placed transactions). For each: is the point on the tolled highway the list names, under that project unit? 39 yes, 1 no. The one "no" is Nagpur Bypass Check, which has no point (the workbook's point was thrown out; only the list's district is kept). Of the 39 with a point, 38 have a toll booth mapped on OpenStreetMap within 0.3 km (Veeravalli: 2.07 km). The check is a reading of each coordinate against the highway section printed in the list; no road map was laid over the points. Notes in the file: Devanahalli (137 million transactions) stands at the edge of the Bangalore and Bangalore Rural polygons and falls in the first; Veeravalli is right on the highway but stays `low` because the polygons are the districts of before 2022 and the list uses the newer ones.

**Earlier placements the new evidence contradicts** (`earlier_placements_in_doubt.csv`). 34 plazas already placed in `plazas.csv` (613,940,434 transactions, 3.7% of all) get, by the rules here and with high confidence, a different district polygon; 28 of them lie more than 10 km from the earlier point. Examples: Rajchandrapur (earlier Nadia, here Howrah, 82 km apart), Vadodara toll plaza and both L&T Vadodara plazas (earlier in the Ahmedabad polygon), Itaunja, Nandgaon, Kandra. Nothing in `data/fastag_tolls` was changed; the file is there for whoever maintains that table.

## Sites not used, and two slips

- nominatim.openstreetmap.org: robots.txt says `Disallow: /search` for every agent. Not used. overpass-api.de: `Disallow: /api/`. No request was made; note that `fetch_fastag_tolls.py` and the lodging fetch did use it. photon.komoot.io: `Disallow: /`. query.wikidata.org: the query address is disallowed. download.geofabrik.de: map extracts disallowed. None used, so there was no way to look up a village's coordinates in bulk; this is why 209 plazas have a district and no point.
- download.geonames.org: `Disallow: /`. Slip: a header request for one file and the readme went out in the same command as robots.txt, before it was read. Nothing was kept or used.
- npci.org.in (off limits) and netc.org.in: robots.txt admits only named crawlers. Slip: one robots.txt request was made to npci.org.in. Nothing else was fetched from either. Bank copies of the same plaza list (found by web search) were treated as mirrors of a refused source and not used; figures that search results quoted from them were not used.
- tis.nhai.gov.in: one attempt, no answer. The GitHub copy of it has nothing after March 2022 (later folders are empty files).
- Three pages that a web search summarised could not be confirmed and were dropped from `hand_matches.csv`: a Daily Excelsior link for Kaichachkoot opened on another article; an ANI article on the Garamora ("Maura") plaza answered 403; the Wikipedia article on the DND-KMP Expressway names Kherli Jita in Palwal district, not Kiranj, as that road's toll plaza.
- en.wikipedia.org: robots.txt bars its query addresses and allows article pages; one article was read. static.pib.gov.in: one PDF (new plazas of 2022-23) was read and not used: it has no districts.

## Caveats

- A workbook point is where IHMCL's 2023 file puts the plaza. About one in eleven such points falls in a different district from the earlier placement; a second source cuts that to about one in twenty.
- District polygons are the same file `plazas.csv` uses and predate recent splits (Andhra Pradesh 2022, Vijayanagara, Bapatla). The list uses current names, so "the list names another district" is sometimes only a matter of year.
- A plaza on a district border goes to the polygon that holds the point, which may be the neighbour of the district it is administered from.
- The 15 `project_unit_new` plazas have no earlier plaza of their unit to be compared with.
- Two busy district-only rows are doubtful. Moura (14.5 million transactions): the list's columns read Punjab and Mandi, and the row is kept as Mandi; news reports call a plaza on that highway Garamora and tie it to Bilaspur district, which could not be confirmed on a page. Kiranj (15.6 million): the list says Nuh; Wikipedia puts the toll plaza of that road at Kherli Jita in Palwal district.
- 136 plazas are not placed; `plazas_not_located.csv` gives the reason for each. The busiest: Taroda-Kasba (the list says Buldhana, 161 km from the unit's located plazas), Basheerapur and Newada (the list says Bulandshahr for both, far from the Kannauj unit), Govindpur (Sambalpur unit), Penur.
- The OpenStreetMap files are the ones saved for `data/fastag_tolls`; a clone without that folder's `raw/osm/` cannot run the prepare script.
