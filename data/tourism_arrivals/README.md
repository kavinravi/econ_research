# Tourist arrivals by district (state tourism publications)

Retrieved 2026-12-19 and 2026-12-20. Only three states could be collected; the Ministry of Tourism state table and the ASI monument table were **not** obtained (see *Not obtained*). The tables are in the repository, so `test_visitors.py` runs from a clone. The original PDFs (`raw/`) are not: `fetch_tourism_arrivals.py` downloads them again and `sources_rows.csv` lists each address and hash (see *Sources and terms*). Rebuilding from the downloads on 20 December 2026 gave byte-identical tables.

## Files

| File | Content |
|---|---|
| `district_period.csv` | 929 rows. One row per state, place, year and month; `month` is blank on yearly rows. Monthly and yearly rows for the same place and year both exist for Kerala 2017–2019, so filter on `month` before summing. |
| `state_year.csv` | 24 rows. State totals **as printed by the three state publications**, 2017 onward. It is not the Ministry of Tourism all-states table. |
| `district_crosswalk.csv` | Source district name to PhonePe Pulse label, from `match_districts` (61 exact, 10 by alias, none fuzzy, none unmatched). |
| `sources_rows.csv` | One row per downloaded file: URL, date, bytes, SHA-256. |
| `raw/` | The 14 PDFs as downloaded (21 MB). |

Columns of `district_period.csv`: `state, source_place, place_kind (district | destination), pulse_district, year, month, domestic_visits, foreign_visits, source_file, note`. For a destination, `pulse_district` is the district it lies in and `note` names it.

Rebuild: `.venv/bin/python analysis/fetch_tourism_arrivals.py`, then `.venv/bin/python -I analysis/prepare_tourism_arrivals.py`. The parser compares 43 column sums with the totals printed in the PDFs and stops on any difference; all 43 agree. No table was transcribed by hand.

## Coverage

| State | Unit | Frequency | Years | Rows | Pulse districts |
|---|---|---|---|---|---|
| Kerala | 14 districts | monthly | 2017 (foreign only), 2018–2019 (domestic and foreign) | 504 | 14 of 14 |
| Kerala | 14 districts | yearly | 2017–2025 | 126 | 14 of 14 |
| Uttarakhand | 28 destinations | yearly | 2017–2024 | 224 | 13 of 13 (every destination assigned to a district) |
| Tamil Nadu | 37 or 38 districts | yearly | 2020 and 2022 only | 75 | 38 of 38 |

No state gave district-by-month figures after 2019.

## Sources and terms

- **Kerala.** Department of Tourism, Government of Kerala, *Kerala Tourism Statistics*, listed at <https://www.keralatourism.org/touriststatistics/>. The 2017, 2018 and 2019 editions are full books with district-by-month tables; from 2020 the department posts a five- to seven-page summary with one district table for the year. District totals for 2017–2019 are read from the ten-year tables of the 2019 book. **Terms:** the site's copyright page says "All rights reserved. No part of this website may be reproduced ... without the written permission of the publisher and copyright owner" (Text © Department of Tourism, Government of Kerala). The PDFs are therefore not copied here; ask the department before redistributing them. The tables in this folder are counts compiled from them, kept so that the results can be rebuilt: credit the department as the source.
- **Uttarakhand.** Uttarakhand Tourism Development Board, *Tourist Statistics of Major Tourist Destinations*, three PDFs under <https://uttarakhandtourism.gov.in/> (2000–2020, 2021–2023, 2024). Open download. No licence statement is printed in the PDFs, and the site's copyright page could not be read (it is drawn by script).
- **Tamil Nadu.** Department of Economics and Statistics, *Statistical Hand Book of Tamil Nadu*, chapter 40 Tourism, editions 2020-21 and 2022-23, under <https://des.tn.gov.in/>; the tables cite the Commissioner of Tourism, Chennai. Open download. Licence not checked: the site's policy page timed out.

## How current

Kerala: calendar 2025 (the file name carries an upload stamp of May 2026). Uttarakhand: calendar 2024 (upload stamp April 2025). Tamil Nadu: district table for 2022 (hand book 2022-23, in a July 2025 upload folder); state totals to 2023.

## Definitions

