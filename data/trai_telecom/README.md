# TRAI telecom subscribers by service area

Source: Telecom Regulatory Authority of India, "The Indian Telecom Services Performance Indicators", the 36 quarterly reports for quarters ending December 2017 to September 2026, retrieved 16 December 2026 from the [report listing](https://www.trai.gov.in/release-publication/reports/performance-indicators-reports). `raw/qpir_<year>q<quarter>.pdf` are the unchanged PDFs. `analysis/prepare_trai_telecom.py` reads their text layer and rebuilds every table here.

## Files

- `service_area_quarter.csv`: 22 telecom service areas × 36 quarters (792 rows), stocks on the last day of the quarter, in millions. Wireless subscribers and internet subscribers each come with rural and urban parts. Internet is split into broadband and narrowband. `mobile_*` is the "Wireless (Mobile)" table, printed from March 2025. Internet and broadband totals are the sum of the printed rural and urban cells.
- `service_area_states.csv`: one row per Pulse state (36) with the group of service areas that serves it. Join Pulse to TRAI on `area_group` after summing both sides. Do not divide a group among its states.
- `state_table_check.csv`: for each report and group, wireless subscribers summed over service areas beside the sum of the member states in the same report's State/UT table.

Every table is reconciled to its printed All India row (largest gap allowed 0.13 million, from rounding 22 rows), and rural plus urban equals the total within 0.02 million.

## Geography

A service area is a licence area, not a state. The 22 service areas form 19 groups that cover whole Pulse states, and 12 of the groups hold more than one state: Andhra Pradesh with Telangana, Bihar with Jharkhand, Madhya Pradesh with Chhattisgarh, Maharashtra and Mumbai with Goa, West Bengal and Kolkata with Sikkim and the Andaman and Nicobar Islands, UP (East) and UP (West) with Uttarakhand, North East for six states, Gujarat with Dadra and Nagar Haveli and Daman and Diu, Kerala with Lakshadweep, Punjab with Chandigarh, Tamil Nadu with Puducherry, Jammu & Kashmir with Ladakh. The reports print tele-density only for these groups, so `wireless_teledensity_pct` repeats on both members of a pair.

The state mergers are stated in the notes under the tele-density table of every report. The union territories are not named there. They were placed by arithmetic: in 34 of 36 reports each group's service-area total equals the sum of its member states in the State/UT table within 0.05 million. The September 2018 and December 2019 State/UT tables add up to All India but allot states differently (September 2018 prints Daman & Diu at 2.47 million against 0.38 million in neighbouring quarters).

Delhi is the exception that cannot be repaired. The Delhi service area also serves Ghaziabad and Noida in Uttar Pradesh and Gurgaon and Faridabad in Haryana, so it holds more subscribers than Delhi state (median gap 14.5 million) and the Haryana and Uttar Pradesh groups hold fewer than their states. The four groups Delhi, Haryana, Punjab and Uttar Pradesh add up to their states together, not one by one. Punjab's service area exceeds Punjab plus Chandigarh by up to 0.19 million.

## Breaks in the series

Each quarter is taken from its own report. Later restatements are not applied.

- June 2018: Aircel closed its service and gave no data. Wireless subscribers fall 14–19% in one quarter in Assam, Jammu & Kashmir, North East and Tamil Nadu. The same report records Telenor's merger into Bharti Airtel.
- March 2018: internet subscribers in Himachal Pradesh jump 78% (3.89 to 6.94 million) and fall back next quarter while Haryana dips and rebounds. Treat both as a reporting error.
- September and December 2019: Jammu & Kashmir internet subscribers fall from 6.95 million in June 2019 to 4.87 and 4.46 million, then recover to 7.68 million in March 2020.
- March 2020 and March 2021: the population base for tele-density changes to the Technical Group projections (2011–2036 from March 2021).
- December 2022: Delhi's tele-density is printed as a dash, and Gujarat's total tele-density is printed as 70.48, the same as its rural figure.
- March 2023: reports define broadband as 2 Mbps or more. The December 2022 report still uses 512 Kbps.
- March 2025: 5G fixed wireless access subscribers move from wireline to wireless. The reports add a separate "Wireless (Mobile)" table from this quarter.
- December 2025: Bharti Airtel starts counting machine-to-machine SIMs as wireless subscribers. All India wireless rises from 1,182 to 1,259 million in one quarter and the Delhi service area from 57 to 75 million.
- March 2026: internet subscribers rise from 1,029 to 1,093 million. The June 2026 report labels the totals "with M2M" and gives 1,002.50 million without M2M for March 2026.
- Delhi's rural and urban tele-density are never printed. Kerala's are missing in five quarters and Himachal Pradesh's in one.
