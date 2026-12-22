# Counted visitors at shrines and ticketed sites, 2018 to November 2026

How many people were counted at Indian pilgrimage sites and ticketed attractions, by site and period, with the
host district written as a PhonePe Pulse label. It was put together to give the "payments follow people" test
more counted-visitor series, and finer ones, than `data/mass_gatherings/pilgrim_counts.csv` has.

Compiled on 22 December 2026 **without opening any PhonePe payment figure**. Every row was fixed, with its
address, before any comparison with payments; nothing here should be dropped or re-dated after such a comparison.

## The short version

| Site (Pulse district) | Finest period | What was obtained | How good is the count |
|---|---|---|---|
| Tirumala (tirupati district, polygon Chittoor) | day | 2,961 daily figures plus 82 closure days = 3,043 of the 3,256 days from 1 Jan 2018 to 30 Nov 2026; 101 of 107 months | Good. Temple body's own daily count. Six months missing (see below) |
| Mata Vaishno Devi (reasi district) | month | every month Jan 2018 to Oct 2026 (106 months); year totals 2018-2025 | Good count, but the board's table was seen only as search-result text; 62 press quotes of single months back it up |
| Kedarnath (rudraprayag district) | season | every season 2018-2026; dated running totals inside seasons | Good; two official series agree within 1% |
| Badrinath (chamoli district) | season | every season 2018-2026; running totals | Fair; 2024 has two official figures 24% apart |
| Gangotri, Yamunotri (both uttarkashi district) | season | every season 2018-2026 | Weak for year-to-year change: two official series disagree by 25-50% in 2022, 2023 and 2024 |
| Hemkund Sahib (chamoli district) | season | every season 2018-2026 | Fair; press and state figures differ by 45% or more in four of the years |
| Amarnath Yatra (anantnag and ganderbal districts) | season | 2018-2026 (2020 and 2021 cancelled, written as 0) | Good for season totals; no split between the two routes |
| Sabarimala (pathanamthitta district) | season | 2022-23 to 2025-26, plus part-season snapshots | Fair; nothing complete before 2022-23 |
| Kashi Vishwanath Dham (varanasi district) | month, partly | years 2022-2024; months Jan-Aug 2023 and Jan-Jun 2024 | Fair; gate machines count entries, and nothing comparable exists before 13 Dec 2021 |
| Statue of Unity (narmada district) | year | calendar years 2018-2024; months Nov 2018 to Feb 2019 only | Weak: the yearly figures come from press reports that name no source |
| Taj Mahal and other ASI monuments | financial year | a few years each | Real ticket counts, but mostly rounded press copies with years missing |
| Mahakaleshwar, Shirdi, Ayodhya | - | festival figures and round statements only | Not usable as a series |

`sites.csv` has this judgement for all 51 sites.

## Files

| File | Rows | What it is |
|---|---|---|
| `counts.csv` | 928 | **Every figure found**, one row per site, period and source. Conflicting figures are kept as separate rows. |
| `sites.csv` | 51 | One row per site: host district(s), season months (`5-11` = May to November), first and last year with a full-year or full-season count (for financial years and for seasons that cross the new year, the year it starts in), how reliable the count is. |
| `site_month.csv` | 230 | One figure per site and calendar month, chosen by the fixed rule below. |
| `site_period.csv` | 236 | One figure per site and year, season or financial year, chosen by the same rule, with the lowest and highest figure found. |
| `tirumala_daily.csv` | 3,068 | Tirumala, one row per day, 23 Dec 2017 to 21 Dec 2026. |
| `season_dates.csv` | 56 | Opening and closing dates: Char Dham shrines and Hemkund Sahib 2018-2026, Amarnath and Sabarimala seasons. |
| `checks.csv` | 165 | Every numerical check, row by row. |
| `sources_rows.csv` | 8 | The files in `raw/` with size and checksum. |
| `raw/` | 8 files | Four downloaded PDFs and four typed-in tables (see "Where the numbers come from"). |

Built by `analysis/fetch_shrine_visitors.py` (downloads the PDFs, lists `raw/`) and
`analysis/prepare_shrine_visitors.py` (reads `raw/`, writes every table; run it as
`.venv/bin/python -I analysis/prepare_shrine_visitors.py`).

### Columns of `counts.csv`

- `site`, `state`, `district`, `polygon_name`: the site and its host district as PhonePe Pulse writes it. Where a
  site spreads over several districts they are listed with `; ` between them, the district where the site itself
  stands first. The unit used in the tests is `state + "|" + polygon_name`.
