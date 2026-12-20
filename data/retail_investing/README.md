# Retail investing by state: mutual-fund assets and demat account holders

**Read *Terms* before committing this folder.** AMFI's terms of use restrict storing and republishing its site content, so the raw files and the tables built from them may need to stay out of version control. `python3 -I analysis/fetch_retail_investing.py && python3 -I analysis/prepare_retail_investing.py` rebuilds everything (about 120 requests, 3 MB).

Amounts are in rupees crore (1 crore = 10 million). Retrieved 19–20 December 2026.

## What is here

| File | Contents |
|---|---|
| `amfi_state_month.csv` | Mutual-fund average assets under management (AAUM) by state, month and scheme category. 119 months, January 2017 to November 2026. |
| `investors_state_month.csv` | Unique demat account holders by state for 2020, 2021, 2022, 2023 and October 2024. Five dates, not a monthly series. |
| `state_quarter.csv` | AAUM averaged over the months of each calendar quarter, 2017 Q1 to 2026 Q4, for the 36 states and union territories in PhonePe Pulse spelling. Mutual funds only. |
| `checks.csv` | For every source table, the sum of the state rows next to the total the source prints. |
| `sources_rows.csv` | Every raw file with its address, retrieval date, size and SHA-256. |

## Mutual funds (AMFI)

