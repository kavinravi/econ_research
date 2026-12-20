"""Write the hand-compiled mass-gathering tables to data/mass_gatherings/.

The rows below were compiled by web research in December 2026. Every figure
carries the URL it was taken from. This script only writes them out as CSV and
checks that each (pulse_state, pulse_district) pair is a real PhonePe Pulse
district label and that dates parse.

Run from the analysis folder:  ../.venv/bin/python prepare_mass_gatherings.py
"""
import csv
import datetime as dt
import difflib
import os

import predictors as p

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "mass_gatherings")

EVENT_COLS = ["event", "kind", "state", "host_district", "pulse_state", "pulse_district",
              "start_date", "end_date", "attendance", "attendance_basis", "source_url", "note"]
COUNT_COLS = ["site", "state", "host_district", "pulse_state", "pulse_district", "year", "month",
              "period_start", "period_end", "visitors", "basis", "source_url", "note"]

OFF = "official claim"
PRESS = "press estimate"
TICK = "ticketed/registered count"

UP, UK, TS, AP, MH, MP, RJ, TN = ("Uttar Pradesh", "Uttarakhand", "Telangana", "Andhra Pradesh",
                                  "Maharashtra", "Madhya Pradesh", "Rajasthan", "Tamil Nadu")

KUMBH = "periodic bathing festival (Kumbh cycle)"
PUSH = "river Pushkaram (12-year cycle per river)"
URS = "annual Urs on the Islamic lunar calendar (dates move about 11 days earlier each year)"
OPEN = "one-off opening"

MEDARAM_NOTE = ("Medaram village, Tadvai mandal. Mulugu district was carved out of Jayashankar Bhupalpally "
                "in Feb 2019 (Bhupalpally itself came out of Warangal in Oct 2016); parent label: "
                "jayashankar bhupalpally district. ")
AJMER_RULE = ("Urs runs 1-6 Rajab, with the flag ceremony about five days before and the closing "
              "Bada Qul on 9 Rajab. ")