- `period_start`, `period_end`: first and last day the figure covers.
- `visitors`: the figure.
- `basis`: one of
  - `count by the managing body (official page or file)` - a gate, ticket, registration or queue count, taken from
    the body's own page or file;
  - `count by the managing body, tabulated by a third party` - the body's daily counts added up by someone else;
  - `count by the managing body, quoted in press` - the same kind of count, as a newspaper or agency reported it;
  - `official estimate` - a round figure from an official, with no counting system behind it that we could see;
  - `press estimate` - a figure in the press with no named source.
  **The first three are counts; the last two are estimates.**
- `publisher`, `source_url`: who printed it and the exact address.
- `note`: what the source says, the wording it was read from, and any doubt.
- `period_kind`: `day`, `month`, `year`, `season`, `financial_year` (April to March), `festival_period`,
  `cumulative_to_date` (a running total from the start of a year, a season or the site's opening up to
  `period_end`) or `other`.
- `visitor_type`: `total`, `domestic`, `foreign`, or `vehicles` (Atal Tunnel only).
- `seen`: how the figure reached this table. `page read` (567 rows); `search-result text only, page not opened`
  (189 rows: the figure appeared in the text a web search returned and the page itself was not opened, either
  because the site refuses automated readers or for lack of time); `summed here from the daily bulletins`
  (111 Tirumala rows); `file read by program` (48 rows from the Uttarakhand PDFs); `carried over from the earlier
  table, not re-read` (13 Char Dham rows copied from `data/mass_gatherings/pilgrim_counts.csv`).

`site_month.csv` adds `figures_found`, `lowest`, `highest`, and for Tirumala `days_covered`, `days_in_month`,
`visitors_filled` and `how_filled` (see below). `site_period.csv` adds `period` (for example `2023` or `2023-24`)
and `derived` (filled when a total was made here by adding the domestic and foreign figures from one page).

### The rule that picks one figure

Where a site and period has several figures, `site_month.csv` and `site_period.csv` take, in this order: an
official page or file; a third-party tabulation of official counts; a count quoted in the press; an official
estimate; a press estimate. Among equals: a page other than Wikipedia, then a figure not rounded to thousands,
then the later cut-off date, then the larger figure. A calendar-year figure and a season figure for the same
place and year are treated as figures for the same thing. The rule was written before any payment figure was
looked at. `counts.csv` keeps everything, so a different rule can be applied.

## Where the numbers come from

### Tirumala (Tirumala Tirupati Devasthanams, TTD)

- **Publisher and address.** TTD News, the temple body's own news site, posts one short bulletin a day:
  "Total pilgrims who had darshan on 30.11.2026: 72,521". They are listed ten to a page, newest first, at
  `https://news.tirumala.org/category/darshan/page/N/`. Pages 1 to 361 reach back to 23 December 2017.
- **How it was read.** The site's `robots.txt` allows everything except `/wp-admin/`. A plain download script got
  `robots.txt` once and after that the site accepted connections from this machine and never answered. That is a
  failure to answer, not a refusal, so the pages were read instead through a page-reading tool (it fetches a page
  and returns its text through a small language model), two pages at a time, and the post titles and addresses
  were typed into `raw/ttd_darshan_listing.csv` (3,610 posts). **No copy of the pages themselves is kept, and the
  transcription passed through a language model**, so a stray wrong digit is possible; the checks below say how
  well it holds up.
