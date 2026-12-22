# Road openings in India, January 2019 to November 2026 (compiled by hand)

A list of new expressways, bypasses, ring roads, big bridges and highway tunnels, with the day each
stretch was opened to traffic and the districts it touches. It was built for one test: when a new road
opens, the districts it serves should gain people passing through and the towns on the old road should
lose them.

**Compiled blind.** Nobody who worked on this list opened any PhonePe figure while doing it. The rows
were fixed on 21-22 December 2026, before any comparison with payment data. Do not drop or re-date a row
after looking at payments; if a row is wrong, correct it from a road source and say so here.

## Files

| file | what it holds |
|---|---|
| `openings.csv` | 158 opened stretches on 105 roads, one line per stretch (a road opened in phases has one line per phase) |
| `districts.csv` | 395 lines, one per stretch and district, with the district's PhonePe Pulse label and map polygon |
| `checks.csv` | per stretch: number of district lines by role, and whether its districts touch on the map |
| `undated.csv` | 33 stretches that seem to be open but for which no usable opening date was found; not in `openings.csv` |
| `left_out.csv` | 7 rows found and deliberately left out, with the reason |
| `hand_openings.csv`, `hand_districts.csv` | the tables as typed, with everyday district names. **Edit these**, then run the prepare script |
| `sources_rows.csv` | the 66 Wikipedia pages saved under `raw/` (address, day saved, size, hash) |
| `raw/` | those pages; not kept in the repository (see `.gitignore`) |

`analysis/prepare_highway_openings.py` checks the two hand tables and writes `openings.csv`, `districts.csv`
and `checks.csv`. `analysis/fetch_highway_openings.py` saves the Wikipedia pages again.

## Columns

`openings.csv`

- `stretch_id`: short name used to join the two tables, for example `samruddhi_2`.
- `road`, `stretch` (from - to), `length_km` (blank for 3 short pieces whose length was not found).
- `opened`: the day ordinary traffic was allowed on. `date_precision` says how well it is known:
  - `day` (119 rows): a source gives the day. Often this is the day of the ceremony; the `note` says so
    when traffic is known to have started on another day or when sources differ by a day.
  - `month` (29 rows): only the month is known. Written as the 15th.
  - `on_or_before` (10 rows): the day shown is the first day the road is known to have been open
    (usually the day tolls began, or the first press report). Traffic started earlier; how much
    earlier is not known.
- `kind`: greenfield expressway / bypass or ring road / major bridge or sea link / tunnel on a highway.
  "Greenfield expressway" is used loosely for any new access-controlled or new-alignment road; "bypass or
  ring road" also covers four-laning projects whose new parts are town bypasses.
- `tolled_from`: day tolls began, when found (27 rows). Blank means not found, not "free".
- `source_url`: one or two addresses for the date. `note`: what the sources say and what is in doubt.

`districts.csv`

- `state`, `district`: PhonePe Pulse labels. `polygon_name`: the map district used as the unit of analysis
  (some newer Pulse districts share the polygon of the district they were carved from).
- `opened`, `date_precision`, `kind`: copied from the stretch.
- `role`:
  - `served`: the new road runs through the district and has an entry or exit there.
  - `terminal`: a city or district at an end of the stretch.
  - `bypassed`: a town or district on the old route that the new road takes through traffic away from.
- `expected`: `up`, `down` or `unclear`. This is the direction the idea predicts, written down in advance. It
  is not evidence. `unclear` is used where the prediction is weak, for example a ring road around a big city.
- `evidence`: `source` when a page says something about traffic or trade at that place (the `basis` gives a
  quote or paraphrase and the address); `geometry` when the role is read off the route and nothing more (the
  `basis` then starts with "geometry only").
- `source_says` (only where `evidence` is `source`): what kind of statement the source makes.
  - `trade`: it reports business, jobs, takings or visitor numbers there after the opening.
  - `traffic`: it reports that vehicles did move to or away from the place after the opening.
  - `routing`: it only says vehicles can now avoid or reach the place. This is a statement of purpose
    or a forecast, not an observation.
- `other_roles_same_polygon`: other roles the same polygon has for the same stretch. A town bypass usually
  lies inside the district of the town it bypasses, so the same polygon is often both `bypassed` and `served`.
- `new_road_in_same_district` (bypassed lines only): `yes` when the new road itself runs inside the same
  polygon, so the traffic still crosses the district and only the town is avoided; `no` when the new road
  does not enter the polygon, so the district as a whole loses the through traffic; `unsure`. It is `yes`
  automatically when the polygon also has a served or terminal line (71 lines); the other 26 values are my
  own reading of the route, with no source.
- `town`: the place inside the district that the line is about.

## Counts (printed by the prepare script)