events = [
    # ---- Kumbh cycle ----
    ["Kumbh Mela 2019 (Ardh Kumbh)", KUMBH, UP, "Prayagraj", "uttar pradesh", "prayagraj district",
     "2019-01-15", "2019-03-04", 229500000, OFF,
     "https://www.dailymirror.lk/International/Estimated-230-million-take-holy-dip-during-Indias-Kumbh-festival/107-163349",
     "Closing estimate by a senior festival official as carried by DPA: 229.5 million bathers. Later state "
     "statements use 24-25 crore (https://thewire.in/government/66-crore-visitors-30-dead-in-stampede-why-govts-maha-kumbh-numbers-dont-add-up). "
     "Cumulative count of holy dips, not unique visitors. District renamed from Allahabad in Oct 2018."],
    ["Haridwar Kumbh Mela 2021", KUMBH, UK, "Haridwar", "uttarakhand", "haridwar district",
     "2021-04-01", "2021-04-30", 9158733, OFF,
     "https://www.amarujala.com/photo-gallery/dehradun/haridwar-kumbh-mela-2021-more-than-91-lakh-devotees-took-holy-dip-into-ganga-during-one-month",
     "Mela police count of bathers from 14 Jan to 27 Apr 2021 (same 9.1 million in Hindustan Times: "
     "https://www.pressreader.com/india/hindustan-times-lucknow/20210430/281522228944499). The mela was formally "
     "notified for 1-30 April only and scaled down for COVID-19; other reports give about 35 lakh for April alone "
     "and 70 lakh overall."],
    ["Maha Kumbh 2025", KUMBH, UP, "Prayagraj", "uttar pradesh", "prayagraj district",
     "2025-01-13", "2025-02-26", 660000000, OFF,
     "https://ddnews.gov.in/en/mahakumbh-2025-concludes-attracting-over-660-million-visitors/",
     "State figure of over 66 crore holy dips (Chief Minister quoted at 66.21 crore; some reports 66.30 crore; one "
     "headline 64.77 crore). Cumulative dips, not unique visitors, and widely questioned."],
    ["Haridwar Ardh Kumbh 2027", KUMBH, UK, "Haridwar", "uttarakhand", "haridwar district",
     "2027-01-14", "2027-04-20", "", "",
     "https://deccanchronicle.com/nation/haridwar-kumbh-2027-to-be-held-from-january-14-to-april-20-1920343",
     "Announced, future event. Ten bathing festivals with Amrit Snan on 6 Mar, 8 Mar and 14 Apr 2027 "
     "(https://theprint.in/india/dates-announced-for-bathing-festivals-during-ardh-kumbh-mela-in-haridwar/2905092/)."],
    ["Simhastha Kumbh Nashik-Trimbakeshwar 2027 (Amrit Snan period)", KUMBH, MH, "Nashik", "maharashtra", "nashik district",
     "2027-08-02", "2027-09-12", "", "",
     "https://theprint.in/india/simhastha-kumbh-mela-to-begin-in-nashik-trimbakeshwar-on-oct-31-next-year/2643959",
     "Announced 1 Jun 2025, future event. start_date and end_date are the first and last Amrit Snan: 2 Aug 2027, "
     "31 Aug 2027, 11 Sep 2027 (Nashik) and 12 Sep 2027 (Trimbakeshwar). The formal period is much longer: flag "
     "hoisting 31 Oct 2026, conclusion 24 Jul 2028. One report lists an extra bath on 29 Jul 2027."],
    ["Simhastha Kumbh Ujjain 2028", KUMBH, MP, "Ujjain", "madhya pradesh", "ujjain district",
     "2028-03-27", "2028-05-27", "", "",
     "https://www.dailypioneer.com/2024/state-editions/chief-minister-reviews-proposed-action-plan-of-simhastha-2028.html",
     "Announced, future event. Start and end dates as widely reported from the state plan (seen in search results; "
     "the exact article was not opened). The CM review puts 3 Shahi Snan and 7 Parv Snan between 9 Apr and 8 May 2028. "
     "Official projections range from 12 to 40 crore visitors; no count yet."],
    # ---- Medaram ----
    ["Medaram Sammakka Saralamma Jatara 2018", "biennial tribal fair", TS, "Jayashankar Bhupalpally", "telangana", "mulugu district",
     "2018-01-31", "2018-02-03", 10000000, OFF,
     "https://telanganatourism.gov.in/blog/20-01-2020.html",
     MEDARAM_NOTE + "In 2018 the village was in Jayashankar Bhupalpally district; check which Pulse label carries the "
     "2018 data. Telangana Tourism gives about 1 crore; press quoted the collector at about 1.25 crore. Four-day "
     "festival ending Sat 3 Feb 2018 (PTI: https://www.business-standard.com/article/pti-stories/four-day-mega-tribal-festival-in-t-gana-concludes-118020301010_1.html); "
     "start date inferred from the four-day length."],
    ["Medaram Sammakka Saralamma Jatara 2020", "biennial tribal fair", TS, "Mulugu", "telangana", "mulugu district",
     "2020-02-05", "2020-02-08", 15000000, PRESS,
     "https://etvbharat.com/english/bharat/bharat-news/telangana-sammakka-saralamma-jatara-concludes/na20200208233122881",
     MEDARAM_NOTE + "Estimated 1.5 crore over four days (also PTI: "
     "https://www.business-standard.com/article/pti-stories/t-gana-sammakka-saralamma-jatatra-concludes-120020801251_1.html)."],
    ["Medaram Sammakka Saralamma Jatara 2022", "biennial tribal fair", TS, "Mulugu", "telangana", "mulugu district",
     "2022-02-16", "2022-02-19", 13500000, OFF,
     "https://telanganatoday.com/medaram-jatara-held-successfully-nearly-1-35-crore-pilgrims-visit-tribal-shrine",
     MEDARAM_NOTE + "About 1.35 crore per officials; concluded Sat 19 Feb 2022; start date inferred from the "
     "four-day length."],
    ["Medaram Sammakka Saralamma Jatara 2024", "biennial tribal fair", TS, "Mulugu", "telangana", "mulugu district",
     "2024-02-21", "2024-02-24", 14500000, OFF,
     "https://deccanchronicle.com/news/145-crore-devotees-visited-medaram-seethakka-883214",
     MEDARAM_NOTE + "Minister's figure for the four days; concluded Sat 24 Feb 2024; start date inferred from the "
     "four-day length."],
    ["Medaram Sammakka Saralamma Jatara 2026", "biennial tribal fair", TS, "Mulugu", "telangana", "mulugu district",
     "2026-01-28", "2026-01-31", 15000000, OFF,
     "https://deccanchronicle.com/southern-states/telangana/devotees-count-reaches-15-crore-on-third-day-of-medaram-maha-jatara-1933876",
     MEDARAM_NOTE + "UNCERTAIN. Figure is the running count on day three of four (headline only, page not opened). "
     "PTI reported an estimated 80 lakh on 29 Jan 2026 (https://theprint.in/india/estimated-80-lakh-devotees-visit-mega-tribal-festival-maha-jathara-in-telangana/2840483/); "
     "a minister was later quoted at over 2.5 crore. Dates are the announced schedule and were not re-verified."],
    # ---- Pushkaram ----
    ["Thamirabarani (Tamiraparani) Maha Pushkaram 2018", PUSH, TN, "Tirunelveli", "tamil nadu", "tirunelveli district",
     "2018-10-11", "2018-10-23", 1450000, PRESS,
     "https://citizenmatters.in/tamrabarani-thamirabarani-mahapushkar-tirunelveli-water-river-festival-management/",
     "14.5 lakh in Tirunelveli per a first-person press account; no official total found. Dates per PTI "
     "(https://www.business-standard.com/article/pti-stories/tamirabharani-mahapushkaram-concludes-118102301350_1.html). "
     "18 bathing places in Tirunelveli district (Papanasam the main one) and 6 in Thoothukudi. The same Jupiter "
     "transit is the Bhima Pushkaram in Karnataka, Maharashtra and Telangana, not compiled here."],
    ["Thamirabarani (Tamiraparani) Maha Pushkaram 2018", PUSH, TN, "Thoothukudi", "tamil nadu", "thoothukudi district",
     "2018-10-11", "2018-10-23", "", "",
     "https://www.business-standard.com/article/pti-stories/tamirabharani-mahapushkaram-concludes-118102301350_1.html",
     "Six designated bathing places in Thoothukudi district; no separate count found."],
    ["Brahmaputra Pushkaram 2019", PUSH, "Assam", "Kamrup Metropolitan", "assam", "kamrup metropolitan district",
     "2019-11-05", "2019-11-16", "", "",
     "https://www.sentinelassam.com/guwahati-city/brahmaputra-pushkar-to-be-held-in-guwahati-from-november-5/",
     "Held at Bharalumukh, Guwahati. Only expectations published (about 2-3 lakh); no final count found. Small "
     "relative to Guwahati."],
    ["Tungabhadra Pushkaralu 2020", PUSH, AP, "Kurnool", "andhra pradesh", "kurnool district",
     "2020-11-20", "2020-12-01", 150000, PRESS,
     "https://www.inkl.com/news/tungabhadra-pushkaralu-conclude-on-a-grand-note",
     "Held under COVID-19 limits (no river dips at most ghats, e-tickets). About 1.5 lakh at the 23 Kurnool ghats "
     "over 12 days per press; the report's year was not explicit in the snippet. Official dates: "
     "https://kurnool.ap.gov.in/event/tungabhadra-pushkaralu-2020-2/"],
    ["Tungabhadra Pushkaralu 2020", PUSH, TS, "Jogulamba Gadwal", "telangana", "jogulamba gadwal district",
     "2020-11-20", "2020-12-01", "", "",
     "https://telanganatoday.com/tungabhadra-pushkaralu-begins-in-gadwal",
     "Telangana ghats at Alampur; no count found."],
    ["Pranahita Pushkaralu 2022", PUSH, TS, "Mancherial", "telangana", "mancherial district",
     "2022-04-13", "2022-04-24", 600000, PRESS,
     "https://telanganatoday.com/pranahita-pushkaralu-ends-on-a-colourful-note-in-mancherial-asifabad",
     "Over 6 lakh across the Mancherial (Arjunagutta, Vemanapally) and Kumuram Bheem Asifabad (Tummidihetti) ghats "
     "combined; the figure is entered once, on this row. Year not explicit in the snippet."],
    ["Pranahita Pushkaralu 2022", PUSH, TS, "Kumuram Bheem Asifabad", "telangana", "kumuram bheem asifabad district",
     "2022-04-13", "2022-04-24", "", "",
     "https://telanganatoday.com/pranahita-pushkaralu-ends-on-a-colourful-note-in-mancherial-asifabad",
     "Tummidihetti ghat; counted within the Mancherial row."],
    ["Pranahita Pushkaralu 2022", PUSH, TS, "Jayashankar Bhupalpally", "telangana", "jayashankar bhupalpally district",
     "2022-04-13", "2022-04-24", "", "",
     "https://inkl.com/news/pranahita-river-festival-concludes",
     "Kaleshwaram confluence; more than one lakh on the closing day, no total found."],
    ["Pranahita Pushkaralu 2022", PUSH, MH, "Gadchiroli", "maharashtra", "gadchiroli district",
     "2022-04-13", "2022-04-24", "", "",
     "https://inkl.com/news/pranahita-river-festival-concludes",
     "Sironcha ghat on the Maharashtra bank; no count found."],
    ["Ganga Pushkaralu 2023", PUSH, UP, "Varanasi", "uttar pradesh", "varanasi district",
     "2023-04-22", "2023-05-05", "", "",
     "https://en.wikipedia.org/wiki/Pushkaram",
     "Dates from the Wikipedia table (most sources give 12 days, 22 Apr to 3 May). Mainly Telugu pilgrims at "
     "Varanasi; no count found. Other Ganga towns also observe it."],
    ["Saraswati Pushkaralu 2025", PUSH, TS, "Jayashankar Bhupalpally", "telangana", "jayashankar bhupalpally district",
     "2025-05-15", "2025-05-26", 2300000, OFF,
     "https://www.thehansindia.com/telangana/over-23-lakh-took-holy-dip-during-saraswati-pushkaralu-974708",
     "Kaleshwaram Triveni Sangam, Mahadevpur mandal. Over 23 lakh holy dips; the minister was quoted at close to "
     "30 lakh (https://www.thehansindia.com/telangana/surekha-elated-over-successful-conduct-of-saraswati-pushkaralu-974751). "
     "A follow-on Antya Pushkaralu was held at the same place in late May 2026 (dates and count not compiled)."],
    ["Godavari Pushkaralu 2027", PUSH, AP, "East Godavari", "andhra pradesh", "east godavari district",
     "2027-06-26", "2027-07-07", "", "",
     "https://theprint.in/india/godavari-pushkarams-to-commence-from-june-26-2027/2804981",
     "Announced Dec 2025, future event; main venue Rajamahendravaram. The East Godavari district site shows "
     "different dates, 23 Jul to 3 Aug 2027 (https://eastgodavari.ap.gov.in/?p=229767). Projections 8-15 crore. "
     "Ghats will also run in West Godavari, Konaseema, Eluru and the Telangana Godavari districts (Bhadradri "
     "Kothagudem, Mancherial, Nirmal, Jagtial, Peddapalli, Jayashankar Bhupalpally); not listed row by row."],
    # ---- Other periodic or one-off gatherings ----
    ["Mahamastakabhisheka 2018, Shravanabelagola", "Jain anointing held every 12 years", "Karnataka", "Hassan", "karnataka", "hassan district",
     "2018-02-17", "2018-02-25", "", "",
     "https://www.deccanherald.com/content/661529/curtains-down-mahamastakabhisheka-next-mega.html",
     "No final count found. Organisers expected 30-40 lakh; police counted about 5 lakh in the first four days "
     "(https://www.deccanherald.com/content/660581/5-lakh-devotees-had-bahubalis.html). Next edition 2030."],
    ["Mahamaham 2028, Kumbakonam", "bathing festival held every 12 years", TN, "Thanjavur", "tamil nadu", "thanjavur district",
     "2028-03-09", "", "", "",
     "https://www.dtnext.in/news/tamilnadu/mahamaham-2028-dpr-after-multi-departmental-consultations-minister-arunraj",
     "Future event. 9 Mar 2028 is the scheduled main day of a 10-day festival (one almanac site says 10 Mar); the "
     "start of the 10 days was not found. Minister expects over one crore; the 2016 edition is put at about 40 lakh "
     "by the minister and at over 10 lakh by Wikipedia. No edition falls inside 2018-2026."],
    ["Ram temple consecration (Pran Pratishtha), Ayodhya", OPEN, UP, "Ayodhya", "uttar pradesh", "ayodhya district",
     "2024-01-22", "2024-01-22", "", "",
     "https://theprint.in/india/record-tourist-footfall-in-ayodhya-this-year-more-to-visit-for-deepotsav/2767005",
     "Invitation-only ceremony; the effect to test is the step change afterwards. Yearly visitor counts are in "
     "pilgrim_counts.csv. District renamed from Faizabad in Nov 2018."],
    ["Kashi Vishwanath Dham corridor opening, Varanasi", OPEN, UP, "Varanasi", "uttar pradesh", "varanasi district",
     "2021-12-13", "2021-12-13", "", "",
     "https://www.lokmattimes.com/national/13-cr-pilgrims-visited-kashi-vishwanath-dham-in-two-years",
     "Cumulative visitor counts since opening are in pilgrim_counts.csv. No pre-corridor count found."],
    ["Mahakal Lok corridor opening, Ujjain", OPEN, MP, "Ujjain", "madhya pradesh", "ujjain district",
     "2022-10-11", "2022-10-11", "", "",
     "https://www.tribuneindia.com/news/nation/ujjains-mahakal-lok-thrown-open-devotees-visit-mega-corridor-in-mp-officials-440646/amp",
     "Before and after counts are in pilgrim_counts.csv."],
    ["Statue of Unity inauguration, Kevadia (Ekta Nagar)", OPEN, "Gujarat", "Narmada", "gujarat", "narmada district",
     "2018-10-31", "2018-10-31", "", "",
     "https://www.financialexpress.com/india-news/statue-of-unity-ready-for-inauguration-on-october-31-10-interesting-facts-about-worlds-tallest-statue/1347830/",
     "Open to the public from 1 Nov 2018; 1.28 lakh visitors in the first 11 days "
     "(https://www.ndtv.com/india-news/in-11-days-over-1-28-lakh-tourists-visit-statue-of-unity-1945761). Yearly "
     "ticketed counts are in pilgrim_counts.csv."],
    ["Aalami Tablighi Ijtema 2018, Limbe Jalgaon (Aurangabad)", "one-off international Tablighi gathering", MH, "Aurangabad (Chhatrapati Sambhajinagar)", "maharashtra", "AURANGABAD_LABEL",
     "2018-02-24", "", "", "",
     "https://ummid.com/news/2018/February/24.02.2018/aurangabad-ijtema-2018-started.html",
     "Three-day gathering starting 24 Feb 2018 (end date not confirmed). More than two lakh at Friday prayers the "
     "day before; organisers' claims of several million were not confirmed in any source opened."],
    # ---- Ajmer Urs ----
    ["Ajmer Urs (806th), 2018", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2018-03-20", "2018-03-27", "", "",
     "https://www.latestly.com/lifestyle/festivals-events/ajmer-urs-festival-2018-schedule-and-celebration-dates-806th-urs-of-ajmer-sharif-will-witness-pm-narendra-modi-live-70408.html",
     AJMER_RULE + "End date is the Bada Qul in the published schedule. Start date is DERIVED: the central government "
     "holiday list puts 13 Rajab on 1 Apr 2018, so 1 Rajab is about 20 Mar 2018 (plus or minus a day). No count found."],
    ["Ajmer Urs (807th), 2019", URS, RJ, "Ajmer", "rajasthan", "ajmer district", "", "", "", "",
     "https://newsonair.gov.in/815th-annual-urs-of-khwaja-moinuddin-chishti-begins-with-flag-hoisting-ceremony-in-ajmer/",
     AJMER_RULE + "DATES NOT CONFIRMED. By the lunar calendar it falls in early to mid March 2019 (unsourced). "
     "The URL only supports the edition numbering."],
    ["Ajmer Urs (808th), 2020", URS, RJ, "Ajmer", "rajasthan", "ajmer district", "", "", "", "",
     "https://newsonair.gov.in/815th-annual-urs-of-khwaja-moinuddin-chishti-begins-with-flag-hoisting-ceremony-in-ajmer/",
     AJMER_RULE + "DATES NOT CONFIRMED. By the lunar calendar it falls in late Feb to early Mar 2020 (unsourced). "
     "The URL only supports the edition numbering."],
    ["Ajmer Urs (809th), 2021", URS, RJ, "Ajmer", "rajasthan", "ajmer district", "", "", "", "",
     "https://newsonair.gov.in/815th-annual-urs-of-khwaja-moinuddin-chishti-begins-with-flag-hoisting-ceremony-in-ajmer/",
     AJMER_RULE + "DATES NOT CONFIRMED. By the lunar calendar it falls in mid Feb 2021 (unsourced). The URL only "
     "supports the edition numbering."],
    ["Ajmer Urs (810th), 2022", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2022-02-02", "", "", "",
     "https://www.inkl.com/news/810-urs-begins-at-dargah-in-ajmer",
     AJMER_RULE + "Reported as beginning on a Wednesday, taken here as 2 Feb 2022 (the exact date was not printed in "
     "the snippet). Hardly any international pilgrims that year per the collector "
     "(https://www.outlookindia.com/national/pilgrims-pay-homage-at-shrine-of-khwaja-moinuddin-chishti-in-ajmer-on-810th-urs-news-121629)."],
    ["Ajmer Urs (811th), 2023", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2023-01-25", "2023-02-01", "", "",
     "https://outlookindia.com/national/pakistani-delegation-lay-traditional-chaddar-at-ajmer-sharif-dargah-news-257623",
     AJMER_RULE + "The dates are those of the official Pakistani pilgrim group's visit, which is timed to the Urs; "
     "the Urs itself began a few days earlier (date not confirmed)."],
    ["Ajmer Urs (812th), 2024", URS, RJ, "Ajmer", "rajasthan", "ajmer district", "", "", "", "",
     "https://newsonair.gov.in/815th-annual-urs-of-khwaja-moinuddin-chishti-begins-with-flag-hoisting-ceremony-in-ajmer/",
     AJMER_RULE + "DATES NOT CONFIRMED. By the lunar calendar it falls in mid Jan 2024 (unsourced). The URL only "
     "supports the edition numbering."],
    ["Ajmer Urs (813th), Jan 2025", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2025-01-02", "", "", "",
     "https://www.newsonair.gov.in/annual-urs-of-sufi-saint-khwaja-moinuddin-hasan-chishti-begins-in-ajmer",
     AJMER_RULE + "All India Radio reported the formal start on 2 Jan 2025; flag ceremony 28 Dec 2024 "
     "(https://www.newsonair.gov.in/countdown-begins-for-813th-urs-of-khwaja-moinuddin-chishti). No count found."],
    ["Ajmer Urs (814th), Dec 2025", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2025-12-17", "", 1000000, PRESS,
     "https://newsable.asianetnews.com/india/over-1m-devotees-at-ajmer-sharifs-814th-urs-for-peace-fraternity-articleshow-c6l9l0f",
     AJMER_RULE + "start_date is the flag ceremony (17 Dec 2025, https://www.siasat.com/photos-urs-festival-procession-in-ajmer-3314739/); "
     "the six Urs days follow about five days later. Second Urs inside calendar 2025: from here on it falls in "
     "Oct-Dec instead of Jan-Mar. Count is a round press figure (over one million)."],
    ["Ajmer Urs (815th), Dec 2026", URS, RJ, "Ajmer", "rajasthan", "ajmer district",
     "2026-12-06", "", "", "",
     "https://newsonair.gov.in/815th-annual-urs-of-khwaja-moinuddin-chishti-begins-with-flag-hoisting-ceremony-in-ajmer/",
     AJMER_RULE + "start_date is the flag ceremony reported by All India Radio on 6 Dec 2026; the six Urs days "
     "follow about five days later. No count yet."],
]

