# FASTag toll transactions by toll plaza and district (IHMCL monthly reports)

`python3 analysis/fetch_fastag_tolls.py && python3 -I analysis/prepare_fastag_tolls.py` (run from `analysis/`) rebuilds everything here: about 60 requests, 70 MB of raw files. The tables are in the repository, so `test_fastag_tolls.py` and the report run from a clone without downloading anything. The original report files (`raw/`) are not: the first command fetches them again, and `sources_rows.csv` lists each address and hash. Rebuilding from a fresh download on 20 December 2026 gave byte-identical tables.

- **Source.** Indian Highways Management Company Ltd (IHMCL, the National Highways Authority's company that runs electronic tolling), [ETC Transaction Reports](https://ihmcl.co.in/etc-transaction-reports/), series "VC Wise Monthly ETC FASTag Report". One table a month: a row per toll plaza with the plaza's name, the highway authority's project unit (PIU, a town) and regional office (RO, roughly a state), and the number and rupee amount of FASTag transactions for six vehicle classes (car/jeep, light commercial, bus/truck, 3-axle, 4-to-6-axle, oversized) and in total. There is no plaza code, state, district, highway number or bank. Yearly zip archives of PDFs for 2022, 2023 and 2024, one PDF a month from 2025, PDF and Excel from April 2026. Retrieved 20 December 2026.
- **Terms.** Public pages, no login or key. No open licence is stated; the site footer reads "© Copyright 2012 - 2026 | IHMCL | All Rights Reserved", so the report files themselves are not copied here; ask IHMCL before redistributing them. The tables in this folder are counts compiled from those reports, kept so that the results can be rebuilt: credit IHMCL as the source, and do not read their presence here as a licence. The page carries a disclaimer: the figures are "subject to change" through post-settlement adjustments and reconciliation, and IHMCL gives no warranty of accuracy, completeness or finality. The site's `robots.txt` allows general automated access and bars 32 named crawlers under the heading "Training crawlers" (its content signal for all others is `search=yes, ai-train=no, use=reference`); these files were fetched once, for statistics, with a pause between requests.
- **Coverage.** 59 months, January 2022 to November 2026 (the page lists 2021 but links no file). 58,719 printed rows, 1,345 plazas, 16.50 billion transactions.

  | year | plazas | transactions | of which placed in a district |
  |---|---|---|---|
  | 2022 | 829 | 2.70 bn | 86.4% |
  | 2023 | 930 | 3.04 bn | 83.4% |
  | 2024 | 1,050 | 3.25 bn | 80.9% |
  | 2025 | 1,152 | 3.69 bn | 77.9% |
  | 2026 (Jan–Nov) | 1,301 | 3.82 bn | 75.5% |

- **How current.** Monthly. November 2026 was on the page by 12 December 2026, so a month appears two to six weeks after it ends. Running both scripts again downloads only what is new.
- **Do the totals reconcile?** The monthly reports print no grand total, so there is nothing printed to check a month against. What was checked instead (`checks_month.csv`): every one of the 58,719 rows was read; in every row the six classes add up to the row's total, for counts and for amounts; and in the seven months where both the PDF and the Excel file could be read (April to September and November 2026) the two agree to the transaction. The October 2026 PDF has a different layout and was not read; the Excel file of that month was used, and neither October file has total columns, so that month's totals are the sum of the classes. `checks_financial_year.csv` sets financial-year sums beside the all-India figures printed on the same page: the plaza reports hold 80–83% of those transactions and 81–86% of the collection. The page's figures are for "NH, MoRTH, SH toll plazas", so they appear to include state-highway plazas that the monthly plaza table does not list.

## Files

- `plaza_month.csv` — one line per printed row: `plaza_id`, `plaza_name`, `piu` and `ro` as printed, `state` and `district` (Pulse labels, empty where the plaza was not placed), `year`, `month`, `transactions`, `amount` (rupees), the six class counts, `source_file`.
- `plazas.csv` — one line per plaza: the names and offices it was printed under, first and last month, months reported, total transactions, coordinates, which list placed it (`location_source`), how the name matched (`match_kind`, `matched_name`, `match_score`), state, district, polygon.
- `district_month.csv`, `district_quarter.csv` — one line per Pulse district that has at least one placed plaza (396 districts on 363 district polygons) and per month (59) or quarter (20). `plazas_reporting`, `transactions`, `amount`, `car_jeep_transactions`; then the fixed-set columns described below. A district with no plaza reporting in a month has zeros. `months_on_file` in the quarter file is 2 for 2026 Q4 (October and November) and 3 otherwise.
- `checks_month.csv`, `checks_financial_year.csv` — the checks above, and for each month the number of plazas, how many are new or gone against the month before, and the share of transactions placed in a district.
- `report_files.csv` — series, year and month the page gives for each downloaded file. `sources_rows.csv` — address, date, size and SHA-256 of every raw file.
- `raw/annual_pass/` and `raw/mlff/` hold two other monthly series from the same page (FASTag Annual Pass trips per plaza from August 2025; plazas on barrier-free tolling from May 2026). They are downloaded and not read.

## Definitions

- **Transaction.** One FASTag toll charge at a plaza: a vehicle passing. It measures traffic through a point on a highway, much of it long-distance, and not the people who live in the district.
- **Which rows are one plaza.** With no plaza code, a plaza is its name, ignoring case and spacing. Three adjustments. (1) A name that stops while a like name under the same office starts is one plaza respelt, for example "Rolmamda" then "Rolmamda Toll Plaza", or "Choryasi Toll Plaza" then "Choryasi toll plaza MLFF": 32 such joins. (2) Many plazas are printed twice in a month when their project unit or regional office changes (110 extra rows in August 2023 alone); the two rows are added up. (3) One name stands for two different plazas listed together under unrelated offices for months ("Loni Toll Plaza" near Ghaziabad and in Maharashtra); they are kept apart as `loni toll plaza` and `loni toll plaza #2`. Other namesakes that never appear in the same month would be merged; none was noticed.
- **Fixed set of plazas.** New plazas open all the time: the list grows from 729 rows in January 2022 to 1,279 in November 2026. For each year, the fixed set is the plazas with transactions in every month on file of that year and of the year before. `transactions_fixed`, `amount_fixed` and `car_jeep_transactions_fixed` add up only those plazas; the `..._fixed_year_before` columns give the same plazas' figures for the same month (or quarter) one year earlier, so `transactions_fixed / transactions_fixed_year_before` is a year-on-year change on an identical set of plazas. `plazas_fixed` is how many there are in the district. These columns are empty for 2022, which has no year before. Sizes: 702 plazas for 2023 (608 placed in a district), 807 for 2024 (645), 896 for 2025 (664), 993 for 2026 (676; 23 months required).
- **Sharp changes in the plaza list.** `plaza_list_changes_sharply` in `checks_month.csv` marks a month where the plazas new or gone exceed 3% of the month before: August 2022 (23 new, 1 gone), September 2023 (27, 1), May 2026 (23, 13), September 2026 (40, 14). In no month does the list change by more than 4.5%.

## Placing a plaza in a district

The reports give no location, so coordinates come from open lists matched on the plaza's name, tried in this order:

1. The National Highways Authority's Toll Information System (tis.nhai.gov.in) as copied on 1 March 2022 by the public GitHub project [geohacker/toll-plazas-india](https://github.com/geohacker/toll-plazas-india), its last complete copy: 712 plazas with coordinates. No licence is stated; the project notes the data are the authority's and "should ideally be under the Government Open Data License".
2. Toll booths that OpenStreetMap names.
3. OpenStreetMap settlements within 5 km of a mapped toll booth, because a plaza is usually called after the village beside it. The booth's position is used, not the village's.

OpenStreetMap data are © OpenStreetMap contributors, Open Database Licence 1.0. Within each list the same name is tried first, then a close spelling (Sobhasar / Shobhasar), and for settlements one word of the plaza's name last (Jakhauli in "Main Plaza Village Jakhauli"). A match is kept only if it lies within 150 km of another located plaza of the same project unit (for a same-name match, the same regional office will do), and a settlement name found beside two different plazas is not used. The point is then put in the geoBoundaries district polygon that holds it, as `prepare_osm_lodging.py` does. Pulse districts that share one polygon (a district created after 2021 and its parent) carry the same figures; `districts_sharing_polygon` says how many (59 of the 396 districts share).

| placed by | plazas | share of all transactions |
|---|---|---|
| highway authority's list, same name | 496 | 56.1% |
| highway authority's list, close spelling | 96 | 13.8% |
| OpenStreetMap booth name | 18 | 1.7% |
| OpenStreetMap settlement beside a booth, same name | 103 | 5.0% |
| OpenStreetMap settlement, close spelling | 43 | 2.1% |
| OpenStreetMap settlement, one word of the name | 20 | 1.6% |
| **placed** | **776 of 1,345** | **80.3%** |
| not placed (district left empty) | 569 | 19.7% (3,247,258,235 transactions) |

## Caveats

- **The unplaced fifth is not random.** The authority's list dates from March 2022, so plazas opened since are placed only when OpenStreetMap knows them: 86% of 2022 transactions are placed and 75% of 2026. Some of the busiest plazas are among the unplaced (Devanahalli and Electronic City near Bengaluru, Kulumapalya, Kaza, Gadpuri, Chokkenahalli), because their printed name matches nothing in either list. A district's total is therefore a floor, and its growth can be understated; the fixed-set columns do not have this problem for year-on-year changes.
- **Name matching can be wrong.** No match was checked by hand beyond a sample. The close-spelling and one-word settlement matches (63 plazas, 3.7% of transactions) are the weakest: in the sample, Rajchandrapur (Kolkata) landed on a "Ranchandrapur" in Nadia district, which looks wrong. A wrong match still lies within 150 km of the plaza's office, so it usually puts the traffic in a neighbouring district. `plazas.csv` shows every match, so a stricter rule can be applied by dropping rows on `location_source` and `match_kind`.
- **Possible break in car counts in late 2025.** Car/jeep transactions step up from October 2025 while rupees per transaction fall from about 184 to about 170. The FASTag Annual Pass (prepaid trips for private cars) began on 15 August 2025 and has its own monthly report. Whether pass trips are inside these counts was not established; treat car counts and all amounts across autumn 2025 with care.
- **The figures are revised.** Excel files for April to October 2026 were posted in December 2026 under new file names, and the 2022 to 2024 archives were re-uploaded in 2025 and 2026. A later download may differ.
- **Offices change.** Project units and regional offices are reorganised often, and new plazas are first printed with none. `piu` and `ro` describe the row as printed that month, not a fixed attribute of the plaza.
- **Barrier-free plazas.** Plazas converted to barrier-free (MLFF) tolling in 2026 continue in this table under a name ending "MLFF"; they are joined to their earlier name where the names agree. The separate MLFF report, which also counts e-notices to vehicles without a tag, was not read.
- **Sites that did not serve.** tis.nhai.gov.in did not answer from here (connection timed out), hence the 2022 mirror. NPCI's NETC plaza master, which lists plaza codes with coordinates, was not used: npci.org.in's `robots.txt` disallows unnamed automated clients and the old PDF address now returns the site's app page.
