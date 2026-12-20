# Rainfall deficits and PhonePe transactions

Unusually dry July–September quarters were associated with fewer PhonePe transactions under both rainfall measures. The estimated count decline was 3.02% with IMD and 4.22% with CHIRPS v3. The IMD estimate had a wider 95% confidence interval (−8.34% to +2.60%) than the CHIRPS estimate (−8.26% to approximately 0.00%).

| Rainfall deficit and payment outcome | IMD estimate | IMD p-value | CHIRPS v3 estimate | CHIRPS v3 p-value |
|---|---:|---:|---:|---:|
| July–September deficit and Q3 transaction count | −3.02% | 0.270 | −4.22% | 0.050 |
| July–September deficit and Q3 total rupee value | −0.98% | 0.550 | −2.50% | 0.247 |
| June–September monsoon deficit and Q3 transaction count | −3.79% | 0.293 | −3.93% | 0.126 |
| June–September monsoon deficit and Q3 total rupee value | −2.22% | 0.182 | −2.61% | 0.404 |
| June–September monsoon deficit and Q4 transaction count | −3.18% | 0.177 | −4.14% | 0.025 |
| June–September monsoon deficit and Q4 total rupee value | −2.19% | 0.046 | −3.15% | 0.258 |

## Matched comparison

Both models use 239 districts that were at least 75% rural in the 2011 Census, with 1,673 observations per quarter-specific model in 2018–2024. Rainfall is area-weighted on common 2011 district boundaries. Each product uses its own district and period averages and standard deviations from 1991–2020. A deficit is more than one standard deviation below normal. The reference group is within one standard deviation of normal. A district needs 90% rainfall grid coverage for the included months. IMD identified 222 dry July–September observations, CHIRPS identified 212, and both identified 103. [Census population data](https://censusindia.gov.in/nada/index.php/catalog/6191) · [2011 district boundaries](https://github.com/datameet/maps/tree/master/Districts/Census_2011)

The models use log PhonePe counts or total rupee value, district and state-by-year fixed effects for the selected quarter, and state-clustered standard errors. The Q4 models also control for Q4 rainfall. P-values are two-sided and unadjusted for multiple comparisons. The lagged estimates and the 2021–2024 estimates are available with the main results. [PhonePe Pulse release](https://github.com/PhonePe/pulse/tree/257bf38e3095020f9f516c4c72c10bdc348781b1)

## Files and reproduction

- [Full estimates](matched_estimates.csv) contains coefficients, confidence intervals, p-values and sample sizes.
- [District monthly rainfall](data/district_monthly_rainfall_1991_2024.csv.gz) contains the area-weighted June–December CHIRPS and IMD inputs used to calculate the 1991–2020 baselines and 2018–2024 anomalies. The `coverage` field is the minimum share of district grid area with valid rainfall in the month. [CHIRPS v3](https://chc.ucsb.edu/data/chirps3) · [IMD gridded rainfall](https://imdpune.gov.in/cmpg/Griddata/Rainfall_25_NetCDF.html)
- [District quarter payments](data/district_quarter_payments_2018_2024.csv.gz) contains the PhonePe observations for the 242 rural districts before the common rainfall coverage filter.
- [CHIRPS v3 India raster](data/chirps-v3.0.monthly.india.2016-to-2026-09.nc) contains the January 2016–September 2026 monthly India subset. The district rainfall file contains the earlier baseline inputs. The raster uses the repository’s Git LFS convention. [CHIRPS v3 archive](https://chc.ucsb.edu/data/chirps3)

With R and `data.table` installed, run `Rscript reproduce.R` from this folder to regenerate the estimates from the district rainfall and payment inputs.
