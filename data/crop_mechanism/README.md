# Inputs for the [crop mechanism analysis](../../analysis/crop_mechanism/)

These are the three input files used in the original analysis. The panel and workbook are derived project snapshots.

- raw/apy_district.csv.gz contains the complete UPAg district area, production and yield series, losslessly compressed from the project CSV. [Source mirror](https://github.com/herrrickshaw/india-mandi-arrivals/blob/main/data/upag/apy_district.csv.gz). The script selects production from 2018–19 through 2024–25.
- raw/district_quarter_panel.csv.gz combines district PhonePe transactions with CHIRPS rainfall for 2018 Q1 through 2026 Q2. The script uses the main sample flag, rainfall anomalies, dry and wet indicators and logged transaction counts and values.
- raw/PhonePe and Kharif Rice.xlsx supplies the District matches sheet linking PhonePe and UPAg districts with the primary rural sample flag. All crop production including rice comes from UPAg.

SHA256SUMS lists hashes of the stored files.