# -------------------------------------------------------------------------------------------
HT22 = "https://pressreader.com/india/hindustan-times-ranchi/20220818/281625309091915"
HT22B = "https://www.pressreader.com/india/hindustan-times-patiala/20221120/281685438842207"
FPJ_BADRI = "https://www.freepressjournal.in/uttar-pradesh/badrinath-dham-records-highest-ever-footfall-with-over-1779-lakh-pilgrims-this-year"
ETV24 = "https://etvbharat.com/en/!state/chardham-yatra-2024-concludes-in-uttarakhand-as-sacred-portals-closed-enn24111802536"
BLOG = "https://www.namasteindiatrip.com/blog/monthly-pilgrim-trends-in-char-dham-yatra/"
DRISHTI22 = "https://www.drishtiias.com/pdf/1672493063.pdf"
DRISHTI23 = "https://www.drishtiias.com/state-pcs-current-affairs/asf-1/print_manually"
AIR26 = "https://newsonair.gov.in/char-dham-yatra-concludes-with-closure-of-badrinath-dham-for-winter/"
AIR26OPEN = "https://newsonair.gov.in/char-dham-yatra-begins-in-uttarakhand-with-opening-of-portals-of-gangotri-and-yamunotri-shrines/"
DTE = "https://www.downtoearth.org.in/governance/char-dham-yatra-pilgrim-numbers-rise-29-health-related-deaths-surge-81"
PIONEER19 = "https://www.dailypioneer.com/2019/state-editions/34-10-lakh-visit-char-dham--hemkund-sahib.html"
ORG25 = "https://organiser.org/2025/10/29/323231/bharat/kedarnath-mandir-closes-for-winter-a-testament-to-faith-and-progress-in-uttarakhand/"
SMVD = "https://maavaishnodevi.org/yatrastatistics"
RATHWIKI = "https://en.wikipedia.org/wiki/Ratha_Yatra_(Puri)"
SOU_TOI = "https://timesofindia.indiatimes.com/city/vadodara/record-50l-visitors-at-statue-of-unity-in-vadodara/articleshow/106430870.cms"
AYO = "https://theprint.in/india/record-tourist-footfall-in-ayodhya-this-year-more-to-visit-for-deepotsav/2767005"
SWARAJYA = "https://swarajyamag.com/culture/four-years-after-mahakal-corridor-ujjain-builds-for-the-crowds-it-drew"