| year | stretches | km | terminal | served | bypassed |
|---|---|---|---|---|---|
| 2019 | 9 | 237 | 5 | 7 | 6 |
| 2020 | 6 | 81 | 4 | 4 | 3 |
| 2021 | 16 | 619 | 7 | 21 | 11 |
| 2022 | 18 | 1,398 | 10 | 33 | 14 |
| 2023 | 20 | 1,498 | 7 | 32 | 13 |
| 2024 | 28 | 968 | 19 | 27 | 10 |
| 2025 | 31 | 866 | 19 | 36 | 18 |
| 2026 | 30 | 1,720 | 26 | 41 | 22 |
| all | 158 | 7,387 | 97 | 201 | 97 |

| role | lines | expected up | down | unclear | with a source | geometry only |
|---|---|---|---|---|---|---|
| terminal | 97 | 74 | 0 | 23 | 13 | 84 |
| served | 201 | 109 | 2 | 90 | 18 | 183 |
| bypassed | 97 | 0 | 65 | 32 | 46 | 51 |

| what the source reports | terminal | served | bypassed |
|---|---|---|---|
| trade | 4 | 7 | 13 |
| traffic | 3 | 1 | 10 |
| routing | 6 | 10 | 23 |

| bypassed lines | all | expected down | down with a source |
|---|---|---|---|
| new road runs in the same polygon | 86 | 58 | 31 |
| new road does not enter the polygon | 9 | 5 | 4 |
| not sure | 2 | 2 | 0 |

By kind: 66 bypass or ring road, 60 greenfield expressway (26 of them 50 km or longer), 20 bridges, 12 tunnels.
The 395 lines cover 199 Pulse districts on 192 polygons in 24 states and territories.

## Which lines are the real tests

Most lines are weak tests, and it is better to say so before anyone looks at payments.

