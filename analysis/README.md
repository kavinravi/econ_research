# First results

**Registered users per resident are a stronger indicator of state income than either payment volume or nighttime lights in this sample.** Rainfall, merchandise exports and new company registrations show weaker relationships with changes in payments. All estimates describe associations. Payment adoption, population and the shift from cash can change these measures independently of household welfare.

## State income and the reference study

The CIST slides ask how well public payments *measure* welfare. Slide 11 reports that registered users per resident explain 50% of the variation in state income, compared with 15% for lights. This independent benchmark uses FY 2023–24 nominal per-capita net state domestic product, registered users at 2024 Q1, 2024 projected residents and calendar-2023 mean VIIRS radiance. Each of the 30 matched states and union territories has equal weight.

| Single predictor | Release | In-sample R² |
| --- | --- | ---: |
| Registered users per resident | Study-period archive | 0.54 |
| Registered users per resident | Restated public series | 0.56 |
| Quarterly transactions per resident | Restated public series | 0.16 |
| Quarterly transaction value per resident | Restated public series | 0.16 |
| Nighttime radiance | 2023 VIIRS | 0.20 |

![State income versus PhonePe registrations and night lights](results/exploratory/income_and_payments.png)

Each fit is a separate linear regression in levels with an intercept. Dropping one geography at a time puts the archive user-based R² between 0.50 and 0.65, and the lights R² between 0.12 and 0.30. The state lights measure weights district means by valid pixel counts. Older Andhra Pradesh and Jammu & Kashmir boundaries preclude separate matches for their successor territories, leaving 30 common geographies out of 34 with income. The slides do not specify every transformation or denominator. These choices make this a benchmark against the slides. They do not establish the economic effect of adopting PhonePe. [State observations](results/exploratory/income_benchmark.csv) · [Fits and sensitivity](results/exploratory/income_fits.csv)

Slide 8 provides a separate check on the selected data vintage. The original release gives merchant payments 3.99% of national transaction counts in 2018 Q1 and 61.73% in 2024 Q4, which round to the slide’s 4% and 62%. The restated series labels its category “Retail” and gives it 64.24% in 2018 Q1. Calculate trends entirely within one release. [National category counts and shares](results/exploratory/national_payment_mix_by_release.csv)

## Rainfall and payments

The first weather panel contains all 35 quarters for 11 states and union territories whose boundaries correspond to a single IMD subdivision. For each quarter, we compare rainfall and payment frequency with the same quarter one year earlier. Payment frequency is the number of transactions divided by quarter-end registered users.

| Geography and period | Comparable observations | Estimated change in payments per user for 100 mm more rainfall year over year | 95% interval |
| --- | ---: | ---: | ---: |
| 11 geographies, 2019 Q1–2026 Q3 | 341 | +0.91% | −0.47% to +2.31% |
| Same geographies, through 2024 Q4 | 264 | +1.30% | −0.04% to +2.66% |
| Nine mainland states, 2019 Q1–2026 Q3 | 279 | +0.11% | −0.59% to +0.80% |