BKTC = "official count (temple committee data, via press)"
TOUR = "official count (state tourism department data, via press)"
SNIP = " Figure read from the search-result text of this page; the page itself was not opened."

KED = ["Kedarnath", UK, "Rudraprayag", "uttarakhand", "rudraprayag district"]
BAD = ["Badrinath", UK, "Chamoli", "uttarakhand", "chamoli district"]
GAN = ["Gangotri", UK, "Uttarkashi", "uttarakhand", "uttarkashi district"]
YAM = ["Yamunotri", UK, "Uttarkashi", "uttarakhand", "uttarkashi district"]
HEM = ["Hemkund Sahib", UK, "Chamoli", "uttarakhand", "chamoli district"]
CDT = ["Char Dham total", UK, "Rudraprayag; Chamoli; Uttarkashi", "", ""]
AMA = ["Amarnath Yatra", "Jammu and Kashmir", "Anantnag", "jammu and kashmir", "anantnag district"]
VD = ["Mata Vaishno Devi", "Jammu and Kashmir", "Reasi", "jammu and kashmir", "reasi district"]
TIR = ["Tirumala (TTD)", AP, "Tirupati", "andhra pradesh", "tirupati district"]
SAB = ["Sabarimala", "Kerala", "Pathanamthitta", "kerala", "pathanamthitta district"]
KAN = ["Kanwar Yatra, Haridwar", UK, "Haridwar", "uttarakhand", "haridwar district"]
RATH = ["Puri Rath Yatra", "Odisha", "Puri", "odisha", "puri district"]
GS = ["Ganga Sagar Mela", "West Bengal", "South 24 Parganas", "west bengal", "south twenty four parganas district"]
MAGH = ["Magh Mela, Prayagraj", UP, "Prayagraj", "uttar pradesh", "prayagraj district"]
PUSHKAR = ["Pushkar Fair", RJ, "Ajmer", "rajasthan", "ajmer district"]
SHIRDI = ["Shirdi Sai Baba temple", MH, "Ahilyanagar (Ahmednagar)", "maharashtra", "ahilyanagar district"]
PANDH = ["Pandharpur Ashadhi Wari", MH, "Solapur", "maharashtra", "solapur district"]
AYOD = ["Ayodhya (all tourist visits)", UP, "Ayodhya", "uttar pradesh", "ayodhya district"]
KASHI = ["Kashi Vishwanath Dham", UP, "Varanasi", "uttar pradesh", "varanasi district"]
UJJ = ["Ujjain (all tourist visits)", MP, "Ujjain", "madhya pradesh", "ujjain district"]
MAHAKAL = ["Mahakaleshwar temple, Ujjain", MP, "Ujjain", "madhya pradesh", "ujjain district"]
SOU = ["Statue of Unity", "Gujarat", "Narmada", "gujarat", "narmada district"]

AMA_NOTE = "Cave lies in Anantnag district; the Baltal route runs through ganderbal district. "
TIR_NOTE = "Tirupati district was created in Apr 2022; parent label: chittoor district. "
SAB_NOTE = "year is the year the Mandala-Makaravilakku season starts (mid Nov to about 20 Jan). "
VD_NOTE = ("Shrine Board yearly statistics as shown in search results for its statistics page (the site refused "
           "direct access, HTTP 403); published in lakh, so rounded to the nearest thousand. ")

