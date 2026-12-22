# Free and half-price bus travel for women: schemes, published trip counts, and places reported crowded

Several Indian states made travel on state-run buses free (or half price) for women from a known
day. This folder lists those schemes with their first day, the trip counts that governments and
transport corporations have announced, and the places that newspapers said drew more visitors
because of a scheme. It exists so that one question can be tested: did districts that women could
suddenly reach for free gain PhonePe transactions after the start date?

Everything here was compiled by hand from web pages on 22 December 2026, **without opening any
PhonePe figures**. No row was added, dropped or re-dated after looking at payment data, because
payment data was never looked at. Every row carries the address of the page it was read from.

- **Source.** 103 web pages on 40 sites (the addresses in `source_url`). Almost all are news
  reports that quote a government order, a minister or a transport corporation (PTI and IANS
  agency copy on theprint.in, Deccan
  Chronicle, The Hans India, DT Next, Siasat, Telangana Today, The News Minute, The Tribune,
  Onmanorama, Free Press Journal and others). Only a handful are official: two chapters of the
  Economic Survey of Delhi (delhiplanning.delhi.gov.in), two All India Radio pages
  (newsonair.gov.in) and a Sikkim district notice (gangtokdistrict.nic.in). **No government order
  was read in the original**; the state transport and government sites could not be reached (see
  the list at the end). The exact address is in `source_url` on every row, and further addresses
  are written inside `note` where a second page was used.
- **Terms.** Nothing was downloaded or stored, and no script fetches anything, so there is no
  `fetch_` script, no `raw/` folder and no `sources_rows.csv`. Each page was opened singly through
  the assistant's web reader, which sites are able to refuse; the ones that refused were dropped
  and are listed below. The news pages are their publishers' copyright: the tables keep only facts
  (dates and counts) and short quotations kept for checking (`source_quote`, `as_printed`). The
  terms pages of the individual news sites were not read. `robots.txt` was looked for only on the
  two transport-corporation sites where a scripted download was considered: apsrtc.ap.gov.in has
  none (the address returns "not found"), tgsrtc.telangana.gov.in has none either, and its open-data
  page offers bus timetables only, no passenger statistics.
- **Coverage.** All states and union territories were searched for schemes that began between 2018
  and November 2026. 29 scheme rows in 20 states; 132 trip-count rows in 10 states; 94 rows of
  places reported crowded, in 4 states (57 places, 36 districts).
- **How current.** Read on 22 December 2026. The latest figures are Telangana to 16 December 2026,
  Kerala to 26 November 2026 and Karnataka to the end of October 2026.
- **Checks run** by `analysis/prepare_free_bus_travel.py`, all passing on the last run:
  every state is a PhonePe Pulse label; every date parses and lies in 2018 to 2026; no scheme ends
  before it starts; every row has a web address; no (state, scheme, start date) is repeated; every
  trip-count and place row points at a scheme that is in `schemes.csv`; every count is a positive
  whole number; women's trips never exceed all trips; no trip-count period begins before its scheme;
  no duplicate rows; **every district in `destinations.csv` is a Pulse label: 0 unmatched of 94**;
  no place report is dated before its scheme began; in all 20 running-total series the total never
  falls from one date to the next (58 steps); Kerala's four published daily averages multiplied by
  their days give 125,395,000, against the published 125,400,000. Running the script twice gives
  byte-identical files.

## Files

- `schemes.csv` (29 rows) - one row per scheme, and a new row when what it covered changed.
- `ridership.csv` (132 rows) - announced counts of trips under a scheme.
- `destinations.csv` (94 rows) - one row per place and report.
- `../../analysis/prepare_free_bus_travel.py` - holds every row and writes the three files. It
  reads only `data/osm_lodging/district.csv` (the list of Pulse district labels; no payment
  figures). To change a row, edit it there and run `python -I analysis/prepare_free_bus_travel.py`
  from the repository root.

## What the columns mean

`schemes.csv`
- `state` - PhonePe Pulse label, lower case.
- `start_date` - the first day women actually rode free (or at half fare). Empty for one Odisha
  row whose first day no source gives.
- `end_date` - the last day of the scheme as described in that row; empty if it is still running.
  When a scheme was widened or narrowed, the old row ends and a new row starts the next day.
- `discount`, `who`, `services`, `reach` - how much off, who qualifies, which kinds of bus, and
  whether the free ride works only inside a city, anywhere in the state, or across the border.