- **Reading the titles.** Until February 2020 a title gives no year ("About 67,835 Pilgrims had Darshan on
  November 26"); the year comes from the post's place in the listing, which runs backwards in time. Until March
  2020 a second post each day gave the count "from 3am to 6pm"; those 612 part-day posts are left out.
- **Titles that are wrong.** A bulletin is made by copying the previous day's, and sometimes the title is not
  fully changed. 56 posts were therefore opened and their text read (`raw/ttd_post_figures.csv`): every post
  whose title gave no figure, an impossible figure, the same figure as the day before, or the same date as the
  post next to it. In 20 of them the text gives a different figure from the title, and the text is used; in 5 it
  the date used differs from the listed title. What could not be settled is flagged in `tirumala_daily.csv`:
  4 days still carry the same figure as the day before (title and text agree, so one of the two days was probably
  copied), and on 6 days two posts carry the same date, 5 of them with different figures (the first listed is
  kept, the other is in `other_figures_same_day`). On 148 days the post's address shows a different figure from
  its title; the address is fixed when a post is first saved, so the title is taken as the corrected version.
- **Days with no figure.** 213 of the 3,256 days have none:
  13 May to 4 July 2018 (53 days), 26 October to 1 December 2018 (37 days), and 22 March to 4 June 2019 (74 days;
  one post, for 8 April 2019, survives). The site's own date pages were checked for 15 June 2018 and 27 June 2018
  (other news is there, no bulletin) and for 15 November 2018 and 15 May 2019 (the site has no page at all for
  those days). So these bulletins are not on the site. The other 49 days are single days or pairs scattered over
  nine years.
- **Closure.** The temple was shut to pilgrims from 21 March to 10 June 2020. These 82 days are written as zero
  (source: ThePrint/PTI, 5 June 2020, "The ban on entry of devotees, enforced on 20 March, was being lifted from
  June 11", https://theprint.in/india/tirumalas-lord-balaji-temple-to-reopen-on-11-june-only-6000-devotees-a-day-allowed/436328).
  A trial run with staff and local people on 8 to 10 June 2020 is not counted.
- **Months.** A month is written as a month only if at least 80% of its days have a figure. `visitors` is the sum
  of the days present; `visitors_filled` in `site_month.csv` scales that sum up to the full number of days (62
  months need no scaling, 38 are scaled for one to six missing days). May 2018 is the executive officer's stated
  figure (26.54 lakh), because only 12 of its days have a bulletin. **Six months have no usable figure: June,
  October and November 2018, and March, April and May 2019.** Years are written from the daily figures only when
  at least 95% of days are present (2020 to 2025); 2018 and 2019 are the executive officer's totals as quoted in
  the Deccan Chronicle.
- **What is counted.** Pilgrims who had darshan (entered the temple to see the deity) in a day, from the queue
  complex and ticket systems. It leaves out people who came to Tirumala or Tirupati and did not have darshan.
- **How current.** The bulletin for a day is posted the next day. The listing was read up to 21 December 2026.

### Mata Vaishno Devi

- **Publisher.** Shri Mata Vaishno Devi Shrine Board, "Yatra Statistics" page,
  `https://www.maavaishnodevi.org/yatrastatistics`: a table of pilgrims per month and year.
- **How it was read. The board's site answered our first request (`robots.txt`) with "403 Request blocked", so
  it was not opened again.** The 106 monthly figures and 8 yearly totals are the board's table **as it appeared
  in the text a web search returned**. For 2018 and 2019 the search text gave twelve figures a year without month
  labels; they are assumed to run January to December. From 2020 on, single months are confirmed by press reports
  that were opened and read (Daily Excelsior, PTI, All India Radio): 62 comparisons, of which 52 match to the
  digit, 8 are the same figure rounded to thousands (one of them, December 2022, is 0.9% off: 561,832 against a
  press 5.67 lakh) and 2 differ by a few pilgrims (January 2023 by 5, March 2024 by 53). Only one such press
  figure exists for 2019 and none for 2018.
- **What is counted.** Every pilgrim must take a yatra slip (now an RFID card) at Katra before the climb; the
  count is of slips issued.
- **How current.** Monthly, within days of month end. October 2026 is the last full month; November 2026 was
  not found as a single figure (running totals: about 87 lakh by 21 November).

### Char Dham shrines, Hemkund Sahib and the Valley of Flowers (Uttarakhand)

- **Publisher 1 (files read by program).** Uttarakhand Tourism Development Board, yearly tables of visitors at
  major destinations, listed at https://www.uttarakhandtourism.gov.in/page/market-research-and-statistics. Four
  PDFs cover 2000 to 2025 (addresses in `sources_rows.csv`); one figure per place and calendar year, Indian and
  foreign. The site's `robots.txt` says `Allow: /`. The tables do not say how the count is made.
- **Publisher 2 (press).** Closing-day and running totals from the state's daily Char Dham bulletin and the
  temple committee (BKTC), as reported by PTI, ETV Bharat, Amar Ujala, Garhwal Post, All India Radio and others;
  for 2025 and 2026 the SDC Foundation's tabulation of the daily bulletins, via PTI.
- **No monthly table exists.** What can be had inside a season is running totals at irregular dates (130 such
  rows across the shrines), which could be differenced.
- **The two official series disagree.** For 2024 the tourism board's table prints Badrinath 1,774,264, Gangotri
  540,190 and Yamunotri 515,067, while the closing-day bulletin figures were 1,435,341, about 815,000 and about
  715,000. Gangotri and Yamunotri differ in the same way in 2022 (781,961 and 621,538 in the table against
  624,451 and 485,635) and 2023 (712,749 and 560,918 against 905,174 and 735,244). Both shrines are in uttarkashi
  district, and the two series give opposite year-to-year movements for it. Kedarnath agrees within 1% throughout.
  The rule above picks the tourism board's table; both are in `counts.csv`.
- **What is counted.** Head counts by the temple committee up to 2021; since 2022 pilgrims must register and the
  state counts registered pilgrims at each shrine.
- **Season dates.** `season_dates.csv`. Most dates before 2024 come from search-result text of travel sites and
  some are marked tentative; a blank means no address was found.

### Amarnath Yatra

Shri Amarnathji Shrine Board counts of registered yatris who reached the cave, as reported by Daily Excelsior,
PTI, ETV Bharat and All India Radio (the board's own sites did not connect). Season totals 2018 to 2026; 2020 and
2021 were cancelled and are written as 0. Some totals are rounded (2024 about 5.1 lakh, 2026 about 4.8 lakh).
For 2022 two figures exist: 303,502 who reached the cave and 3.65 lakh registered. The cave is in anantnag
district; the Baltal route runs through ganderbal district; no source splits the count by route, so both
districts are listed. The 2019 yatra formally ran to 15 August but was cut short by a government advisory on
2 August.

### Sabarimala

Travancore Devaswom Board and police counts of virtual-queue and spot bookings, via Onmanorama, Kerala Kaumudi
and others: full seasons 2022-23 (4,416,219), 2023-24 (5,006,412), 2024-25 (5,309,906) and 2025-26 to 18 January
(5,210,596, search-result text only). Earlier seasons exist only as part-season snapshots.

### Kashi Vishwanath Dham

Head-count machines at the four gates since the corridor opened on 13 December 2021, released by the temple
trust's chief executive and printed by IndianPSU, Sentinel Assam, IANS and others: calendar years 2022
(71,147,210), 2023 (57,310,104), 2024 (62,390,302); months January to August 2023 and January to June 2024;
single festival days. These are entries, not different people, and there is no count before the corridor.

### Statue of Unity

Ticketed entry, run by a Gujarat government body whose own figures were not found. Calendar-year figures 2018 to
2024 come from DeshGujarat and Wikipedia and name no source, so they are marked `press estimate`. Monthly figures
exist only for November 2018 to February 2019, and the two 2018 months add up to 628,675 against a stated 4.53
lakh for 2018. Not a clean series.

### Ticketed monuments and other sites

Archaeological Survey of India ticket counts by financial year for the Taj Mahal, Agra Fort, Qutub Minar, Red
Fort and a dozen others; mostly rounded press copies of the tourism ministry's table, and for 2025-26 a travel
guide site (heyula.ai) reproducing it. The ministry's own site refused an earlier download from this project and
was not requested. Also: Kaziranga (park authority, three tourist years), Andaman and Nicobar arrivals (the
territory's statistics office, financial years 2018-19 to 2023-24, all three districts together), Mysuru Zoo and
Palace, Gulmarg Gondola, Kartarpur Corridor crossings, vehicles through the Atal Tunnel, Leh and Kargil
arrivals, Gir, Ranthambhore. Each has only a handful of rows; see `sites.csv`.

### The typed-in tables

`raw/hand_compiled_rows.csv` (772 rows) holds every figure that was read from a web page rather than a
downloaded file: site, period, figure, basis, publisher, address, the wording it was read from, and a note. It
was compiled on 22 December 2026 by reading pages and search results; it is the record and cannot be rebuilt by
program. 15 candidate rows were left out before it was written: 5 had no address, 2 came from a site whose
publisher could not be identified, and 8 gave no period or cut-off date. Six of the sources behind it were
re-opened and compared figure by figure (Kashi yearly table, Char Dham 2026 totals, Kashi monthly figures,
Vaishno Devi 2026 months, Statue of Unity years, Sabarimala seasons); all matched.

## Terms and licences

- news.tirumala.org: no licence or terms of use were seen on the pages read; `robots.txt` allows all but
  `/wp-admin/`. Only post titles, addresses and single figures are kept.
- uttarakhandtourism.gov.in: no licence statement on the statistics page or in the PDFs; `robots.txt` allows all.
  The four PDFs (1.8 MB) are kept in `raw/`.
- Press pages: each is the publisher's copyright. Only single figures and a short quotation are kept, with the
  address.

## Places matched to districts

Each site was given its Pulse district by hand, checked against `data/osm_lodging/district.csv`: all 928 rows
carry labels found in that list (**zero unmatched**). As a second check the program places each site's
approximate position on the boundary map: 46 sites fall inside the polygon of their district; 4 have no single
position (totals over several places). One, Mamallapuram, falls in the polygon the boundary file names
"Kancheepuram": that file has the names of Kancheepuram and Chengalpattu the wrong way round (Chengalpattu town
also falls in "Kancheepuram"), so the Pulse label `chengalpattu district` is kept.

Tirupati district was created in 2022; it shares the old Chittoor polygon. Ayodhya is polygon Faizabad,
ahilyanagar (Shirdi) is Ahmadnagar, chhatrapati sambhaji nagar is Aurangabad, vijayanagara (Hampi) is Bellary.

## Checks (all rows in `checks.csv`)

1. **Tirumala, daily figures summed against stated monthly figures.** In the five months where every day is
   present and the executive officer's monthly figure was found, the sums differ from it by +0.03%, -0.08%,
   -0.02%, -0.11% and 0.00% (March, April, May and July 2022, March 2024). Two months with one day missing are
   3.9% and 3.6% below (January 2023, May 2026).
2. **Tirumala, daily figures summed against stated yearly totals.** 1 January to 30 December 2022: 23,747,304
   against a stated 23,688,734 (+0.25%, every day present). 2021: 10,294,950 against "1.04 crore" (-1.0%, 5 days
   missing). 2018 and 2019: 30% and 25% below the stated totals, because of the missing months.
3. **Vaishno Devi, twelve months against the stated year.** Difference 0 in every year 2018 to 2025. Of 11
   part-year running totals quoted in the press (January-March, January-May, January-September, January-October),
   8 match to the digit, one is 5 pilgrims off, one is a rounded figure, and one conflicts: January-May 2021 is
   1,777,524 in the press against 1,689,698 here (-4.9%).
4. **Vaishno Devi, each month against the same month in the press.** 62 comparisons, 52 exact (see above).
5. **Kashi, months against stated half-years.** January-June 2024: 33,494,933 against "3.34 crore" (+0.3%).
   January-June 2023: 22,979,137 against "over 2 crore" (+15%; the stated figure is a loose round number).
6. **Char Dham, shrines against the combined total on the same page.** 2026: 6,565,197 against 6,565,197. 2024:
   4,617,445 against 4,617,445 (four shrines) and 4,804,025 against 4,804,216 (five).
7. **Uttarakhand PDFs.** Indian + foreign = total in all 156 printed rows read.
8. **Against the earlier table** (`data/mass_gatherings/pilgrim_counts.csv`, 54 comparisons). Kedarnath and
   Vaishno Devi agree within 1% in every year, Tirumala within 1.1%, Amarnath within 1% except 2022 (303,502 here,
   365,000 there: darshan against registration). Badrinath 2024 and Gangotri and Yamunotri 2022-2024 differ by
   21-34%: the earlier table used the bulletin figures and this one prefers the state's yearly table (see above).
   Statue of Unity 2022 differs by 10% (41.32 lakh here, 46 lakh there).
9. **Every row has an address** (0 without). **Every district is a Pulse label** (0 unmatched).
10. **Statue of Unity.** The check fails: November and December 2018 add up to 39% more than the stated 2018 figure.

## What could not be had

- Tirumala: six months (above). The executive officer's monthly figures would fill them, but only May 2018 was found.
- Vaishno Devi: the board's own page (refused); November 2026.
- Char Dham: any official monthly table; the method behind the tourism board's yearly figures.
- Sabarimala before 2022-23; Kashi before the corridor; Shirdi, Ayodhya and Mahakaleshwar as counted series;
  Statue of Unity from its own authority; the Archaeological Survey's monument table from the ministry itself.
- Sites that refused or did not answer and were not used further: maavaishnodevi.org (403), thestatesman.com,
  deccanherald.com, indiatvnews.com, lokmattimes.com, pressreader.com, inkl.com, niti.gov.in, newsbytesapp.com
  (all 403), udayavani.com (410), ddnews.gov.in (connection reset), jksasb.nic.in and shriamarnathjishrine.com
  (no connection). Figures in `counts.csv` whose address is on one of these sites were read from search-result
  text, or carried over from the earlier table, and `seen` says which. Four rows cite `community.data.gov.in`
  and three `rsdebate.nic.in`; those sites were not requested, the figures are search-result text. sansad.in was
  never requested.

## Things to keep in mind when using this

- Use `counts.csv` rows with one of the three "count" values of `basis` for tests; treat the two "estimate" values as background.
- A `cumulative_to_date` row is a running total, not a period figure.
- For the Uttarakhand shrines the calendar-year figure is the season figure (the shrines are shut in winter).
- Sabarimala seasons run across the new year; `site_period.csv` labels them `2023-24`.
- For Tirumala months use `visitors_filled`, and note which months are scaled or stated (`how_filled`).
- The Vaishno Devi month order for 2018 and 2019 is an assumption.