counts = [
    # ---- Kedarnath ----
    KED + [2018, "", "", "", 732241, BKTC, HT22, "Season total."],
    KED + [2019, "", "", "", 1000021, BKTC, HT22, "Season total."],
    KED + [2020, "", "", "", 134881, BKTC, HT22, "COVID-19 season."],
    KED + [2021, "", "", "", 242712, BKTC, HT22,
           "Portals opened 17 May 2021 but the public yatra ran only from 18 Sep 2021 after a High Court ban was lifted."],
    KED + [2022, "", "", "", 1560000, PRESS, HT22B, "Reported as 1.56 million at season end."],
    KED + [2023, "", "", "", 1961025, "official count (quoted by a travel site)", BLOG,
           "Travel blog citing temple committee data; not checked against an official page."],
    KED + [2024, "", "2024-05-10", "2024-11-03", 1652076, "official count (via press)", ETV24, "Season total with opening and closing dates."],
    KED + [2025, "", "2025-05-02", "2025-10-23", 1768000, "official count (via press)", ORG25,
           "Reported as over 17.68 lakh at closing; an interim count on 7 Oct was 16,52,076."],
    KED + [2026, "", "2026-04-22", "2026-11-11", 1920000, "official count (via All India Radio)", AIR26,
           "Reported as more than 19.20 lakh. Opening date from travel listings, closing date from All India Radio."],
    # ---- Badrinath ----
    BAD + [2018, "", "", "", 1048051, TOUR, FPJ_BADRI, "Season total."],
    BAD + [2019, "", "", "2019-11-17", 1244993, TOUR, FPJ_BADRI, "Closing date from " + PIONEER19],
    BAD + [2020, "", "", "", 155055, TOUR, FPJ_BADRI, "COVID-19 season."],
    BAD + [2021, "", "", "", 199409, TOUR, FPJ_BADRI, "COVID-19 season; public yatra from 18 Sep 2021."],
    BAD + [2022, "", "", "2022-11-19", 1763578, TOUR, FPJ_BADRI,
           "Other reports: 17,65,649 (ETV Bharat) and 17.52 lakh (central tourism ministry reply)."],
    BAD + [2023, "", "", "", 1834729, "official count (quoted by a travel site)", BLOG,
           "CONFLICT: the Free Press Journal list gives 1,780,429 for 2023. 18.34 lakh also appears in " + DRISHTI23],
    BAD + [2024, "", "2024-05-12", "2024-11-17", 1435341, "official count (via press)", ETV24,
           "CONFLICT: the Free Press Journal list gives 1,774,264 for 2024."],
    BAD + [2025, "", "2025-05-04", "2025-11-25", "", "", FPJ_BADRI,
           "NO RELIABLE TOTAL: 1,778,298 in the Free Press Journal list versus 15,90,550 on a travel blog. Dates from press and the blog."],
    BAD + [2026, "", "2026-04-23", "2026-11-16", 2300000, "official count (via All India Radio)", AIR26,
           "Reported as over 23 lakh at closing; 17,79,805 as of 22 Sep 2026 per the Free Press Journal."],
    # ---- Gangotri, Yamunotri, Hemkund ----
    GAN + [2022, "", "", "", 624451, "official count (via exam-prep digest)", DRISHTI22, "Season total."],
    GAN + [2023, "", "", "", 905174, "official count (quoted by a travel site)", BLOG, "9.05 lakh also in " + DRISHTI23],
    GAN + [2024, "", "2024-05-10", "2024-11-02", 815273, "official count (via press)", ETV24, "Season total."],
    GAN + [2025, "", "2025-04-30", "", "", "", BLOG, "Opening date only; no season total found."],
    GAN + [2026, "", "2026-04-19", "", "", "", AIR26OPEN, "Opening date only; no shrine total found. 2,05,425 by 13 May 2026 per the blog."],
    YAM + [2019, "", "", "", 465000, PRESS, PIONEER19, "4.65 lakh as of early Nov 2019." + SNIP],
    YAM + [2022, "", "", "", 485635, "official count (via exam-prep digest)", DRISHTI22, "Season total."],
    YAM + [2023, "", "", "", 735244, "official count (quoted by a travel site)", BLOG, "7.35 lakh also in " + DRISHTI23],
    YAM + [2024, "", "2024-05-10", "2024-11-03", 714755, "official count (via press)", ETV24, "Season total."],
    YAM + [2025, "", "2025-04-30", "", "", "", BLOG, "Opening date only; no season total found."],
    YAM + [2026, "", "2026-04-19", "", "", "", AIR26OPEN, "Opening date only; no shrine total found. 2,07,390 by 13 May 2026 per the blog."],
    HEM + [2022, "", "", "", 190000, PRESS, HT22B, "Rounded press figure."],
    HEM + [2023, "", "", "", 177000, PRESS, DRISHTI23, "Reported as 1.77 lakh." + SNIP],
    HEM + [2024, "", "", "", 183722, "official count (via press)", ETV24, "Includes the Lokpal Lakshman temple next to the gurdwara."],
    CDT + [2019, "", "", "", 3410000, PRESS, PIONEER19, "Four shrines plus Hemkund Sahib, as of early Nov 2019." + SNIP],
    CDT + [2023, "", "", "", 5613000, "official count (quoted by a travel site)", BLOG, "Reported as 56.13 lakh; shrine figures on the same page sum to less."],
    CDT + [2024, "", "2024-05-10", "2024-11-17", 4617445, "official count (via press)", ETV24, "Four shrines, Hemkund excluded. Another digest gives 47,03,905."],
    CDT + [2025, "", "", "", 5107346, "NGO compilation of state data", DTE, "Five sites including Hemkund Sahib, compiled by SDC Foundation."],
    CDT + [2026, "", "", "", 6565197, "NGO compilation of state data", DTE, "Five sites including Hemkund Sahib, compiled by SDC Foundation. All India Radio: more than 65 lakh for four shrines."],
    # ---- Amarnath ----
    AMA + [2017, "", "", "2017-08-07", 260003, "official count (via press)",
           "https://www.oneindia.com/india/amarnath-yatra-ends-2-85-lakh-pilgrims-offer-prayers-this-year-2763528.html",
           AMA_NOTE + "2017 figure as restated in the 2018 closing report. End date from the PTI closing report."],
    AMA + [2018, "", "2018-06-28", "2018-08-26", 285006, "official count (via press)",
           "https://www.dnaindia.com/india/report-amarnath-yatra-concludes-footfall-at-285-lakh-2655228",
           AMA_NOTE + "Start date derived from the reported 60-day length."],
    AMA + [2019, "", "2019-07-01", "2019-08-02", 342000, "official count (via press)",
           "https://www.deccanherald.com/india/365-lakh-perform-darshan-as-amarnath-yatra-concludes-peacefully-1135552.html",
           AMA_NOTE + "UNCERTAIN SOURCE. Planned for 1 Jul to 15 Aug; cut short around 1-2 Aug 2019. 3.42 lakh is the count "
           "before curtailment as quoted in later coverage; the exact page was not pinned down."],
    AMA + [2020, "", "", "", 0, "cancelled",
           "https://www.deccanherald.com/india/365-lakh-perform-darshan-as-amarnath-yatra-concludes-peacefully-1135552.html",
           AMA_NOTE + "Yatra cancelled (COVID-19)."],
    AMA + [2021, "", "", "", 0, "cancelled",
           "https://www.deccanherald.com/india/365-lakh-perform-darshan-as-amarnath-yatra-concludes-peacefully-1135552.html",
           AMA_NOTE + "Yatra cancelled (COVID-19)."],
    AMA + [2022, "", "2022-06-30", "2022-08-11", 365000, "official count (via press)",
           "https://www.deccanherald.com/india/365-lakh-perform-darshan-as-amarnath-yatra-concludes-peacefully-1135552.html",
           AMA_NOTE + "Start date derived from the reported 43-day length. Another report says just over 3 lakh."],
    AMA + [2023, "", "2023-07-01", "2023-08-31", 445338, "official count (via press)",
           "https://www.outlookindia.com/national/amarnath-yatra-concludes-over-4-4-pilgrims-offer-prayers-at-cave-shrine-news-314776",
           AMA_NOTE + "A Deccan Herald headline gives 4.70 lakh for the same season."],
    AMA + [2024, "", "2024-06-29", "2024-08-19", 512000, "official count (via press)",
           "https://kashmirlife.net/5-12-lakh-pilgrims-undertake-amarnath-yatra-this-year-363956/",
           AMA_NOTE + "Start date derived from the reported 52-day length."],
    AMA + [2025, "", "", "", 414000, "official count (via press)",
           "https://www.tribuneindia.com/news/j-k/4-14-lakh-pilgrims-visited-amarnath-shrine-this-year-yatra-suspended-a-week-earlier/amp",
           AMA_NOTE + "Suspended about a week before its scheduled end; exact dates not confirmed here."],
    AMA + [2026, "", "2026-07-03", "2026-08-28", 480000, "official count (via All India Radio)",
           "https://newsonair.gov.in/annual-shri-amarnath-yatra-concludes-today-over-4-8-lakh-devotees-perform-pilgrimage-this-year/",
           AMA_NOTE + "Same-day closing report (over 4.8 lakh)."],
    # ---- Vaishno Devi ----
    VD + [2017, "", "2017-01-01", "2017-12-31", 8178000, "official count (Shrine Board)", SMVD, VD_NOTE],
    VD + [2018, "", "2018-01-01", "2018-12-31", 8587000, "official count (Shrine Board)", SMVD, VD_NOTE],
    VD + [2019, "", "2019-01-01", "2019-12-31", 7940000, "official count (Shrine Board)", SMVD, VD_NOTE],
    VD + [2020, "", "2020-01-01", "2020-12-31", 1720000, "official count (Shrine Board)", SMVD, VD_NOTE + "COVID-19 closure for part of the year."],
    VD + [2021, "", "2021-01-01", "2021-12-31", 5588000, "official count (Shrine Board)", SMVD, VD_NOTE],
    VD + [2022, "", "2022-01-01", "2022-12-31", 9125000, "official count (Shrine Board, via press)",
          "https://theprint.in/india/over-91-lakh-pilgrims-visited-vaishno-devi-shrine-in-2022-highest-in-nine-years/1293118/",
          "Reported as 91.24-91.25 lakh."],
    VD + [2023, "", "2023-01-01", "2023-12-31", 9522000, "official count (Shrine Board, via All India Radio)",
          "https://www.newsonair.gov.in/9-5-million-pilgrims-visited-mata-vaishno-devi-shrine-in-2024/", "Reported as 95.22 lakh."],
    VD + [2024, "", "2024-01-01", "2024-12-31", 9483000, "official count (Shrine Board, via press)",
          "https://www.newsonair.gov.in/9-5-million-pilgrims-visited-mata-vaishno-devi-shrine-in-2024/",
          "Reported as 94.80 to 94.84 lakh depending on the source."],
    VD + [2025, "", "2025-01-01", "2025-12-31", 6978806, "official count (Shrine Board)", SMVD,
          "Exact total as shown in search results for the Shrine Board statistics page (site refused direct access). Year hit by a landslide and security closures."],
    VD + [2026, "", "2026-01-01", "2026-12-11", 9120000, "official count (Shrine Board CEO, via press)",
          "https://www.businesstoday.in/latest/trends/photo/vaishno-devi-crossed-1-crore-pilgrims-only-in-2011-and-2012-can-2026-make-it-three-573820-2026-12-16",
          "PARTIAL YEAR: about 91.20 lakh up to 11 Dec 2026." + SNIP],
    # ---- Tirumala ----
    TIR + [2021, "", "2021-01-01", "2021-12-31", 10400000, "official count (TTD, via press)",
           "https://deccanchronicle.com/nation/in-other-news/010123/tirumala-hundi-nets-145115-crore-in-2022.html",
           TIR_NOTE + "Reported as 1.04 crore; COVID-19 limits on darshan." + SNIP],
    TIR + [2022, "", "2022-01-01", "2022-12-30", 23688734, "official count (TTD, via press)",
           "https://deccanchronicle.com/nation/in-other-news/010123/tirumala-hundi-nets-145115-crore-in-2022.html",
           TIR_NOTE + "Counted 1 Jan to 30 Dec 2022." + SNIP],
    TIR + [2024, "", "2024-01-01", "2024-12-31", 25500000, "official count (TTD, via press)",
           "https://www.magzter.com/en/stories/newspaper/The-New-Indian-Express-Tirupati/OVER-255-CRORE-DEVOTEES-VISIT-TIRUMALA-IN-2024",
           TIR_NOTE + "Reported as more than 2.55 crore." + SNIP],
    TIR + [2025, 5, "2025-05-01", "2025-05-31", 2379252, "official count (TTD, via press)",
           "https://deccanchronicle.com/southern-states/andhra-pradesh/tirumala-temple-records-highest-laddu-sales-hundi-collections-and-footfall-in-may-1961521",
           TIR_NOTE + "Monthly figure quoted as the comparison in the May 2026 report." + SNIP],
    TIR + [2026, 5, "2026-05-01", "2026-05-31", 2500000, "official count (TTD, via press)",
           "https://deccanchronicle.com/southern-states/andhra-pradesh/tirumala-temple-records-highest-laddu-sales-hundi-collections-and-footfall-in-may-1961521",
           TIR_NOTE + "Reported as about 25 lakh." + SNIP],
    # ---- Sabarimala ----
    SAB + [2021, "", "", "2021-12-24", 1035000, "official count (Devaswom Board, via press)",
           "https://www.onmanorama.com/news/kerala/2021/12/26/sabarimala-revenue-touches-rs-78-92-crore-footfall-crosses-10-35.html",
           SAB_NOTE + "PARTIAL: Mandala period up to 24 Dec 2021, COVID-19 limits."],
    SAB + [2022, "", "", "2023-01-19", 4416000, "official count (Devaswom Board, via press)",
           "https://www.onmanorama.com/news/kerala/2024/01/20/sabarimala-ayyappa-temple-record-high-collection.html",
           SAB_NOTE + "About 44.16 lakh to 19 Jan, as restated in the Jan 2024 board statement." + SNIP],
    SAB + [2023, "", "", "2024-01-19", 5006412, "official count (Devaswom Board, via press)",
           "https://www.onmanorama.com/news/kerala/2024/01/20/sabarimala-ayyappa-temple-record-high-collection.html",
           SAB_NOTE + "Count to 19 Jan 2024." + SNIP],
    SAB + [2024, "", "", "", 5300000, "official count (Devaswom Board, via press)",
           "https://keralakaumudi.com/en/kerala/general/complaint-free-pilgrimage-season-sabarimala-revenue-soars-to-440-crores-1466308",
           SAB_NOTE + "Reported as over 53 lakh; Deccan Herald says over 55 lakh; about 48 lakh to 12 Jan." + SNIP],
    SAB + [2025, "", "", "2025-12-27", 3633191, "official count (Devaswom Board, via press)",
           "https://www.onmanorama.com/news/kerala/2025/12/27/sabarimala-pilgrimage-makaravilakku-festival.html",
           SAB_NOTE + "PARTIAL: Mandala period only, to the 27 Dec 2025 closing." + SNIP],
    SAB + [2025, "", "", "2026-01-12", 5100000, "official count (Devaswom Board, via press)",
           "https://www.deshabhimani.com/deshabhimani-english-/kerala-news/sabarimala-records-429-crore-revenue-51-lakh-pilgrims-03521",
           SAB_NOTE + "About 51 lakh to 12 Jan 2026; preliminary whole-season estimate about 53 lakh."],
    # ---- Kanwar ----
    KAN + [2022, 7, "", "", 30000000, PRESS,
           "https://www.amarujala.com/photo-gallery/dehradun/kanwar-yatra-2022-more-than-three-crore-kanwariya-reached-haridwar-till-now",
           "PARTIAL mid-yatra headline (more than three crore so far). 2020 and 2021 yatras were cancelled (not re-verified here)."],
    KAN + [2023, 7, "2023-07-04", "2023-07-15", 40700000, "official claim (district police)",
           "https://www.inkl.com/news/record-rush-of-devotees-in-haridwar-leaves-tonnes-of-waste",
           "4.07 crore over 12 days per the Haridwar police chief, who called it an estimate. End date derived from the 12-day length."],
    KAN + [2024, "", "", "", 45000000, "official claim (via press)",
           "https://www.latestly.com/agency-news/india-news-kanwar-yatra-concludes-4-5-crore-kanwariyas-visit-haridwar-6159507.html",
           "UNCERTAIN YEAR: headline gives 4.5 crore; the year 2024 is inferred from the article's position in the site's numbering. Page not opened."],
    KAN + [2025, 7, "2025-07-11", "2025-07-23", 45000000, "official claim (mela control room)",
           "https://theprint.in/india/kanwar-yatra-ends-4-5-cr-pilgrims-reached-haridwar-in-15-days/2699857",
           "More than 4.5 crore; one PTI report the same day said 5.5 crore."],
    KAN + [2026, "", "2026-07-30", "2026-08-11", 44300000, "official claim (police count)",
           "https://theprint.in/india/kanwar-yatra-witnesses-record-turnout-of-around-4-43-cr-devotees/3011054/",
           "4.43 crore counted by police up to 10 Aug 2026; other reports give about 4.8 crore. End date from All India Radio."],
    # ---- Puri Rath Yatra (dates) ----
    RATH + [2017, 6, "2017-06-25", "", "", "",
            "https://web.archive.org/web/20210924060339id_/https://documents.doptcirculars.nic.in/D2/D02est/12_8_2016-JCA-2-24062016A.pdf",
            "Date from the central government holiday list. No official attendance series found."],
    RATH + [2018, 7, "2018-07-14", "", "", "",
            "https://web.archive.org/web/20240619151057id_/https://documents.doptcirculars.nic.in/D2/D02est/12_3_2017-JCA-2-14062017.pdf",
            "Date from the central government holiday list."],
    RATH + [2019, 7, "2019-07-04", "", "", "", RATHWIKI, "Date from the Wikipedia table."],
    RATH + [2020, 6, "2020-06-23", "", "", "", RATHWIKI, "Date from the Wikipedia table. Held without the public under COVID-19 orders (not re-verified here)."],
    RATH + [2021, 7, "2021-07-12", "", "", "", RATHWIKI, "Date from the Wikipedia table. Held without the public under COVID-19 orders (not re-verified here)."],
    RATH + [2022, 7, "2022-07-01", "", "", "", RATHWIKI, "Date from the Wikipedia table."],
    RATH + [2023, 6, "2023-06-20", "", "", "",
            "https://web.archive.org/web/20220717230825id_/https://documents.doptcirculars.nic.in/D2/D02est/Naresh_NIC_1_20220616164953373JH62n.pdf",
            "Date from the central government holiday list; matches the Wikipedia table."],
    RATH + [2024, 7, "2024-07-07", "", "", "", RATHWIKI, "Date from the Wikipedia table."],
    RATH + [2025, 6, "2025-06-27", "", "", "", RATHWIKI, "Date from the Wikipedia table."],
    RATH + [2026, 7, "2026-07-16", "2026-07-24", "", "",
            "https://www.outlookindia.com/brand-studio/jagannath-rath-yatra-2026-date-history-significance-and-rituals-explained",
            "16 Jul 2026 also on the Odisha Tourism listing; the return journey is nine days later every year."],
    # ---- Ganga Sagar ----
    GS + [2019, 1, "", "2019-01-15", 3000000, "official claim (via PTI)",
          "https://www.business-standard.com/article/pti-stories/30-lakh-ganga-sagar-pilgrims-take-holy-dip-on-makar-sankranti-119011500619_1.html",
          "Over 30 lakh by Makar Sankranti." + SNIP],
    GS + [2020, 1, "", "2020-01-15", 3100000, "official claim (via PTI)",
          "https://business-standard.com/article/pti-stories/31-lakh-pilgrims-take-holy-dip-at-ganga-sagar-on-makar-120011501088_1.html",
          "Over 31 lakh." + SNIP],
    GS + [2024, 1, "2024-01-08", "2024-01-15", 10000000, "official claim (state minister, via press)",
          "https://deccanherald.com/india/west-bengal/nearly-one-crore-pilgrims-take-holy-dip-at-gangasagar-on-makar-sankranti-2849075",
          "Nearly one crore; the same minister had said 65 lakh by the day before. State claims jumped from about 30 lakh to one crore within a few years and are not comparable over time." + SNIP],
    GS + [2026, 1, "", "2026-01-13", 6000000, "official claim (state minister, via press)",
          "https://www.deccanherald.com/amp/story/india%2Fwest-bengal%2Flakhs-of-pilgrims-take-holy-dip-on-makar-sankranti-heavy-rush-at-gangasagar-mela-3861535",
          "PARTIAL: 60 lakh said to have arrived by the day before the main bath on 14 Jan 2026." + SNIP],
    # ---- Magh Mela ----
    MAGH + [2026, "", "2026-01-03", "2026-02-15", 220000000, "official claim (district magistrate)",
            "https://www.thestatesman.com/india/magh-mela-concludes-on-maha-shivratri-over-22-crore-devotees-take-holy-dip-in-prayagraj-1503557284.html",
            "Over 22 crore holy dips in 44 days; cumulative dips, not unique visitors. No comparable totals found for 2018-2024 (2019 and 2025 were Kumbh years)."],
    # ---- Pushkar Fair (dates) ----
    PUSHKAR + [2019, 11, "2019-11-05", "2019-11-12", "", "", "https://en.wikipedia.org/wiki/Pushkar_Fair", "Dates only; no yearly count published (commonly described as over 2 lakh visitors)."],
    PUSHKAR + [2024, 11, "2024-11-09", "2024-11-15", "", "", "https://www.incredibleindia.gov.in/en/festivals-and-events/pushkar-camel-fair", "Dates only."],
    PUSHKAR + [2025, 10, "2025-10-30", "2025-11-05", "", "", "https://blog.wego.com/pushkar-mela/", "Dates from a travel blog citing Rajasthan Tourism."],
    PUSHKAR + [2026, 11, "2026-11-17", "2026-11-24", "", "", "https://blog.wego.com/pushkar-mela/", "Dates from a travel blog citing Rajasthan Tourism."],
    # ---- Shirdi, Pandharpur ----
    SHIRDI + [2025, "", "2025-04-01", "2026-03-31", 30000000, PRESS,
              "https://newsarenaindia.com/states/shirdi-sai-sansthan-gets-rs-660-cr-donations-in-2025-26/80238",
              "Over three crore in the past year, reported with the 2025-26 financial-year donations; exact window unclear. No year-wise trust series found."],
    PANDH + [2025, 7, "", "", 2740000, "railway release (via press)",
             "https://www.freepressjournal.in/amp/mumbai/ashadhi-fair-2025-solapur-division-of-central-railway-runs-239-trains-serves-2-lakh-devotees-with-compassion-care",
             "27.4 lakh arrivals per a Central Railway release; police preliminary estimate was 15-20 lakh "
             "(https://www.lokmattimes.com/maharashtra/ashadhi-ekadashi-2025-5-km-long-queue-as-lakhs-of-pilgrims-flood-pandharpur-a525). "
             "Ashadhi Ekadashi dates by year were not compiled; no official series found."],
    # ---- Ayodhya ----
    AYOD + [2021, "", "2021-01-01", "2021-12-31", 15743390, TOUR, AYO, "State tourism department figure; counts all visits, not unique people."],
    AYOD + [2022, "", "2022-01-01", "2022-12-31", 23900000, TOUR, AYO, "Reported as 2.39 crore; another report says about 2.20 crore."],
    AYOD + [2023, "", "2023-01-01", "2023-12-31", 57500000, TOUR, AYO, "Reported as 5.75 crore; another report says 5.57 crore."],
    AYOD + [2024, "", "2024-01-01", "2024-12-31", 164400000, TOUR, AYO, "Reported as 16.44 crore; first year after the temple opened."],
    AYOD + [2025, "", "2025-01-01", "2025-06-30", 238214737, TOUR,
            "https://www.freepressjournal.in/uttar-pradesh/deepotsav-2025-ayodhya-records-historic-2382-crore-visitors-between-january-and-june-highest-ever-since-2017",
            "PARTIAL: January to June 2025 only, inflated by Maha Kumbh spill-over. No full-year figure found."],
    # ---- Kashi Vishwanath ----
    KASHI + [2023, "", "2021-12-13", "", 129224000, "official claim (temple trust / state, cumulative)",
             "https://www.lokmattimes.com/national/13-cr-pilgrims-visited-kashi-vishwanath-dham-in-two-years",
             "CUMULATIVE since the corridor opened, as reported about 11 Dec 2023 (12,92,24,000)."],
    KASHI + [2024, "", "2021-12-13", "", 191300000, "official claim (temple trust / state, cumulative)",
             "https://www.latestly.com/agency-news/india-news-after-the-construction-of-the-kashi-vishwanath-corridor-nearly-19-13-crore-devotees-visit-the-temple-6492554.html",
             "CUMULATIVE since opening, as reported mid Dec 2024 (19.13 crore)."],
    KASHI + [2025, "", "2021-12-13", "2025-09-30", 252800000, "official claim (state, via All India Radio)",
             "https://www.newsonair.gov.in/kashi-vishwanath-dham-corridor-boosts-uttar-pradesh-economy-by-%E2%82%B91-25-lakh-crore-since-2021",
             "CUMULATIVE since opening, to 30 Sep 2025 (25.28 crore)."],
    KASHI + [2025, "", "2021-12-13", "", 260000000, "official claim (cumulative, via press)",
             "https://www.thestatesman.com/india/kashi-vishwanath-dham-completes-four-years-with-260-million-visitors-1503524998.html",
             "CUMULATIVE at the four-year mark, Dec 2025 (headline figure, page not opened)."],
    KASHI + [2026, "", "2021-12-13", "", 329300000, "official claim (cumulative, via press)",
             "https://www.uniindia.com/north-india/varanasi-kashi-vishwanath-devotees-visit/272242",
             "CUMULATIVE to early Dec 2026 (32.93 crore). UNCERTAIN SOURCE: figure from search-result text; the exact page was not pinned down."],
    KASHI + [2023, "", "2023-01-01", "2023-06-30", 20000000, "official claim (temple trust CEO, via press)",
             "https://sentinelassam.com/more-news/national-news/kashi-vishwanath-temple-sees-record-rise-in-donations-pilgrim-footfall",
             "Over 2 crore in January to June 2023 (monthly tables in the same report sum to about 2.30 crore). UNCERTAIN SOURCE: page not opened."],
    KASHI + [2024, "", "2024-01-01", "2024-06-30", 33400000, "official claim (temple trust CEO, via press)",
             "https://sentinelassam.com/more-news/national-news/kashi-vishwanath-temple-sees-record-rise-in-donations-pilgrim-footfall",
             "About 3.34 crore in January to June 2024. UNCERTAIN SOURCE: page not opened."],
    # ---- Ujjain / Mahakal ----
    MAHAKAL + [2022, "", "", "", 15000000, "official estimate (via PTI)",
               "https://theprint.in/india/tourist-footfall-could-double-after-mahakal-lok-opening-ujjain-smart-city-ceo/1161886",
               "Annual temple footfall of about 1.5 crore BEFORE the corridor opened on 11 Oct 2022; a round estimate, not a count for calendar 2022."],
    UJJ + [2023, "", "2023-01-01", "2023-12-31", 52800000, TOUR, SWARAJYA, "State tourism department city figure (5.28 crore)."],
    UJJ + [2024, "", "2024-01-01", "2024-12-31", 73200000, TOUR, SWARAJYA, "Reported as 7.32 crore by the tourism board and 7.23 crore in this article."],
    UJJ + [2025, "", "2025-01-01", "2025-12-31", 81400000, TOUR, SWARAJYA, "State tourism department city figure (8.14 crore)."],
    MAHAKAL + [2025, "", "2025-01-01", "2025-12-15", 55000000, "official count (temple management committee, via press)", SWARAJYA,
               "PARTIAL YEAR to 15 Dec 2025. Temple count, not comparable with the city tourism figures."],
    # ---- Statue of Unity ----
    SOU + [2018, "", "2018-11-01", "2018-12-31", 450000, TICK, SOU_TOI, "Two months only (opened 1 Nov 2018). Figures as tabulated on Wikipedia from this article."],
    SOU + [2019, "", "2019-01-01", "2019-12-31", 2745000, TICK, SOU_TOI, "27.45 lakh."],
    SOU + [2020, "", "2020-01-01", "2020-12-31", 1281000, TICK, SOU_TOI, "12.81 lakh; closed for several months for COVID-19 (closure dates not compiled)."],
    SOU + [2021, "", "2021-01-01", "2021-12-31", 3434000, TICK, SOU_TOI, "34.34 lakh."],
    SOU + [2022, "", "2022-01-01", "2022-12-31", 4600000, TICK, SOU_TOI, "46 lakh."],
    SOU + [2023, "", "2023-01-01", "2023-12-31", 5000000, TICK, SOU_TOI, "50 lakh."],
    SOU + [2024, "", "2024-01-01", "2024-12-31", 5825000, TICK,
           "https://deshgujarat.com/2025/01/03/over-58-lakh-tourists-flock-to-sou-in-2024-breaking-all-previous-yearly-records/",
           "Reported as over 58 lakh (58.25 lakh). No 2025 figure found."],
]


