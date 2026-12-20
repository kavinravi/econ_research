# Mass gatherings and pilgrim counts

Hand-compiled calendar of large gatherings and published pilgrim counts, for testing whether a
gathering lifts PhonePe transactions in its host district in the quarter it happens. Compiled by
web research on 19 December 2026. Nothing here is downloaded in bulk; each row carries the URL the
figure or date was taken from.

## Files

- `events.csv` — gatherings that do **not** fall in the same calendar quarter every year: the Kumbh
  cycle (2019, 2021, 2025, and the announced 2027 and 2028 editions), each Medaram Jatara, the river
  Pushkaram of each year where a host district could be named, the 2018 Mahamastakabhisheka, the
  2028 Mahamaham, one-off openings (Ram temple, Kashi Vishwanath corridor, Mahakal Lok, Statue of
  Unity), each Ajmer Urs, and one large one-off Tablighi gathering. One row per event and host
  district. `attendance` is blank where no figure was published.
- `pilgrim_counts.csv` — annual pilgrimages and visitor series, 2017 to 2026: Char Dham by shrine,
  Amarnath, Vaishno Devi, Tirumala, Sabarimala, Kanwar Yatra, Puri Rath Yatra (dates), Ganga Sagar,
  Magh Mela, Pushkar Fair (dates), Shirdi, Pandharpur, and yearly visitors for Ayodhya, Kashi
  Vishwanath, Ujjain and the Statue of Unity. `month` is filled only for a single-month figure;
  `period_start` and `period_end` give the season or counting window where known.
- `../../analysis/prepare_mass_gatherings.py` — holds the rows and writes both CSVs. It checks that
  every `pulse_state` + `pulse_district` pair is a real PhonePe Pulse label and that dates parse.
  Edit the rows there and re-run rather than editing the CSVs.

`pulse_state` and `pulse_district` are the PhonePe Pulse labels (lower case). Where the host
district is recent, the note names the parent: Mulugu (from Jayashankar Bhupalpally, Feb 2019),
Tirupati (from Chittoor, Apr 2022). Prayagraj, Ayodhya and Ahilyanagar are renames of Allahabad,
Faizabad and Ahmednagar.

## How the numbers were sourced

Official pages were preferred, then All India Radio / Doordarshan, then wire copy in newspapers.
In practice most official sites either do not publish a series or refused automated access, so the
majority of figures are official numbers as quoted in the press. The `basis` /
`attendance_basis` column says which. Many rows were read from search-result text without opening
the page; those say so in `note`. Rows whose note starts with or contains UNCERTAIN, CONFLICT,
PARTIAL, CUMULATIVE or DATES NOT CONFIRMED need care before use.

Sites that refused automated access (HTTP 403) and were not pursued: `maavaishnodevi.org` (Shrine
Board yatra statistics, including the monthly table), `business-standard.com`, `tourism.gov.in`.
Their URLs appear only where the figure was visible in search results.

## How reliable the attendance claims are

- **Kumbh, Magh Mela, Ganga Sagar, Kanwar, Medaram**: administrative crowd estimates, usually
  cumulative "holy dips" or arrivals, not unique people, with no published method. They are good for
  dating an event and for a rough order of magnitude. They are not comparable across years: the
  Prayagraj claims went from about 23 crore (2019) to 66 crore (2025), Magh Mela 2026 is put at 22
  crore, and Ganga Sagar claims went from 30 lakh to one crore in five years.
- **Tourism-department city totals (Ayodhya, Ujjain)**: count visits, include day visitors and
  double counting, and rose several-fold in two years. Use the timing, not the level.
- **Shrine counts with registration or ticketing** are the trustworthy ones: Vaishno Devi (Shrine
  Board yatra slips), Amarnath (registered yatris), Kedarnath and the other Char Dham shrines
  (registration since 2022, temple-committee counts before), Tirumala (darshan tokens), Sabarimala
  (virtual queue), Statue of Unity (tickets).

Best series for year-to-year comparison: Vaishno Devi 2017-2025, Amarnath 2017-2026, Kedarnath
2018-2026, Statue of Unity 2018-2024. Badrinath is solid for 2018-2022 and 2024 only.

## Known gaps and uncertain rows

- Char Dham: opening and closing dates are filled only for 2024-2026 (plus a few closings); earlier
  years are blank. No Gangotri, Yamunotri or Hemkund totals before 2022 (one 2019 Yamunotri figure).
  Badrinath 2023-2025 has conflicting figures; 2025 is left blank. No monthly counts were found.
- Vaishno Devi monthly statistics exist on the Shrine Board site but could not be read.
- Tirumala: only 2021, 2022 and 2024 yearly totals and two monthly figures; no 2017-2020, 2023, 2025.
- Sabarimala: nothing before 2021-22; counts are to different cut-off dates.
- Kanwar: no 2018-2019 figures; the 2024 row's year is inferred.
- Ajmer Urs: dates for 2019, 2020, 2021 and 2024 were not confirmed and are blank; 2018 start is
  derived from the government holiday list; December 2025 and 2026 rows use the flag-ceremony date.
  Almost no attendance figures exist.
- Medaram 2026: three different figures (80 lakh, 1.5 crore, 2.5 crore); dates not re-verified.
  Start dates for 2018, 2022 and 2024 are inferred from the four-day length and the reported close.
- Pushkaram not compiled because the bathing is spread over many districts or no host could be
  sourced: Bhima 2018, Sindhu 2021, Narmada 2024, Yamuna 2026, Krishna 2028 (not yet announced).
  Godavari 2027 has two conflicting date ranges.
- Mahamastakabhisheka 2018: no final count. Mahamaham: no edition between 2016 and 2028.
- Puri Rath Yatra and Pushkar Fair: dates only, no official attendance series. Shirdi and
  Pandharpur: one figure each. Magh Mela: 2026 only.
- Not found at all: Bulandshahr Ijtema (Dec 2018), Sultanpur Lodhi 550th Prakash Purab (Nov 2019),
  the 2026 Thirunavaya "Kerala Kumbh", Statue of Unity 2025, a pre-corridor Kashi Vishwanath count.