- **Strongest "bypassed" set: 12 lines** with `role = bypassed`, `expected = down` and `source_says = trade`.
  They come from 8 openings: the Bengaluru-Mysuru bypasses (Ramanagara and Channapatna, Maddur, Mandya), the
  Delhi-Mumbai Expressway's Sohna-Dausa stretch (Nuh, and the old Delhi-Jaipur road through Rewari,
  Kotputli-Behror and Jaipur district), the Thalassery-Mahe bypass (Mahe fuel pumps), the Banihal bypass, and the
  Delhi-Dehradun Expressway (Saharanpur roadside dhabas, Meerut's NH-58 strip, Haridwar hotels).
  For the old Delhi-Jaipur road the source speaks of the corridor and does not name the towns.
- A further 8 bypassed lines have a source saying vehicles really did leave (`source_says = traffic`).
- The other 23 sourced bypassed lines only say that vehicles *can* now avoid the town (`routing`), and 51 rest
  on the route alone. Treat these as the idea's prediction, not as known cases.
- **86 of the 97 bypassed lines are in a polygon where the new road itself runs** (71 because the polygon
  also has a served or terminal line, 15 by my reading of the route). District totals cannot tell a town from
  the bypass around it, so for these lines a fall in the town may be made up elsewhere in the same district. Only 9 bypassed lines are in polygons the new road does not enter (5 expected down: Rewari and
  Jaipur for Delhi-Mumbai; Meerut, Muzaffarnagar and Haridwar for Delhi-Dehradun). Bengaluru-Mysuru is the
  known exception to this worry: the expressway runs through Ramanagara and Mandya districts, yet trade on the
  old road fell, because the new road has almost no exits or stops there.
- `expected` on geometry-only served and terminal lines was set by four different helpers and is not uniform
  (one wrote `up` for most served districts, others wrote `unclear`). For served and terminal lines the fairest
  test set is by rule, not by that column: for example all served and terminal lines of greenfield
  expressways of 50 km or more.
- One sourced line runs against the idea and is kept: after the Mumbai-Pune Missing Link the only report
  found describes a tourist rush in Lonavala, not a loss (`expected = unclear`).

## How the list was made

1. Wikipedia's "Expressways of India" list, the Maharashtra and West Bengal expressway lists and 63 articles on
   single roads, bridges and tunnels were saved with `analysis/fetch_highway_openings.py` and read in full.
   (The page "Expressways in Uttar Pradesh" does not exist.) This gave the candidate roads.
2. The country was split into five regions (Uttar Pradesh, Uttarakhand and Delhi; Haryana, Punjab, Rajasthan
   and Gujarat; the east, centre and hills; Maharashtra and the south; the Bengaluru-Mysuru road by itself).
   For each, the press and government pages were searched road by road, in English and, where useful, in Hindi, Marathi and
   Malayalam: opening day, first toll day, and any report of trade or traffic
   rising or falling. Four of the regions were searched by helper agents working to the same written rules.
3. The pieces were merged, duplicates between regions removed (Dwarka Expressway Haryana section,
   DND-Jaitpur link, the Sonipat spur of Delhi's UER-II), and every district name matched to a Pulse label.

Pages were read through a web search tool and a page reader. They were not saved; the address is beside
each row. **In the notes of 91 of the 158 stretches some fact, often the date itself, was read only from the
text a search engine showed for a page and not from the page**, mostly because the site refuses automated
readers. The note says so each time. 6 stretches rest on a Wikipedia page alone.

## Checks run

- Every stretch has a date inside 1 January 2019 - 30 November 2026, a source address, an allowed `kind` and
  `date_precision`; month-only dates are on the 15th; every stretch has at least one district line; no
  district has the same role twice for one stretch. The prepare script refuses to write if any of this fails.
  Result: 0 problems.
- District names matched to Pulse labels: **0 unmatched** (395 lines). One alias was needed beyond spelling:
  "Bengaluru North" is the 2025 name of Bengaluru Rural, which Pulse still calls `bengaluru rural district`.
  Ramanagara district is `bengaluru south district` in Pulse.
- Do a stretch's districts touch on the map? Yes for 156 of 158. The two that do not are as expected: the
  Mumbai Trans Harbour Link (Mumbai and Raigad face each other across the harbour) and the third Delhi-Dehradun
  stretch (its Delhi end is joined to Baghpat through Ghaziabad, which belongs to the stretch opened earlier).
- Dates against the saved Wikipedia pages (83 stretches have a page): the day is printed in the page for 40;
  only the month matches for 21 (mostly a ceremony one day before the public opening, or month-only rows);
  neither for 22 (phases Wikipedia does not describe, such as the single Bengaluru-Mysuru bypasses and the
  later Coastal Road pieces). 75 stretches have no saved page.
- No route map was used. OpenStreetMap's query service disallows automated use of its address in robots.txt,
  so it was not called. Which districts a road serves comes from the sources and route descriptions only.

## What is weak

- **Ceremony or traffic?** The notes of 33 stretches warn that the date is a ceremony, a toll start or a
  "fit for commercial operation" date and that traffic may have begun earlier or later. Trial openings count
  as openings here (for example DND-Jaitpur, Chittoor-Thatchur, Pataudi).
- **Informal openings** with no announcement: Bengaluru-Chennai Karnataka section (first report 9 Dec 2024),
  the Bengaluru Satellite Town Ring Road, Ahmedabad-Dholera (in unofficial use from December 2025, "testing"
  from February 2026, ceremony 31 March 2026).
- **Roads that shut again**: Jalgaon bypass (bridge collapse, August 2026, traffic back in the city), Karwar
  tunnels (shut July-October 2023), Kanpur-Lucknow (toll suspended from 5 August 2026 after damage), the
  Khammam-Devarapalli road (opened and shut in January 2026 before the April opening).
- **Partial openings** counted as one event: one carriageway only for the Vijayawada West Bypass (January 2026),
  Varanasi Ring Road package 2, the first Kashedi and Kuthiran tubes, the first New Zuari arm.
- **Urban roads** asked for by name but unlikely to move people between districts: Mumbai Coastal Road (5 rows),
  JP Ganga Path in Patna (4), Dwarka Expressway, UER-II, Sohna elevated road. All `unclear`.
- **Widenings**: Delhi-Meerut packages rebuild the old NH-9; Lucknow-Sultanpur, Patna-Gaya-Dobhi,
  Solapur-Vijayapura and several Tamil Nadu and Telangana rows are four-laning projects with new bypasses.
- Lengths are as reported; a few are my subtraction of one reported length from another (the note says so).

## Roads without a row

- `undated.csv` (33): open or probably open, but no usable date. Among them: Delhi-Mumbai Lalsot-Kushtala
  (opened between September 2023 and May 2024), the Gujarat section of Amritsar-Jamnagar (open and tolled
  before July 2025), Nagpur Outer Ring Road, three Ujjain-Garoth and Jabalpur pieces, NH-161 in Telangana,
  several Andhra Pradesh and Tamil Nadu bypasses, and the Warangal bypass (its only date was in search text
  quoting a parliamentary site this project does not use).
- `left_out.csv` (7): the second Koilwar bridge (two rows; same crossing as the old bridge), Nechiphu tunnel,
  two sets of tunnels on the Mandi-Kullu road (trial only, or announced and not confirmed), and two rows that
  duplicated another region's row.
- **Not open by 30 November 2026**, so no row: Raipur-Visakhapatnam Expressway (no section open; targets
  December 2026 to March 2027, https://www.thedailyjagran.com/india/raipur-visakhapatnam-expressway-likely-to-be-completed-by-march-2027-these-tribal-districts-to-get-massive-benefits-10317883);
  the Tamil Nadu part of Bengaluru-Chennai; the Maharashtra part of Delhi-Mumbai (Talasari-Virar, no report
  of public traffic) and its Navsari-Valsad packages; Delhi-Amritsar-Katra beyond its Haryana section and one Punjab package;
  Amritsar-Bathinda; the Saharanpur-Haridwar spur; Ambala-Shamli; Kanpur and Pune ring roads; Amas-Darbhanga;
  Zojila; the northern Mumbai Coastal Road.
- **Before the window**: Western Peripheral (KMP) Expressway, Kundli-Manesar (19 November 2018; Wikipedia's
  list says 2019), Eastern Peripheral Expressway and the Delhi part of Delhi-Meerut (May 2018), Bogibeel
  bridge (December 2018), Varanasi Ring Road phase 1 (November 2018).
- **Widenings of an existing road, not new roads**: Raipur-Bilaspur, Kalyani and Durgapur expressways,
  JNPT road, Delhi-Panipat, Aligarh-Kanpur and others.

## What may have been missed

- Small town bypasses opened as part of highway widening. Many open with no press report of the day.
  Coverage is thinnest in Tamil Nadu, Andhra Pradesh, Telangana, Kerala and interior Karnataka, where the
  helper's search allowance ran out part-way, and in Haryana, Punjab, Rajasthan and Gujarat, where the
  planned sweep of town bypasses was not done; four searches I ran afterwards found approvals and plans
  (Hisar, Jind, Palanpur, Bhuj, Sikar) and no opened bypass with a date.
- Bridges built by state public works departments (Kosi, Gandak, Sone, Mahanadi, Narmada, Chambal, Ganga).
- Border-road tunnels and bridges in Arunachal Pradesh, Sikkim and Ladakh beyond Sela and Sisseri.
- Mumbai-Goa highway town bypasses in Ratnagiri and Sindhudurg, and smaller Maharashtra four-laning projects.
- Reports of lost trade on old roads beside the Samruddhi Mahamarg, the Mumbai Trans Harbour Link, the
  Purvanchal, Bundelkhand and Ganga expressways and Amritsar-Jamnagar: searched for, none found, so those old
  towns are either absent or marked `geometry`. Absence of a report is not evidence that trade held up.
- Toll start days: found for 27 stretches only.

## Sources, terms and refusals

- Wikipedia (Wikimedia Foundation), https://en.wikipedia.org/wiki/Expressways_of_India and 65 further article
  pages listed in `sources_rows.csv`, saved 22 December 2026. Text is under CC BY-SA 4.0. Its robots.txt
  allows `/wiki/` pages to ordinary clients and disallows `/w/` and `/api/`, which were not used. The fetch
  script waits 6 seconds between pages and checks robots.txt for each address.
- Client name: the first page and robots.txt were fetched by hand as `research-data-fetch/1.0`. Wikipedia's
  robots.txt has a rule for an offline-copying program called "Fetch", and Python's robots parser applied that
  rule to any name containing "fetch", so the script identifies itself as `research-data-reader/1.0`. The
  name was changed to stop a false match, not to get past a refusal: both names get the same pages.
- Press and government pages: about 105 sites, most often The Tribune, DeshGujarat, Free Press Journal, Daily
  Jagran, Amar Ujala, The News Minute, Swarajya, The Hans India. Only dates, lengths and short quotes or
  paraphrases are kept, each with its address. No page was copied.
- Sites that refused automated reading (not retried, not got around; where their address stands beside a row,
  the fact came from search-result text and the note says so): deccanherald.com, business-standard.com,
  pib.gov.in, pmindia.gov.in, lokmattimes.com, inkl.com, team-bhp.com, housing.com, indiatvnews.com,
  thestatesman.com, telegraphindia.com, pressreader.com, newsbytesapp.com, magzter.com, 99acres.com,
  5dariyanews.com, wikiwand.com, ap7am.com, munsifdaily.com; and pages that failed for other reasons at
  latestly.com, tradebrains.in, newsminimalist.com, zeenews.india.com, dailypioneer.com, thecsrjournal.in,
  dailyexcelsior.com, rsdebate.nic.in. megaproject.com returned headlines only.
- **A slip to record.** My written rules for the helpers did not repeat the list of sites this project does
  not use. Two helpers each tried to open one address on eparlib.sansad.in (parliamentary replies), which is
  on that list. Both requests timed out and nothing was read from the site. The one row that leaned on a
  search-result line quoting it (Warangal bypass) was moved to `undated.csv` and the address removed.
- No login, key or paid source was used. Nothing was installed.

## To rebuild

```
python3 -I analysis/fetch_highway_openings.py      # only to save the Wikipedia pages again
python3 -I analysis/prepare_highway_openings.py    # checks the hand tables, writes the three output tables
```

The search itself cannot be re-run by script; the hand tables are the record of it.