def main():
    d = p.pulse_districts()
    labels = set(zip(d["state"], d["district"]))
    by_state = {}
    for s, x in labels:
        by_state.setdefault(s, []).append(x)

    # Aurangabad was renamed; use whichever label Pulse carries.
    aur = next((x for x in sorted(by_state.get("maharashtra", []))
                if "aurangabad" in x or "sambhaji" in x), "")
    for r in events:
        if r[5] == "AURANGABAD_LABEL":
            r[5] = aur

    problems = []

    def check(rows, cols, name, date_cols):
        for r in rows:
            if len(r) != len(cols):
                problems.append(f"{name}: wrong width {len(r)} for {r[0]}")
                continue
            rec = dict(zip(cols, r))
            ps, pd_ = rec["pulse_state"], rec["pulse_district"]
            if (ps or pd_) and (ps, pd_) not in labels:
                near = difflib.get_close_matches(pd_, by_state.get(ps, []), n=3)
                problems.append(f"{name}: no Pulse label for ({ps!r}, {pd_!r}) in {r[0]}; close: {near}")
            for c in date_cols:
                if rec[c]:
                    dt.date.fromisoformat(rec[c])
            if not str(rec["source_url"]).startswith("http"):
                problems.append(f"{name}: missing source_url for {r[0]}")
            v = rec.get("attendance", rec.get("visitors"))
            if v != "" and not isinstance(v, int):
                problems.append(f"{name}: non-integer figure for {r[0]}")

    check(events, EVENT_COLS, "events", ["start_date", "end_date"])
    check(counts, COUNT_COLS, "pilgrim_counts", ["period_start", "period_end"])

    os.makedirs(OUT, exist_ok=True)
    for fname, cols, rows in [("events.csv", EVENT_COLS, events), ("pilgrim_counts.csv", COUNT_COLS, counts)]:
        with open(os.path.join(OUT, fname), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        filled = sum(1 for r in rows if r[cols.index("attendance" if "attendance" in cols else "visitors")] != "")
        print(f"{fname}: {len(rows)} rows, {filled} with a figure")
    print("Aurangabad label used:", repr(aur))
    print("problems:", len(problems))
    for x in problems:
        print("  ", x)


if __name__ == "__main__":
    main()