- **Source.** Association of Mutual Funds in India, page [Classified Average AUM](https://www.amfiindia.com/aum-data/classified-average-aum), type "State wise", all mutual funds. This is the industry sum of the "State/UT wise contribution to AAUM of category of schemes" tables that every fund house must disclose monthly under SEBI rules. The page reads one JSON document per month from `https://www.amfiindia.com/api/statewise-data?MF_ID=0&date=01-<mon>-<year>`; `raw/amfi_statewise_<year>-<month>.json` are those documents unchanged.
- **Terms.** No login or key; `robots.txt` does not bar the address. The site's [Terms of Use](https://www.amfiindia.com/terms-of-use) grant access "for your personal and non-commercial use only", say "You shall not store electronically any significant portion of any part of the Site", and prohibit publishing or creating derivative works without written approval. No open licence. Ask AMFI before redistributing the raw files or tables derived from them, and credit AMFI.
- **What AAUM measures.** The average, over the month, of the assets held in mutual-fund schemes, split by the state recorded for the investor. It covers **all investors**: companies, banks and institutions as well as individuals. It is not a count of people and not a flow of new money. Companies commonly park cash in liquid and debt schemes; the equity column is the closest to household money but still includes wealthy individuals and institutions. Maharashtra alone holds about 40% of the national total.
- **How a state is assigned.** The page does not state the rule. See *Breaks* for a change in it during 2026.
- **Coverage.** 35 states and union territories from January 2017 to March 2025; 36 from April 2025, when Ladakh gets its own row (the source does not say where Ladakh's assets sat before). AMFI lists Dadra and Nagar Haveli and Daman and Diu as two rows throughout; they are added into the one Pulse territory. A row called "Others" holds assets not assigned to any state, 2.5% of the national total in January 2017 rising to 5.1% in November 2026. It is kept in `amfi_state_month.csv` with `state` = `others` and left out of `state_quarter.csv`.
- **How current.** November 2026 was the latest month on the retrieval date; December 2026 returned an empty table. Running the fetch script again picks up new months. 2026 Q4 in `state_quarter.csv` is the average of October and November only (`months` = 2).
- **Columns.** `aaum_total` is the source's own total. `aaum_fof_domestic` (funds that hold other Indian funds) is reported beside the total and is **not** part of it. `categories_published` is the number of categories inside the total that month (7 or 11).
- **No folio or SIP numbers by state.** The AMFI pages checked publish investor accounts (folios) only for the country as a whole, by investor type. AMFI's monthly state notes (AAUM per person, AAUM as a share of state GDP, number of fund-house branches) are listed only from November 2025 and were not collected.

### Breaks

1. **Scheme categories change in August 2026.** Tables to July 2026 have liquid, other debt, growth/equity, balanced, gold ETF, other ETF and overseas fund-of-funds. Tables from August 2026 have liquid, other debt, equity, hybrid, life-cycle, solution-oriented, index funds, gold ETF, silver ETF, other ETF and overseas fund-of-funds. The old "growth/equity" and "balanced" columns are stored as `aaum_equity` and `aaum_hybrid`, but the names do not keep their meaning: nationally, equity falls from 48.2 to 39.1 lakh crore between July and August 2026 while hybrid rises from 4.5 to 12.7 and other debt falls from 10.0 to 8.1. **The total is continuous (86.3 to 88.3 lakh crore); the categories are not comparable across this date.** In `state_quarter.csv`, 2026 Q3 straddles the change, so it carries the total only and its category columns are empty.
2. **State assignment changes in March and April 2026.** AMFI's own state note for November 2026 says its figures follow a "revised city and state master list with effect from March 2026". The data show it: Delhi's share of the national total goes from 7.95% (February 2026) to 8.84% (March) to 10.17% (April); Haryana from 3.38% to 3.41% to 2.54%; Uttar Pradesh from 4.70% to 4.73% to 4.18%; Maharashtra from 41.05% to 40.11% to 40.22%. Treat changes in these four states across early 2026 as reclassification, not growth.
3. **Ladakh** appears in April 2025 (see *Coverage*).
4. **Small territories are jumpy.** Lakshadweep, Dadra and Nagar Haveli and Daman and Diu, Manipur and Tripura change by a factor of two to eight from one month to the next in some months (for example Lakshadweep in January 2022, Manipur in January 2024), which looks like single large holdings moving rather than many investors.

## Stock-market investors

- **Not obtained: the exchange series.** NSE's state-wise registered investors and new registrations (monthly *Market Pulse*) and BSE's registered investors by state could not be downloaded. On 19–20 December 2026 `www.nseindia.com` and `nsearchives.nseindia.com` reset every scripted connection, `www.bseindia.com` answered 403 Access Denied, and `www.cdslindia.com` (the depository) answered 403 with a browser challenge. None was retried or approached another way. Someone with a browser can download the *Market Pulse* PDFs by hand into `raw/`; no parser for them exists yet.
- **What was obtained instead.** Lok Sabha unstarred question 1026, answered by the Ministry of Finance on 2 December 2024 ([PDF](https://sansad.in/getFile/loksabhaquestions/annex/183/AU1026_ConbyL.pdf?source=pqals)), Annexure A: "State-wise details of unique demat account holders with depositories" for 2020, 2021, 2022, 2023 and "2024 (up to Oct)".
- **Definition.** People holding a demat account (needed to hold shares) at either depository, NSDL or CDSL, each counted once. A note in the same annexure describes the count as "unique demat account considering PAN of only first holder" located "as per pin codes". This is a depository count, not an exchange's registered-investor count, and the column `exchange` says so.
- **Dates.** The document does not say which date within 2020 to 2023 each column refers to, so `month` is empty for those years and `period_label` keeps the printed heading. The 2024 column is October 2024 (`month` = 10), which the answer's text confirms.
- **Coverage.** All 36 Pulse states and union territories in every column, plus "Army Postal Services" (31 to 93 holders), kept with `state` = `army postal services`. `new_registrations` is empty: the source has no flow figures.
- **Not in `state_quarter.csv`.** Four of the five dates have no stated month and the fifth is not a quarter end, so none can be placed at a quarter end without assuming something the source does not say.
- **Terms.** A published parliamentary record on the Lok Sabha site, no login. The site's copyright page was not read.

## Checks

- **AMFI.** In all 119 months, the state rows of every category add up to the printed "Grand Total" row exactly. Within a row, the printed total differs from the sum of its categories (leaving out domestic fund-of-funds) by at most 0.16 crore, which is rounding.
- **Lok Sabha.** The 37 rows add up to the printed total exactly in all five columns (3,88,87,353; 5,93,62,147; 7,69,40,514; 9,54,72,104; 11,82,47,273).

## State names

`state_key` in `analysis/predictors.py` places every name except three, which `prepare_retail_investing.py` handles itself: AMFI's "Others" and the Lok Sabha's "Army Postal Services" are not states, and the Lok Sabha's "Dadra Nagar Haveli; Daman-Diu" is mapped to `dadra and nagar haveli and daman and diu`. No Pulse state is missing from either source.