- A "visit" is not a person. The Kerala books say the figures are arrivals, so one person making several trips is counted each time; they are compiled from accommodation units (the books list the units "from where data is collected" and say houseboats are incompletely covered).
- Uttarakhand and Tamil Nadu do not print a definition. Their totals include pilgrim centres and are far larger per resident than Kerala's (Haridwar alone is 34.9 million of Uttarakhand's 59.4 million in 2024; Tamil Nadu reports 219 million visits in 2022), so levels are not comparable across states. Compare changes within a state.
- `domestic_visits` is the column the source calls Domestic or Indian; `foreign_visits` is Foreign or Foreigner.

## Known breaks and caveats

- **2020–2021.** Lockdowns: Kerala domestic visits fell 73% in 2020. The Tamil Nadu table notes no arrivals from April to August 2020.
- **Kerala wording.** "Arrivals" up to 2021, "visits" from 2022. The 2025 trend table reprints the earlier years unchanged, so no restatement is visible.
- **Kerala 2017 by month.** The 2017 book prints the district-by-month table for foreign tourists only, so `domestic_visits` is blank on those rows.
- **Uttarakhand units.** The 28 rows are destinations, several per district (Dehradun, Rishikesh and Mussoorie are all in Dehradun district; six rows are in Chamoli). Sum `domestic_visits` by `pulse_district` and year for a district figure. Corbett National Park is assigned to Nainital though the park extends into Pauri Garhwal and Almora. The "Kotdwar" row includes Swargashram and Chilla. The 2018–2020 page labels all nine columns "Indian"; the columns are Indian, Foreigner, Total, as on every other page (Indian + Foreigner = Total holds on each row). Destination names are spelled as in the 2024 table.
- **Uttarakhand state total.** `state_year.csv` gives the printed Total row, which is the sum of the 28 destinations.
- **Tamil Nadu districts.** 37 districts in 2020 and 38 in 2022 (Mayiladuthurai appears in 2022). Spellings differ between editions (`Villupuram`/`Viluppuram`, `Thoothukkudi`/`Thoothukudi`); `source_place` keeps the printed spelling and `pulse_district` joins them. Several districts move sharply between the two years (Cuddalore 7.8 million to 1.7 million), which the source does not explain.

## Not obtained

- **Ministry of Tourism state-by-year table and ASI ticketed-monument table.** `tourism.gov.in` answered HTTP 403 to the download script. The same figures were looked for at two other publishers: `pib.gov.in` also answered 403, and `rbidocs.rbi.org.in` (RBI Handbook of Statistics on Indian States, tables 13 and 178) returned a JavaScript bot challenge instead of the PDF. None was pursued further. `monuments_year.csv` was therefore not created. The exact URLs are in the `REFUSED` list of `analysis/fetch_tourism_arrivals.py` for download by hand.
- **Did not answer from this network (connection timed out or no route):** Himachal Pradesh (`himachaltourism.gov.in`), Rajasthan (`tourism.rajasthan.gov.in`), Odisha (`dot.odisha.gov.in`), Uttar Pradesh (`uptourism.gov.in`), Tamil Nadu tourism department (`tamilnadutourism.tn.gov.in`; a web search shows a 2024 district table there), Gujarat (`commissionertourism.gujarat.gov.in`; described elsewhere as a monthly top-ten-districts table), Madhya Pradesh (`tourism.mp.gov.in`), West Bengal (`wbtourism.gov.in`), Jammu and Kashmir (`tourism.jk.gov.in`). The Maharashtra and Andhra Pradesh tourism host names did not resolve. These are the states most likely to hold district-by-month series (Himachal Pradesh, Rajasthan), so they are worth retrying from a network inside India.
- **Telangana.** `tourism.telangana.gov.in` presents a certificate chain that cannot be verified; not downloaded.
- **Parliament replies.** Web search results point to a Lok Sabha reply of 27.03.2025 (unstarred question 3180) with a district table for Uttar Pradesh, 2022 and 2023, and a Rajya Sabha reply of 20.03.2025 with one for West Bengal. Neither was opened: the old `rsdebate.nic.in` links now redirect to `sansad.in`, and its question search was not queried.
- **Nothing usable found:** Goa (press notes with state totals only), Karnataka (state totals only), Sikkim (no statistics link on the site's front page).
- **Other years for Tamil Nadu.** Other editions of the hand book exist but their index page timed out.