- `kind` - a rough sorting added here so the big schemes can be picked out in one step:
  `free for women, state-wide` (8 rows), `free for women, local buses only` (5),
  `half fare for women` (5), `other group or partial concession` (6: the elderly, poor
  households, rural buses, flat low fares) and `festival days only` (5).
- `source_quote` - the words on the page that give the date or the rule. Pages were read through a
  tool that returns short passages, so "..." joins pieces of the same page.

`ridership.csv`
- `women_trips` - free (or half-fare) trips by women in the period, as a whole number. This is a
  count of tickets, not of different women, whatever the source calls it ("women", "beneficiaries").
- `total_trips` - trips by all passengers in the same period, given in only 3 rows.
- `ticket_value_inr` - rupees: the fare value of the free tickets, or the subsidy paid, as the
  `basis` says.
- `figure` - what the row is: `single day`; `period total` (a month, quarter or year);
  `cumulative since start` (everything from the scheme's first day up to `period_end`: subtract one
  from the next to get the trips in between); or `daily average`.
- `women_per_day` - filled only on `daily average` rows (11 rows), where the source gave an average
  per day and no total. `women_trips` is left empty on those rows so that nobody adds an average to
  a total by mistake.
- `scope` - which buses the figure covers: all of a state's corporations, one corporation (the
  Karnataka rows are given for KSRTC, BMTC, NWKRTC and KKRTC separately where published), one city
  (Chennai), or one district (three Andhra Pradesh rows). **Do not add rows with different scopes.**
- `as_printed` - the figure in the source's own words. Most are rounded to crore or lakh
  (1 crore = 10,000,000; 1 lakh = 100,000).
- `basis` and `note` - who gave the figure, how the dates were read, and any doubt.

`destinations.csv`
- `state`, `district`, `polygon_name` - where the place is. `district` is the Pulse label;
  `polygon_name` is copied from `data/osm_lodging/district.csv`.