The full-sample interval includes declines and increases. Removing Andaman & Nicobar Islands and Lakshadweep brings the estimate close to zero. This broad quarterly measure offers little evidence of a consistent average response and can conceal a short local flood or drought. The [district test](#rainfall-and-payments-across-indias-districts) below replaces this panel for the rainfall question.

The model relates the year-over-year change in log payment frequency to the change in quarterly rainfall. Subtracting each place’s fixed 1971–2020 seasonal normal gives the same year-over-year rainfall difference. State and year-by-quarter fixed effects absorb persistent differences in growth and common shocks. Intervals use state-clustered errors and a t reference with 10 degrees of freedom for the full sample. With few clusters, read these as approximate. The first four quarters supply the comparison year. [Weather panel](results/exploratory/state_quarter_rainfall.csv) · [All specifications](results/exploratory/rainfall_fits.csv)

## Districts, businesses and migration

- **District growth and lights.** Bihar and Kerala supply a 52-district, fully matched pilot for 2018–2024. Across districts within Bihar, growth in transaction counts and growth in mean radiance had a correlation of −0.03. Within Kerala it was +0.50. Pooling the states gives −0.40. State differences materially change the comparison, so the pooled number is a poor guide to a typical district. Growth is the log difference between the two complete calendar years. The five spelling aliases used in the join are explicit in the script. Broader coverage needs a dated boundary crosswalk. [District-year panel](results/exploratory/bihar_kerala_district_year.csv) · [District changes](results/exploratory/bihar_kerala_district_changes.csv)
- **Business registrations and exports.** States with above-average annual payment-count growth had only weakly higher growth in new company registrations (r = 0.11, 242 state-year pairs) or merchandise exports (r = 0.09, 168 pairs). Both comparisons remove each financial year’s mean log growth for each variable over the same set of states. They use full April–March years and positive values in consecutive years. The company series covers registered companies, a subset of new businesses. Export values are nominal US dollars. [Fiscal-year panel](results/exploratory/state_fiscal_year.csv) · [Growth correlations and periods](results/exploratory/fiscal_growth_associations.csv)
- **Remittances.** Kerala received 19.7% of India’s inward remittance value in the RBI’s FY 2023–24 survey. It accounted for 0.83% of national PhonePe P2P transaction counts over the same four quarters. The two shares describe different flows and units. Public Pulse lacks sender and recipient locations for individual transfers. Use the RBI survey to measure remittances. [State comparison](results/exploratory/state_fiscal_year.csv) · [RBI survey](https://www.rbi.org.in/scripts/BS_ViewBulletin.aspx?Id=23260)
- **Where workers went.** Of 449,110 Indian emigration clearances in 2025, 200,686 were for work in the UAE and 136,812 for Saudi Arabia. The state-of-origin series can be joined to PhonePe by complete calendar year. The two MEA tables publish separate origin and destination totals. An individual worker’s route, the stock of workers abroad and the amount sent home cannot be inferred from these counts. [Origin-state payments panel](results/exploratory/payments_and_emigration_calendar_year.csv) · [Destination-country series](../data/mea_emigration/destination_country_calendar_year.csv)

## Next investigation

Test whether districts exposed to unusually wet or dry conditions see a change in total payment activity. Bihar and Kerala already have checked district keys for the lights comparison. District rainfall and flood footprints would make this extension possible. Compare the result with state-level retail transactions to see whether transfers and purchases behave differently. Weekly merchant or pincode data, if access is granted, would permit a more direct test of how quickly local spending recovers.

## District-quarter master

The [master CSV](results/merged_district_quarter_restated_count.csv.gz) puts one district-quarter on each row. The [column guide](results/columns_district_quarter_restated_count.csv) identifies the original source, geography, frequency and coverage of each field. Months within a quarter are numbered in order. In Q3, for example, `state_rain_anomaly_mm_m1` gives July rainfall minus its local normal. Fields ending in `_in_<subdivision>` refer to the named IMD subdivision. Local rainfall is available for 11 whole-state matches.

The table combines the selected Pulse release with rainfall, nighttime lights, income, population, registrations, exports, remittances, emigration and monthly UPI. State and national series repeat across district rows. The notebook keeps the two Pulse release definitions separate. It also exports a [state-quarter table](results/merged_state_quarter_restated_count.csv.gz). Use the observed monthly UPI panels for work that needs a monthly outcome.

## Monthly analysis

The [merging notebook](merging.ipynb) provides a national monthly PhonePe UPI outcome and a separate [state-month all-app UPI and rainfall panel](results/all_upi_state_month_rainfall.csv). The quarterly panels also include the preceding full quarter’s state-level all-app UPI count. The [monthly source notes](../data/npci_upi/README.md) describe the geographic and date coverage.

## Source-group regressions and PCA

Run [feature_groups.ipynb](feature_groups.ipynb) from top to bottom to reproduce the 512-subset comparisons and the [PCA dataset](results/feature_groups/district_quarter_pca.csv.gz). With Git LFS data present, install JupyterLab and the kernel dependencies from the repository root with `python3 -m pip install -r analysis/requirements.txt jupyterlab`, then open `python3 -m jupyter lab analysis/feature_groups.ipynb`. All feature transformations, model fits and export steps are in the notebook.

The default experiment uses pooled 2023–2025 validation to compare all nine research topics and holds out 2026 Q1–Q3. The previous district count and calendar terms gave the lowest validation error in the history-adjusted comparison. On 2,348 held-out district-quarters they gave a log RMSE of 0.0800, compared with 0.0833 for all raw topics and 0.1005 for all PCA topics. The reduced table preserves all 27,411 rows and has 37 source scores plus the original keys, outcome and prior-count control. Its PCA basis uses pre-2026 data. [Subset scores](results/feature_groups/subset_scores.csv) · [Paired group comparisons](results/feature_groups/group_contributions.csv) · [Holdout scores](results/feature_groups/holdout_scores.csv) · [Component weights](results/feature_groups/pca_loadings.csv)

## Rainfall and settlement composition in Bihar

[Rainfall and district density](rainfall_density.ipynb) joins 38 PhonePe districts to Census 2011 density and urban population share. It compares pooled and district random-intercept regressions on 2025 Q1 through 2026 Q3. The baseline with payment history, calendar controls, population and rainfall had the lowest held-out log RMSE (0.1679).

## Rainfall, rice, wages and payments in Bihar

**A larger Kharif rice harvest shows no detectable effect on PhonePe transactions, and farm wages do not carry one either.** The [report](results/bihar_rain_rice/bihar_rain_rice_wages.pdf) follows up an internal note on the chain rain → rice → farm income and wages → payments for 38 districts and harvest years 2018–2023. Every model compares a district with itself across years, net of the statewide change in each year.

| Link | Estimate | 95% interval | p |
| --- | ---: | ---: | ---: |
| June–September rain → rice output, per SD of rain | +8.4% | +3.0% to +14.1% | 0.003 (placebo monsoons 0.019) |
| Rice output → October–December transaction count, elasticity | −0.024 | −0.108 to +0.061 | 0.58 |
| Rice output → October–December farm wage, elasticity | −0.017 | −0.124 to +0.090 | 0.75 |
| Farm wage → October–December transaction count, elasticity | −0.234 | −0.499 to +0.030 | 0.081 (wild bootstrap 0.18) |
| Rain → rice → wage → payments, per SD of rain | +0.03% | −0.17% to +0.37% | |

The design detects a rice elasticity of about 0.12 or more with 80% power. Kharif rice is about 3.5% of Bihar’s income, so an effect of the size that share implies would not be visible here. Rainfall is similar across neighbouring districts, so district-clustered p-values overstate rainfall effects: 53% of placebo monsoons pass the clustered 5% test for payments. Use the placebo-monsoon or spatial p-values. Wages are men’s field-labour rates from Agricultural Wages in India and cover 212 of the 228 district-years. District income for these years was not found: the state’s February 2026 State Domestic Product publication has state-level tables only. [Rain and rice](results/bihar_rain_rice/rain_to_rice.csv) · [Rice and payments](results/bihar_rain_rice/rice_to_payments.csv) · [Wages and public works](results/bihar_rain_rice/income_and_wages.csv) · [Routes](results/bihar_rain_rice/chain_with_wages.csv) · [Bayesian estimates](results/bihar_rain_rice/bayes_robust_update.csv) · [District-year panel](results/bihar_rain_rice/district_year_panel.csv)

```sh
python3 analysis/prepare_bihar.py     # tidy crops, rainfall, wages and public works from the raw snapshots
python3 analysis/bihar_rain_rice.py   # estimates, bootstrap and placebo tests (a few minutes)
python3 analysis/bihar_bayes.py       # prior sensitivity and the PyMC network
python3 analysis/bihar_report.py      # figures and the PDF
```

## Rainfall and payments across India’s districts

**Rainfall does not move district PhonePe transactions by any amount worth modelling.** The [report](results/india_rain/india_rain_payments.pdf) tests the hypothesis in 788 districts with rainfall measured for each district. Every model compares a district with its own trend and with the other districts of its state in the same year. Significance is judged against placebo rainfall: each test is re-run 2,000 times with every year’s rainfall map swapped for that of a random year from 1981–2016.

| Rainfall | Effect on transactions | 95% interval | Placebo p |
| --- | ---: | ---: | ---: |
| Monsoon, each SD wetter, next 12 months | −0.5% | −1.3% to +0.3% | 0.20 |
| Monsoon 1 SD drier than normal, next 12 months | −0.1% | −1.3% to +1.2% | 0.87 |
| Monsoon 1 SD wetter than normal, next 12 months | −0.8% | −2.1% to +0.4% | 0.17 |
| Quarter 1 SD drier than normal, same quarter | +0.4% | −0.6% to +1.4% | 0.47 |
| Quarter 1 SD wetter than normal, same quarter | 0.0% | −0.8% to +0.8% | 0.90 |

A joint test of the 26 effects fixed before the real rainfall was used gives p = 0.59. Eleven other designs, samples, outcomes and rainfall sources agree.

- **Rain does register in farming.** A monsoon one SD drier than normal cuts kharif output by 5.7% (placebo p = 0.002). Extra rain adds nothing. The loss is not visible in farm wages, night lights or payments.
- **The slide deck’s dry-quarter effect of 2–4% does not hold.** It lies outside the same-quarter interval. Rebuilt here, the deck’s one significant rung has p = 0.16 against placebo rainfall, and its subdivision-clustered 5% test calls placebo rainfall significant 14–19% of the time.
- **One question stays open.** Lost farm income alone would predict about −0.3% per dry SD, assuming monsoon crops are 5% of district income. That is too small for these data to confirm or exclude.

[Pre-specified tests](results/india_rain/family_tests.csv) · [Twelve-month averages](results/india_rain/year_average.csv) · [Robustness](results/india_rain/robustness.csv) · [Crops](results/india_rain/mechanism_crops.csv) · [Wages](results/india_rain/mechanism_farm_wages.csv) · [Public works](results/india_rain/mechanism_public_works.csv) · [Night lights](results/india_rain/mechanism_night_lights.csv) · [Deck ladder](results/india_rain/deck_ladder_placebo.csv) · [Verdict quantities](results/india_rain/verdict.csv)

```sh
python3 analysis/prepare_india.py fetch     # 2.3 GB of rainfall grids, boundaries and public-works rows into .cache_raw/
python3 analysis/prepare_india.py           # district rainfall, centroids, census match and public works
python3 analysis/prepare_crops.py           # district crops from the saved report pages
python3 analysis/prepare_awi.py             # district wages from the ten volumes
python3 analysis/india_rain.py select       # choose the design on placebo rainfall only
python3 analysis/india_rain.py              # the 26 pre-specified tests (about ten minutes)
python3 analysis/india_rain.py robustness   # other designs, samples, outcomes and rainfall sources
python3 analysis/india_rain.py exploratory  # extreme seasons and lags, added afterwards
python3 analysis/deck_ladder.py             # the slide deck's ladder against placebo rainfall
python3 analysis/india_mechanism.py         # crops, public works, wages and night lights
python3 analysis/india_verdict.py           # effect sizes ruled out and Bayes factors
python3 analysis/india_report.py            # figures and the PDF
```

`prepare_crops.py` and `prepare_awi.py` each write a `sources_addendum` file whose rows belong in `data/sources.csv`.

## Outside predictors of payments

**District payments rose and fell with foot traffic during 2020–2022.** Each outside source is joined to the restated Pulse panel and put through the same tests in [predictors.py](predictors.py). The main test relates the change in log transactions to the change in the outside series with place and quarter fixed effects, so each place is compared with its own average growth and with the all-India change that quarter. Standard errors are clustered by state, with a wild cluster bootstrap p-value alongside. A second test asks whether the series improves the history-and-calendar forecast from the feature-group notebook on held-out years. [One line per idea, including those that showed nothing](results/predictors/summary.csv).

| Idea | Units and period | Main estimate | 95% interval | Reading |
| --- | --- | --- | --- | --- |
| Foot traffic (Google mobility) | 598 districts, 2020 Q2–2022 Q3 | +3.3% transactions per 10-point rise in retail and recreation visits | +2.6% to +4.0% | Promising |
| Internet shutdowns | 783 districts, 2018 Q2–2026 Q3 | 82% fewer transactions in a quarter shut down throughout | −94% to −47% | Promising; rests on Jammu and Kashmir and Manipur |
| Vehicle purchases (new registrations) | 33 states, 2022 Q1–2026 Q2 | Elasticity of transaction value to registrations 0.16; of transactions 0.25 | 0.13 to 0.20; 0.14 to 0.36 | Promising for value, no forecast gain |
| Goods arriving in a state (incoming e-way bills) | 36 states, 2019 Q3–2026 Q3 | Elasticity of transactions to incoming consignments 0.35 | 0.08 to 0.62 | Promising, no forecast gain |
| District make-up in 2011 (Census) | 609 district areas, 2011 against 2025 | Six 2011 shares explain 43% of within-state differences in transactions per resident | 38% when a state is predicted from the others | Promising for levels and long-run growth, not for quarterly changes |
| GST collected in the state | 36 states, 2019 Q1–2026 Q3 | Elasticity −0.11 | −0.21 to −0.01 | No signal |
| Night lights, all districts (VIIRS) | 608 district areas, annual 2018–2024 | Elasticity of transactions to radiance 0.28 | 0.03 to 0.53 | Weak: only 2020–21 |
| Survey poverty and women's internet use (NFHS-based) | 720 districts, 2019–21 against 2025 | 26% more transactions per resident per 10 points of women's internet use | +17% to +37% | Weak: under half the census fit, and changes predict nothing |
| COVID-19 cases | 635 districts, 2020 Q2–2021 Q3 | +0.8% transactions per log point of new cases, −1.0% a quarter later | +0.1% to +1.4% | Weak: small, mixed sign |
| Bank deposits and credit (RBI) | 762 districts, 2019 Q1–2026 Q3 | Elasticity to deposits 0.01 | −0.01 to 0.03 | No signal |
| Women's cash-transfer schemes | 26 states, 2019 Q1–2026 Q3 | 7% slower growth in a scheme's first year, and in the year before | −11% to −2% | No signal: pre-existing trend |
| Assembly elections | 36 states, 2018 Q2–2026 Q3 | −1.1% in a polling quarter | −3.4% to +1.3% | No signal |
| State inflation (CPI) | 36 states, 2018 Q1–2026 Q3 | Elasticity of value to prices −0.21 | −1.13 to 0.70 | No signal |
| Rural wages (Agricultural Wages in India) | 595 districts in 22 states, 2019 Q1–2024 Q2 | Elasticity of transactions to men's field-labour wage 0.01 | −0.10 to 0.12 | No signal |
| Fuel sales (PPAC) | 33 states, financial years 2019–20 to 2025–26 | Elasticity of transactions to all petroleum products 0.16 | −0.34 to 0.65 | Weak: annual data only |
| Electricity supplied (CEA) | 35 states, 2019 Q1–2026 Q3 | Elasticity 0.15 | −0.11 to 0.41 | Weak: only peak demand relates, and its placebo fails |
| Internet subscribers (TRAI) | 19 groups of telecom areas, 2018 Q4–2025 Q3 | Elasticity 1.65 | −0.53 to 3.82 | No signal: one area's 2019 shutdown |
| Public-works employment (MGNREGA) | 740 districts, 2018–19 to 2025–26 | Elasticity to persondays −0.04 | −0.07 to 0.00 | No signal: shared trend |

- **Foot traffic.** A district whose retail and recreation visits rose 10 percentage points more than usual in a quarter had 3.3% more PhonePe transactions that quarter (bootstrap p < 0.001, 5,321 district-quarters in 33 states). The estimate is positive in each of 2020, 2021 and 2022, holds among districts of the same state in the same quarter (+3.5%), and ranges from +3.0% to +3.4% when any one state is dropped. Grocery, transit and workplace visits give +2.0% to +2.6%, and ten more points of time at home goes with 9.6% fewer transactions. State-level estimates have the same signs but only time at home is clearly different from zero. Lockdowns moved both series, so this is an association. In the one informative holdout year, 2022, retail visits did not improve the forecast (−0.2%) and workplace visits improved it by 3.7%. Google stopped the reports in October 2022, so the series is evidence that Pulse tracks local activity, and cannot serve as a predictor for later quarters. [Estimates](results/predictors/google_mobility_tests.csv) · [By year and within state](results/predictors/google_mobility_robustness.csv) · [Holdout](results/predictors/google_mobility_holdout.csv)
  *Is it only lockdowns?* Comparing districts of the same state in the same quarter, the link is positive in eight of the nine quarters taken separately (not in 2020 Q4), and in the five quarters without a pandemic wave it is 2.0% per 10 points (bootstrap p < 0.001) against 5.9% in wave quarters. Falls count for more than recoveries (6.9% against 2.2% per 10 points). With the five kinds of place in one model, shops and recreation (2.1%), transit (1.2%), groceries (0.8%) and time at home (−8.3%) each matter and workplaces do not. The link is stronger in the most urban third of districts (5.1%) than in the least urban (2.3%). It is a link between swings, not between long-run paths: over the whole two years, districts whose visits recovered more did not gain more transactions (0.4%, p 0.36). A model fitted on 2020–21 forecasts 2022 worse with the quarter's change in visits than without it for transactions (−21%) and slightly better for value (+5%), because the size of the link was much larger during the waves. [Checks by quarter](results/predictors/google_mobility_checks_by_quarter.csv) · [Pooled](results/predictors/google_mobility_checks_pooled.csv) · [Kinds of place](results/predictors/google_mobility_checks_by_place.csv) · [Urban share](results/predictors/google_mobility_checks_by_urban.csv) · [Two years](results/predictors/google_mobility_checks_long_run.csv) · [Forecast](results/predictors/google_mobility_checks_holdout.csv)
- **Internet shutdowns.** A district shut down for a whole quarter has about 82% fewer transactions than its own trend and the national quarter would give (clustered p 0.003, bootstrap p 0.044; 26,614 district-quarters). Every one of the 83 district-quarters with more than 30 shutdown days is in Jammu and Kashmir (2019–20) or Manipur (2023), where shutdowns came with curfew or violence, so the estimate cannot separate the two. It is −64% without Jammu and Kashmir and −90% without Manipur. Comparing districts of the same state in the same quarter gives −77% (bootstrap p < 0.001). Around the first long shutdown, transactions per user fall 0.9 log points in that quarter and 2.9 in the next, and are still 0.2 below after five quarters; the two quarters before show no drop. Shutdowns of up to ten days in a quarter leave no visible mark on quarterly counts, 11 to 30 days go with 9% fewer transactions, and more than 30 with 53% fewer. Outside the two states the estimate for a fully shut quarter is −29% (bootstrap p 0.12), and −35% using district-specific orders only (p 0.06). The previous quarter's shutdown share improves the pooled forecast by 0.4%; the same quarter's share worsens it because the size of the response differs so much between episodes. [Estimates](results/predictors/internet_shutdowns_tests.csv) · [Samples](results/predictors/internet_shutdowns_robustness.csv) · [By length](results/predictors/internet_shutdowns_by_length.csv) · [Path around long shutdowns](results/predictors/internet_shutdowns_event_path.csv) · [Holdout](results/predictors/internet_shutdowns_holdout.csv)
  *Without unrest?* Outside Jammu and Kashmir and Manipur, days are split by the stated reason and districts are compared within a state and quarter. Shutdowns during violence, protest or conflict (491 district-quarters in 24 states) give −0.41 for transactions (bootstrap p 0.003): a day shut down costs about four-tenths of a day's transactions. Shutdowns for an exam, a festival, an election or an official visit (374 district-quarters in 13 states) give −0.22 (interval −0.56 to +0.12, bootstrap p 0.34), half the size and not distinguishable from zero, so unrest may account for part of the drop. Against the rest of India, transactions per user in Jammu and Kashmir fell from 0.42 to 0.04 of the national rate in late 2019, returned to 0.31–0.38 while speeds were held to 2G, and to 0.44 once 4G returned in 2021; Manipur fell from 0.25 to 0.05 in 2023 and took until 2025 to return to 0.24. Speedtest runs do not give a clean check of the trackers' dates: they fall in shut quarters in the two states and rise slightly elsewhere. [By reason](results/predictors/internet_shutdowns_checks_by_reason.csv) · [Episodes](results/predictors/internet_shutdowns_checks_episodes.csv) · [Speedtest runs](results/predictors/internet_shutdowns_checks_connectivity.csv)
- **District make-up in 2011.** Where PhonePe is used in 2025 follows what districts looked like in the 2011 census. Among districts of the same state, ten more percentage points of households with a mobile phone in 2011 go with 29% more transactions per resident in 2025, ten more points of urban population with 20% more, one more point of households with a computer and internet with 12% more, and ten more points of workers in farming with 17% fewer (each bootstrap p < 0.001; 609 areas built from 2011 districts so that later splits do not matter). Urban share, literacy, mobile phones, computers with internet, banking and farm work together explain 43% of within-state differences in transactions per resident, 58% for registered users and 40% for transaction value. Predicting each state's districts from coefficients fitted on the other states still explains 38%, 54% and 34%. Urban share alone gives 32%. Households using a bank in 2011 add almost nothing alone (3%) and carry a negative sign once the others are held fixed. The same shares predict slower growth: transactions grew less from 2019 to 2025 where 2011 literacy and internet access were higher (23% of within-state differences in growth, 18% held out), and a district with twice the 2019 transactions per resident grew about 20% less over the six years. These are level and long-run relations between places. Once last quarter's transactions are known, adding the six shares does not improve the forecast of the next quarter (−0.6% for transactions, +0.4% for value). The denominators are 2011 populations, so fast-growing districts look more intensive than they are. [One at a time](results/predictors/census2011_districts_single.csv) · [Joint](results/predictors/census2011_districts_joint.csv) · [Fit](results/predictors/census2011_districts_fit.csv) · [Catch-up](results/predictors/census2011_districts_catch_up.csv) · [Holdout](results/predictors/census2011_districts_holdout.csv)
- **Vehicle purchases.** A state where new vehicle registrations grew 10% faster over a year had 1.6% faster growth in transaction value (bootstrap p 0.001) and 2.4% faster growth in transactions (clustered p < 0.001, bootstrap p 0.09), using 527 state-quarters in 33 states. Next year's registrations are unrelated to this year's payments (value 0.03, count 0.07), and the value estimate stays between 0.15 and 0.17 when any one state is dropped. Quarter-on-quarter changes agree (value 0.09, count 0.06, both bootstrap p ≤ 0.001). Registered users do not move with registrations, so the link is in use per user. Two-wheelers behave like the total (value 0.14) but next year's two-wheeler growth is also related (0.08), cars are weaker (0.08) and tractors show nothing. The estimate is smaller from 2023 (value 0.06, bootstrap p 0.08; count 0.08), once changes no longer sit on the 2021 lockdown, and without Manipur it is 0.15 for value and 0.22 for count. Adding registrations to the history-and-calendar baseline does not improve forecasts (−0.3%). The series starts in 2021 and lacks Odisha, Telangana and Ladakh.
  *By district.* With each transport office assigned to a district (566 district areas, 10,135 area-quarters), areas compared across the country give 0.10 for transactions (bootstrap p 0.005) and 0.08 for value. Compared only with other areas of the same state in the same quarter, the estimate falls to 0.018 for transactions (bootstrap p 0.012) and 0.015 for value (p 0.002): a 10% rise in registrations goes with 0.2% more transactions, so most of the state-level link is a state-wide swing shared by all its districts. For all vehicles, next year's registrations are as closely related (0.021), a shared local trend and not a lead. Two-wheelers are correctly timed (0.013, bootstrap p 0.002; next year 0.005, p 0.39); cars show nothing (0.001). Quarter-on-quarter changes give 0.035 for transactions and 0.050 for value; from 2023 the estimate is 0.014 (bootstrap p 0.006); dropping any one state leaves 0.016 to 0.021. Forecasts do not improve (−0.2%). [District estimates](results/predictors/vahan_districts_tests.csv) · [Samples](results/predictors/vahan_districts_robustness.csv) · [Timing](results/predictors/vahan_districts_timing.csv) · [Holdout](results/predictors/vahan_districts_holdout.csv)
  [Estimates](results/predictors/vahan_registrations_tests.csv) · [Samples](results/predictors/vahan_registrations_robustness.csv) · [Holdout](results/predictors/vahan_registrations_holdout.csv)
- **Goods arriving and GST.** Year-on-year growth in e-way bills for goods arriving from other states moves with growth in transactions (elasticity 0.35, bootstrap p 0.016) and in transaction value (0.29, p 0.001), using 1,038 state-quarters. Next year's growth in consignments has no relationship with this year's payments (−0.12, p 0.22). The estimate stays between 0.23 and 0.38 when any one state is dropped, is 0.50 among the 25 states above three million residents, and is unchanged net of outgoing bills and GST. It does not improve the pooled 2023–2026 forecast (−1.8%). GST collected in a state does not track payments: the count elasticity is −0.11 (bootstrap p 0.13) and the value elasticity is zero. Collections are booked where tax is paid, while arriving consignments are closer to where goods are sold. Four series from this source were tried, so read the consignment result as a lead to confirm. [Estimates](results/predictors/gst_revenue_tests.csv) · [Checks](results/predictors/gst_revenue_robustness.csv) · [Holdout](results/predictors/gst_revenue_holdout.csv)
  *Which goods, and when?* The link is with consignments arriving (0.35) and moving within the state (0.24, p 0.07), not with goods leaving (0.03), and with the number of consignments more than their rupee value (0.16, p 0.14). Goods lead payments: the previous quarter's growth in arrivals is as closely related (0.36, bootstrap p 0.04) and growth two quarters earlier still is (0.17), while later growth is not (−0.06 to 0.15). Used in a forecast as growth in arrivals in the same quarter, it lowers the error by 4.2% over 2023–2026 (27 of 36 states), but the gain is all in 2023 (+8.3%; 2024 −1.3%, 2025 +1.5%, 2026 −3.5%), and last quarter's growth gives none (−0.9%). On the 527 state-quarters shared with vehicle registrations, each keeps most of its estimate when both are in the model (value: arrivals 0.18, bootstrap p 0.09; vehicles 0.14, p < 0.001). [Kinds of movement](results/predictors/eway_bills_checks_flows.csv) · [Timing](results/predictors/eway_bills_checks_timing.csv) · [Forecast](results/predictors/eway_bills_checks_holdout.csv) · [With vehicles](results/predictors/eway_bills_checks_overlap.csv)
- **Tested with little or no result.** *Night lights:* across 608 district areas, a year's change in radiance moves with transactions (0.28, bootstrap p 0.04), but the estimate is −0.04 without 2020 and 2021 and growth over 2018–2024 is unrelated (0.09, p 0.70). Brightness in 2024 explains 38% of within-state differences in transactions per resident and lifts the held-out census fit from 38% to 40%. *Survey measures:* women's internet use, women's phones, poverty headcount and schooling from the 2019–21 survey explain 19% of within-state differences in transactions per resident (16% held out) against 43% for the 2011 census shares; changes between the 2015–16 and 2019–21 rounds do not predict payment growth once the earlier level and starting payments are held fixed (women's phones −0.00, poverty +0.01). *COVID-19 cases:* +0.8% the same quarter and −1.0% the next per log point of new cases, each explaining 1–2% of the variation; deaths show nothing for counts. *Bank deposits and credit:* no relation in district or state growth (deposits 0.01, credit −0.01; states −0.14 and −0.04), and forecasts worsen by 1–3%. *Cash transfers to women:* transaction counts grow 7% more slowly in the year a scheme starts (bootstrap p 0.005), but also 7% more slowly in the year before, so scheme states were already on a slower path; value shows nothing (−1.6%, p 0.31). *Assembly elections:* −1.1% in a polling quarter and +1.9% in the quarter before, neither distinguishable from zero. *Prices:* state inflation is unrelated to growth in transaction value, counts or value per transaction (+0.45, p 0.26), and household spending per person explains at most 13% of state differences in payments per resident. *Electricity:* growth in electricity supplied is unrelated to growth in transactions (0.15, p 0.25) or value (0.09). Peak demand, one of three series tried, relates to transaction value (0.24, bootstrap p 0.009), but next year's change in peak demand has an equally large negative coefficient and forecasts do not improve. *Telecom subscribers:* across 19 groups of service areas the elasticity of transactions to internet subscribers is 1.65, but it is −0.39 without Jammu and Kashmir, whose subscribers and payments both collapsed in the 2019 shutdown; the bootstrap p is 0.98. Registered users do not follow internet, wireless or broadband subscribers (−0.04 to 0.07). *Public works:* persondays of MGNREGA employment are unrelated to district payments (−0.04, bootstrap p 0.37). Households given work have a coefficient of −0.06 (bootstrap p 0.04), but next year's change gives −0.05 and the sign reverses among districts of the same state and year. *Rural wages:* a district's year-on-year growth in men's field-labour wage (ploughing, sowing, weeding, harvesting; averaged occupation by occupation) is unrelated to growth in transactions (0.01) or transaction value (0.04, interval −0.06 to 0.14) over 10,390 district-quarters. Women's field wages, other farm labour and rural trades give the same answer, as do wage growth one quarter or one year earlier and comparisons among districts of the same state and quarter (−0.01). *Fuel sales:* PPAC publishes state sales by year only, leaving seven annual changes. Growth in all-product sales is unrelated to growth in transactions (0.16, p 0.53) and positive but uncertain for transaction value (0.28, bootstrap p 0.17; LPG 0.30, p 0.06). With Jammu and Kashmir, Ladakh and Lakshadweep included, whose fuel series jump at the 2019 split, petrol turns negative. [All ideas in one table](results/predictors/summary.csv)

```sh
python3 analysis/prepare_google_mobility.py   # tidy tables from the raw snapshot
python3 analysis/test_google_mobility.py      # estimates, bootstrap and holdout (a few minutes)
python3 analysis/test_google_mobility_checks.py   # is it only lockdowns?
python3 analysis/test_internet_shutdowns_checks.py   # by stated reason; needs data/ookla_speedtest
python3 analysis/test_eway_bills_checks.py           # timing and kinds of movement
python3 analysis/prepare_gst_revenue.py && python3 analysis/test_gst_revenue.py
python3 analysis/prepare_internet_shutdowns.py && python3 analysis/test_internet_shutdowns.py   # about 15 minutes
python3 analysis/prepare_district_crosswalk.py   # Pulse districts to Census 2011 districts and clusters
python3 analysis/prepare_census2011_districts.py && python3 analysis/test_census2011_districts.py
python3 analysis/prepare_vahan_registrations.py && python3 analysis/test_vahan_registrations.py
python3 analysis/prepare_vahan_districts.py && python3 analysis/test_vahan_districts.py   # about 10 minutes
python3 analysis/test_nightlights_districts.py
python3 analysis/prepare_nfhs5_districts.py && python3 analysis/prepare_niti_mpi.py && python3 analysis/test_district_welfare.py
python3 analysis/prepare_covid19_cases.py && python3 analysis/test_covid19_cases.py
python3 analysis/test_rbi_banking.py && python3 analysis/test_state_cash_transfers.py && python3 analysis/test_elections.py
python3 analysis/prepare_mospi_cpi.py && python3 analysis/prepare_mospi_hces.py && python3 analysis/test_mospi.py
python3 analysis/prepare_electricity_demand.py && python3 analysis/test_electricity_demand.py
python3 analysis/test_trai_telecom.py && python3 analysis/test_public_works.py
python3 analysis/prepare_ppac_fuel.py && python3 analysis/test_ppac_fuel.py
python3 analysis/test_farm_wages.py   # about 20 minutes
```

## Reproduce

The CSVs in `results/` can be opened directly. From the repository root, use Python 3.11, the packages in `analysis/requirements.txt` and Poppler’s `pdftotext` for the PDF tables. Set `PDFTOTEXT` if the executable is outside your PATH.

```sh
python3 -m pip install -r analysis/requirements.txt
python3 analysis/prepare_pulse.py
python3 analysis/prepare_sources.py
python3 analysis/prepare_npci.py
python3 analysis/investigate.py
```

The scripts use the local source snapshots. The dated [data catalog](../data/README.md) records publishers, field definitions, source vintages and coverage limitations.
