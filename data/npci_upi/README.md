# Monthly UPI transactions

| File | Geography and coverage | Measure |
| --- | --- | --- |
| `phonepe_india_month.csv` | India, April 2020–October 2026 | 79 monthly PhonePe UPI payer-app transaction counts. Transaction value is available for 76 months. January–March 2022 have counts only. |
| `all_upi_state_month.csv` | 36 states and union territories, April 2023–October 2026 | 1,548 state-months of geographically assigned transactions across UPI apps. |
| `all_upi_district_month.csv` | March–October 2026, 780 district rows per month | 6,240 district-months across UPI apps. Two records have missing counts and values. The reporting labels change within the period. Use the state and source district slug together. |

Counts are transactions and values are nominal rupees. The extracts convert the published compilation’s crore values to rupees using 1 crore = 10,000,000 rupees. Empty fields preserve unavailable figures. NPCI attributes app activity to the payer app. The national series can serve as a monthly PhonePe UPI outcome. Pulse uses its own platform transaction definitions and calendar-quarter reporting. [NPCI ecosystem statistics](https://www.npci.org.in/product/ecosystem-statistics/upi) · [PhonePe Pulse definitions](https://github.com/PhonePe/pulse)

Geographic totals exclude activity without an assigned location. In October 2026 the source index reports 44.35% unclassified. Changes in assignment can affect local growth rates. The tables have separate app and geography dimensions. Multiplying a district’s all-app total by the national PhonePe share would assume uniform adoption. The weekly pincode merchant series described on slide 17 of the CIST deck would require partner access. [Geographic series](https://payments.report/upi/states)

Statistics by the National Payments Corporation of India, compiled by Payments Report. The archived JSON files come from its public downloads and its compilation is licensed under CC BY 4.0. The PhonePe file marks the months sourced from archived tables. We reshaped the downloads, standardized state labels, converted currency units and kept the source district slugs. Rebuild the three CSVs with `python3 analysis/prepare_npci.py` from the repository root. The source manifest records the download URLs and checksums. [PhonePe series](https://payments.report/app/phonepe) · [Payments Report attribution and terms](https://payments.report/legal) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Source manifest](../sources.csv)