- `scheme_state`, `scheme` - the scheme credited. `scheme_state` differs from `state` in two rows:
  Srisailam (in Andhra Pradesh, crowded by Telangana's scheme in December 2023) and Gundlupet (in
  Karnataka, crowded by Kerala's scheme in August 2026).
- `reported_on` - the date of the report, not of the crowd; `what_was_reported` gives the days
  described where the report names them.
- `evidence` - `crowd report` (34 rows: queues, full or extra buses, or a visitor count),
  `temple income` (5: offerings compared with a year before), `official claim` (10: an official or
  the corporation says visitors, passengers or income rose), `listed` (43: the place is only named
  in a list of where women were going), `no surge` (2: the report says the expected rush did NOT
  come - Sringeri on 17-18 June 2023 and the Medaram fair of February 2024).
- `attribution` - `direct` (81: the report gives the free bus as the reason for this place),
  `general` (11: the report credits the scheme in general and names the place as an example),
  `weak` (2: named under a free-bus headline, but the sentence gives another reason or none).

**How places were matched to districts.** By hand: each place was put in the district it lies in
(named in the report, or commonly known for a well-known temple or town) and spelled as the Pulse
label. All 36 districts matched; none had to be left out. The district outlines are older than some
districts, so a few new districts share their parent's outline: Nandyal and Kurnool both map to
"Kurnool" (so the 36 districts are 35 outlines), NTR to "Krishna", Tirupati to "Chittoor", Eluru to
"West Godavari", and Karnataka's Vijayanagara (Hampi) to "Bellary".

## Schemes found

| State | Scheme | First day | Last day | Kind |
|---|---|---|---|---|
| andhra pradesh | Stree Shakti | 2025-08-15 | | free, state-wide |
| assam | Bhraman Sarathi pink buses, Guwahati | 2021-01-09 | | free, local buses only |
| bihar | Raksha Bandhan free travel (2025 edition) | 2025-08-09 | 2025-08-10 | festival days |
| delhi | Pink ticket, all women | 2019-10-29 | 2026-09-30 | free, local buses only |
| delhi | Pink Saheli Smart Card, Delhi residents only | 2026-10-01 | | free, local buses only |
| haryana | HAPPY card, 1,000 free km a year for poor families | 2024-03-07 | | other |
| haryana | Raksha Bandhan free travel (2025 edition) | 2025-08-08 | 2025-08-09 | festival days |
| himachal pradesh | Nari ko Naman, half fare | 2022-07-01 | | half fare |
| jammu and kashmir | Zero-Ticket Travel Initiative | 2025-04-01 | | free, state-wide |
| jharkhand | Gram Gadi rural buses, listed groups | 2024-02-21 | | other |
| karnataka | Shakti | 2023-06-11 | | free, state-wide |
| kerala | Priyadarshini (ordinary KSRTC buses) | 2026-06-15 | | free, state-wide |
| madhya pradesh | Raksha Bandhan, three cities' buses (2023 edition) | 2023-08-30 | 2023-08-30 | festival days |
| maharashtra | Free travel for those over 75 | 2022-08-26 | | other |
| maharashtra | Mahila Samman, half fare on all MSRTC buses | 2023-03-17 | | half fare |
| odisha | Rs 5 flat fare for women on LAccMI rural buses | 2023-10-12 | | other |
| odisha | Mukhyamantri Bus Seva 50% concession | not found | | half fare |
| punjab | Free travel for women in government buses | 2021-04-01 | | free, state-wide |
| rajasthan | Women's concession raised from 30% to 50%, ordinary buses | 2023-04-01 | 2023-06-21 | half fare |
| rajasthan | 50% for women on all classes of bus | 2023-06-22 | | half fare |
| rajasthan | Raksha Bandhan free travel (2025 edition) | 2025-08-09 | 2025-08-10 | festival days |
| sikkim | Free for women below the poverty line and the disabled | 2024-09-11 | | other |
| tamil nadu | Vidiyal Payanam, ordinary town buses only | 2021-05-08 | 2026-10-01 | free, local buses only |
| tamil nadu | The same, extended to Nilgiris hill buses | 2024-02-25 | 2026-10-01 | free, local buses only |
| tamil nadu | Vettri Payanam, inter-town buses added | 2026-10-02 | | free, state-wide |
| telangana | Mahalakshmi | 2023-12-09 | | free, state-wide |
| uttar pradesh | Raksha Bandhan free travel (2026 edition) | 2026-08-27 | 2026-08-29 | festival days |
| uttar pradesh | Free travel for women aged 60 and over | 2026-08-28 | | other |
| west bengal | Free travel for women in state-run buses | 2026-06-01 | | free, state-wide |

Points that matter for a before-and-after comparison:

- **Karnataka** free travel began at 1 pm on Sunday 11 June 2023 and **Telangana** at about 1.30 pm
  on Saturday 9 December 2023, so the first day is a part day in both. Both are for women who live
  in the state, on ordinary and express buses, anywhere in the state. Karnataka's order names the
  luxury and air-conditioned classes it leaves out; Telangana's, as reported, names only the four
  classes it covers (Palle Velugu, Express, City Ordinary, Metro Express). Telangana's interstate
  buses are free up to the state border; Karnataka's interstate buses are not covered, except for
  up to 20 km into a neighbouring state on border routes.
  No change in what either covers was found up to December 2026. On 16 December
  2026 Karnataka's Chief Minister said eligibility would be limited to women on the voters' list
  (a plan with no date: https://www.thenewsminute.com/karnataka/karnatakas-shakti-scheme-to-be-limited-to-women-voters-in-the-state).
- **Tamil Nadu** was free on town buses only from 2021. Women could first ride free **between
  towns** on 2 October 2026.
- **Delhi** is city buses only. From 1 October 2026 only Delhi residents holding the card ride free.
- **Andhra Pradesh** left hill ("ghat") roads out on the first day; by 17 August 2025 the Chief
  Minister had directed that they be added. The Tirupati to Tirumala road was covered by 30 August
  2025; its first day was not found.
- **Festival rows** give the one edition that was checked on a page. The Raksha Bandhan free day is
  repeated every year in Haryana, Rajasthan and Uttar Pradesh; the other years were not compiled.
- Half-fare and "other" rows are listed so that those states are not mistaken for clean
  comparison states.

## Start dates that differ between sources, and the one chosen

| Scheme | What sources say | Chosen | Why |
|---|---|---|---|
| Delhi, card made compulsory | 1 Aug 2026, then put back to 16 Aug, 1 Sep, 18 Sep; PTI on 17 Sep 2026 quotes the order: paper tickets "up to September 30", card only "From October 1 onwards"; The Pioneer (5 Oct 2026) says "from September 30" | 2026-10-01 | PTI quotes the order's words; one day apart at most |
| Tamil Nadu, 2021 | order signed Friday 7 May 2021, free "from Saturday"; a later report counts "since May 8, 2021" | 2021-05-08 | worked out from the two, no real conflict |
| Tamil Nadu, Nilgiris extension | two pages dated 26 and 27 Feb 2024 do not print the day; a search summary of another paper says "on Sunday" (25 Feb) | 2024-02-25 | uncertain by a day or two |
| Himachal Pradesh | launch function 30 Jun 2022 (PTI: half fare "henceforth"); High Court report quotes the decision as "with effect from July 1, 2022" | 2022-07-01 | the court report quotes the decision |
| Uttar Pradesh, women 60 and over | cabinet approval 25 Aug 2026; launch function reported 27 Aug; "from August 28" in two reports | 2026-08-28 | first day of free tickets; all women rode free 27-29 Aug anyway (Raksha Bandhan), so the scheme stands alone only from 30 Aug |
| Haryana, HAPPY card | launch 7 Mar 2024; state-wide card distribution 7 Jun 2024, when only 59,708 people held a card | 2024-03-07 | the launch; real use begins around June 2024 |
| Rajasthan, all bus classes | announced 25 May 2023; approved 22 Jun 2023; no source gives the first day it was charged | 2023-06-22 | an approval date, not a confirmed first day |
| Odisha, 50% concession | cabinet approval 7 May 2025; no first day in any source read | left empty | could not be verified |
| Odisha, Rs 5 fare | first six districts 12 Oct 2023; six more 16 Feb 2024; the rest later | 2023-10-12 | first day anywhere; the district-by-district calendar was not compiled |

No disagreement was found for Karnataka (11 Jun 2023), Telangana (9 Dec 2023), Andhra Pradesh
(15 Aug 2025), Punjab (1 Apr 2021), Jammu and Kashmir (1 Apr 2025), Delhi 2019 (29 Oct 2019, printed
in the Economic Survey of Delhi), Maharashtra (26 Aug 2022 and 17 Mar 2023), Kerala (15 Jun 2026),
West Bengal (1 Jun 2026), Tamil Nadu's wider scheme (2 Oct 2026), Assam, Jharkhand or Sikkim.

## Trip counts: what exists

No corporation publishes a regular monthly table that could be reached. What exists is a string of
announcements: opening days, anniversaries and round-number milestones.

| State | Rows | Single days | Period totals | Running totals | Daily averages | From | To |
|---|---|---|---|---|---|---|---|
| karnataka | 56 | 12 | 7 | 37 | 0 | 2023-06-11 | 2026-10-31 |
| telangana | 25 | 6 | 2 | 13 | 4 | 2023-12-09 | 2026-12-16 |
| tamil nadu | 11 | 1 | 1 | 8 | 1 | 2021-05-08 | 2026-10-08 |
| kerala | 11 | 3 | 0 | 4 | 4 | 2026-06-15 | 2026-11-26 |
| andhra pradesh | 10 | 1 | 0 | 9 | 0 | 2025-08-15 | 2026-10-05 |
| delhi | 6 | 0 | 2 | 3 | 1 | 2019-10-29 | 2025-06-30 |
| punjab | 6 | 2 | 2 | 1 | 1 | 2021-04-01 | 2025-10-15 |
| jammu and kashmir | 3 | 0 | 0 | 3 | 0 | 2025-04-01 | 2026-01-31 |
| maharashtra | 2 | 0 | 1 | 1 | 0 | 2023-03-17 | 2025-08-11 |
| uttar pradesh | 2 | 2 | 0 | 0 | 0 | 2026-08-27 | 2026-08-28 |

- **Karnataka** is the fullest: the launch day, 12 and 24 June 2023 and 21 February 2025 as single
  days; calendar months for June (11th to 30th) to November 2023, June 2024 and December 2024; and
  16 running totals for the four corporations together, from the first week to the end of October
  2026 (868.54 crore trips), with the four corporations given separately at five of those dates
  (and Bengaluru's BMTC alone at a sixth).
- **Telangana**: 13 running totals from 20 December 2023 to 16 December 2026 (388 crore trips),
  daily averages for December 2023 to March 2024, six single days in March 2024, and the
  July-September quarters of 2025 and 2026.
- **Tamil Nadu**: running totals at five dates from October 2022 to March 2026 (897.82 crore trips),
  two financial years, Chennai alone at one date, and the first week of the wider scheme.
- **Kerala**: first day, two record days, running totals at the first month, 97 days, 100 days
  and 165 days, and daily averages for four spans.
- **Andhra Pradesh**: first day, first 30 hours, first month, and four later running totals to
  5 October 2026 (100 crore trips); three single-district totals.
- **Delhi**: yearly totals for 2019-20 (from launch), 2021-22 and 2022-23 from the Economic Survey,
  two "so far" figures and one daily average.
- **Punjab**, **Jammu and Kashmir**, **Maharashtra**, **Uttar Pradesh**: a few isolated figures each.

A few reports also give a "before" figure, kept in `note` or `basis` beside the row it came with:
Karnataka, passengers of all kinds 85.84 lakh a day before and 1.17 crore after (July 2025);
Andhra Pradesh, women 9.47 lakh a day before and about 24 lakh after; Kerala, 7,34,693 women on the
Monday before against 13,29,938 on the first free day; Telangana, buses 69% full before and 88% after.

The prepare script prints the average trips per day between each pair of neighbouring running
totals. Most steps are smooth (Karnataka rises from about 57 lakh a day in June 2023 to about 77 to
80 lakh in 2026; Telangana from 27 lakh to about 36 lakh). The steps that are not smooth come from
rounded figures, and these rows should not be used to measure short gaps:

- Karnataka "500 crore" on 14 July 2025 is a celebration figure; the four corporations' own totals
  for that day add to 497.33 crore, which fits the neighbouring dates.
- Telangana 199.60 crore (21 July 2025) against "200 crore" (23 July 2025), and 382 crore
  (9 December 2026) against 388 crore (16 December 2026): both pairs are too close for rounded numbers.
- Tamil Nadu "520 crore" in a minister's speech (reported 4 September 2024) against 570.86 crore
  to 31 October 2024: the 520 was round and already out of date.

## Places reported crowded

| State | Rows | Places | Districts | Crowd report | Temple income | Official claim | Listed | No surge | Reports dated |
|---|---|---|---|---|---|---|---|---|---|
| karnataka | 58 | 31 | 17 | 20 | 5 | 3 | 29 | 1 | 54 of 58 in June-July 2023 |
| andhra pradesh | 17 | 15 | 8 | 8 | 0 | 0 | 9 | 0 | 16 in June-August 2026, 1 in December 2023 |
| telangana | 14 | 7 | 7 | 5 | 0 | 3 | 5 | 1 | December 2023 to April 2024 |
| kerala | 5 | 4 | 4 | 1 | 0 | 4 | 0 | 0 | July 2026 |

- **Karnataka** has the strongest reporting, and it is early: the first full weekend (17-18 June
  2023) brought reports of 1.5 to 2.5 hour queues at Dharmasthala, Kukke Subramanya, Udupi, Kollur,
  Kateel and Horanadu, extra buses from Bengaluru, and crowds for Chamundi Hill, Nanjangud and Male
  Mahadeshwara Hills. Districts with the most rows: Dakshina Kannada 13,
  Mysuru 9, Chamarajanagar 8, Udupi 5.
- **Temple income** rows compare offerings for 11 June to 15 July 2023 with the same dates of 2022
  (state temple department figures in the press). Chamundi Hill rose from Rs 48 lakh to Rs 3.63
  crore; Kukke Subramanya did not change (Rs 11.13 crore to Rs 11.16 crore).
- **Andhra Pradesh**: every report found is from June to August 2026, ten to twelve months after
  the scheme began. No report from August to October 2025 naming a temple town was found. Nine of
  the 16 rows are places only listed, and two are marked `weak`.
- **Kerala**: hill and forest spots (Ponmudi, Malakkappara, Gavi, Nelliampathy), mostly from one
  government progress report saying buses to them carried over 30% more passengers.
- **None found** for Delhi, Punjab, Jammu and Kashmir, Tamil Nadu, Maharashtra, West Bengal,
  Himachal Pradesh or Rajasthan. For those the searches found only reports of crowded buses, cost
  and bus shortages, not of visitors at a named place.
- A row is a **report**, not a measurement. Newspapers go where the story is, so places with no row
  are not shown to have had no crowd, and `listed` rows are weak evidence.

## What could not be found or verified

- The government orders themselves (Karnataka, Telangana, Tamil Nadu, Punjab, Andhra Pradesh,
  Jammu and Kashmir). Dates and rules are as reported in the press.
- Any regular monthly series from a corporation's own site, for any state. Karnataka gave only
  "between 18 crore and 19 crore" a month for December 2023 to May 2024, so those months have no row.
- Trip counts by district or bus depot. Only three Andhra Pradesh district totals were published.
- Karnataka figures for mid-2026 seen only on sites that copy without naming a source (660 crore
  in January 2026; 726 crore; 763 crore to the end of May 2026) were left out.
- Delhi yearly totals for 2020-21 and for 2023-24 onwards; Tamil Nadu yearly totals for 2022-23 to
  2024-25; any state-wide yearly count for Maharashtra; any count at all for Himachal Pradesh,
  Rajasthan, West Bengal or the Uttar Pradesh scheme for women over 60.
- First days for: Odisha's 50% concession; Rajasthan's all-classes concession; the Tirupati to
  Tirumala hill road in Andhra Pradesh; Tamil Nadu's Valparai and Kodaikanal hill buses; the rule
  limiting Himachal Pradesh's half fare to residents with a card (decided in mid-2025).
- Whether Assam's pink buses still run.
- Figures that disagree, left as they are and flagged in `basis`: Punjab "about 21 crore" trips for
  2022-23 to 15 October 2025 cannot be squared with "nearly 11 crore" in 2023-24 alone (the first
  seems to leave out one of the three bus undertakings). Delhi's 2022-23 total is 45.41 crore by
  adding the survey's two figures and 45.44 crore in press reports.
- Figures seen and judged to be misprints, not entered: Andhra Pradesh "4.29 crore journeys" in
  eight months (PTI, 18 February 2026; a week later the minister said 47 crore); Tamil Nadu "over
  684 million" (8 May 2025) and "36.5 crore trips in April" for Chennai.

## States and union territories with no scheme row

Uttarakhand (free travel for women aged 60 and over announced 28 August 2026, no start found;
otherwise festival days only, seen in search summaries), Chhattisgarh, Gujarat, Goa (a half-fare proposal of June 2025, not started), Puducherry
(announced in the March 2023 budget; still "considering a proposal" on 2 October 2026:
https://www.dtnext.in/news/national/puducherry-government-mulls-free-bus-travel-for-women),
Chandigarh (a Raksha Bandhan free day on local buses only), Ladakh, Arunachal Pradesh, Manipur,
Meghalaya, Mizoram, Nagaland, Tripura, Andaman and Nicobar Islands. Lakshadweep and Dadra and Nagar
Haveli and Daman and Diu were not searched separately; neither appears in any round-up read.
"None found" means a search turned up nothing, not that a small local concession cannot exist.

## Sites that refused or could not be reached (not used)

- Refused the reader (HTTP 403): deccanherald.com, business-standard.com, inkl.com, pressreader.com,
  data.opencity.in, newsbytesapp.com, magzter.com, lokmattimes.com, myscheme.gov.in,
  thestatesman.com, punekarnews.in, heraldgoa.in, avenuemail.in, indiatvnews.com, 5dariyanews.com,
  royalpatiala.in. thehindu.com is closed to the search tool.
- No answer from this machine: every `karnataka.gov.in` site tried (ksrtc, mybmtc, nwkrtc, kkrtc,
  transport), punjabroadways.punjab.gov.in, sswcd.punjab.gov.in, finance.punjab.gov.in,
  cms.tn.gov.in (Tamil Nadu transport policy notes), dipr.jk.gov.in, ct.odisha.gov.in,
  information.ladakh.gov.in.
- Page gone or empty: udayavani.com English articles (410), latestly.com (502), one page each on
  nilgiris.nic.in, uniindia.com and safirnews.in (404), en.vikaspedia.in and tirupatiofficial.com
  (page text does not load in the reader).

None of these was approached again by another route. Where a note says "search summary only", the
fact was seen in a search result and the page itself was not read; no date or count in the tables
rests on a search summary alone, except the Nilgiris day of the week noted above.

## Caveats

- The counts are **claims by governments and corporations**, mostly made at celebrations. They
  count tickets issued, including to commuters and schoolgirls on their usual trips; they say
  nothing direct about how many extra journeys were made, or where to.
- Free travel changes who pays, not only who travels: many of these trips would have been made
  anyway.
- Some crowds had a second cause. Karnataka's first full weekend included a new-moon festival day
  (18 June 2023), and Andhra Pradesh's August 2026 temple reports are from the Sravana festival
  month. Both draw temple crowds in any year.
- The district of a place is where the place is, not where its visitors came from or where they
  spent money on the way.
- Telangana's bus corporation was renamed from TSRTC to TGSRTC in 2024; it is one body and one series.
