# Rainfall, crop output and PhonePe

No individual crop showed robust evidence that monsoon deficits reduced PhonePe payments through lower production. Of 90 crop and season combinations across 28 crops, 40 combinations across 17 crops met the primary screening thresholds. The other 50 lack sufficient evidence for inference. Rabi maize had an estimated indirect change of −0.80% in transaction count (joint p = 0.128).

## Reproduce from the repository root

Use Python 3.12 in a separate virtual environment. The versions below are specific to this analysis. The script reads [three local inputs](../../data/crop_mechanism/) and regenerates the three CSVs alongside the script.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r analysis/crop_mechanism/requirements.txt
.venv/bin/python analysis/crop_mechanism/test_crops.py
```

## Methods

Run test_crops.py with Python, pandas, numpy and openpyxl. Uses the project's UPAg final production estimates, District matches in the rice workbook, and district_quarter_panel.csv.gz. Crop years start in 2018–2024. Use summary.csv for primary estimates in percent, primary.csv for log coefficients, and all_tests.csv for all windows and sensitivity samples. Blank estimates are unavailable. Total overlaps seasonal data and is not independent replication.

The exposure is Q3 rainfall more than one local SD below normal in the crop starting year, compared with within one SD. Models include a wet indicator, district and state-by-year fixed effects and payment-quarter rainfall z (except same Q3). Q4+0 means October–December of the starting year. Rabi uses following Q2, Summer and annual use following Q3. Kharif checks use same Q3 and following Q1. These windows approximate timing, not local harvest dates. Rabi and Summer test carryover of monsoon deficits. Same Q3 may precede output.

a is the deficit coefficient on log production. b is the log production coefficient on log payments holding deficit and controls fixed. total omits production, direct includes it. indirect = a*b = total minus direct in log units. Summary percentages use 100*expm1(coefficient) separately. The zero sensitivity uses log(1 + reported production times 100000), with missing values excluded. Rounding may generate zeros. Payment value is nominal INR.

Two-sided restricted score sign flips at state level use all sign patterns up to global reversal through 14 contributing states, otherwise 19999 random draws plus the observed statistic. Inference is approximate and relies on independent, sign-symmetric state scores. states_a/b count nonzero score contributions. Joint significance requires both paths, so p_joint is the larger p-value. Expected signs are a < 0 and b > 0. Holm correction spans both outcomes and all tested crop-season rows within each window/sample family. Exploratory eligibility requires 100 observations, 10 dry observations and six contributing states for both paths. Sparse estimates are descriptive only. Unmeasured output-payment confounding, sample selection, few states and short panels limit causal interpretation.
