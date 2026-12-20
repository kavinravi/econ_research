# Run with Rscript reproduce.R from this folder.
suppressPackageStartupMessages(library(data.table))
source("fixed_effects.R")
out <- "."
monthly <- fread(cmd = "gzip -dc data/district_monthly_rainfall_1991_2024.csv.gz")
p <- fread(cmd = "gzip -dc data/district_quarter_payments_2018_2024.csv.gz")
stopifnot(uniqueN(p$id) == 242L, nrow(p) == 242L * 28L)
sum_window <- function(months, label) {
  monthly[month %in% months, .(mm = sum(mm), coverage = min(coverage)),
          by = .(census_code, year, source)][, period := label]
}
periods <- rbindlist(list(sum_window(7:9, "q3"), sum_window(6:9, "sw"), sum_window(10:12, "q4")))

periods[coverage < .9, mm := NA_real_]
baseline <- periods[year <= 2020, .(mean_mm = mean(mm), sd_mm = sd(mm), years = .N),
                    by = .(census_code, source, period)]
stopifnot(all(baseline$years == 30L))
anomalies <- merge(periods[year >= 2018], baseline, by = c("census_code", "source", "period"))
anomalies[, z := (mm - mean_mm) / sd_mm]
wide <- dcast(anomalies, census_code + year ~ source + period, value.var = "z")
matched <- merge(p, wide, by = c("census_code", "year"))
weather <- setdiff(names(wide), c("census_code", "year"))
matched <- matched[matched[, .(keep = all(is.finite(as.matrix(.SD)))), by = id, .SDcols = weather][keep == TRUE, id],
                   on = "id", nomatch = 0]
eligible <- matched[, .(districts = uniqueN(id)), by = state][districts >= 2, state]
matched <- matched[state %chin% eligible]
stopifnot(all(matched[, .N, by = id]$N == 28L))

run <- function(source) {
  d <- copy(matched)
  d[, `:=`(q3 = get(paste0(source, "_q3")), sw = get(paste0(source, "_sw")), q4 = get(paste0(source, "_q4")))]
  d[, `:=`(q3_dry = as.integer(q3 < -1), q3_wet = as.integer(q3 > 1),
           sw_dry = as.integer(sw < -1), sw_wet = as.integer(sw > 1))]
  rbindlist(list(
    estimate(d[quarter == 3], "Dry July–September and Q3 payments", c("q3_dry", "q3_wet")),
    estimate(d[quarter == 3], "Dry June–September monsoon and Q3 payments", c("sw_dry", "sw_wet")),
    estimate(d[quarter == 4], "Dry June–September monsoon and Q4 payments", c("sw_dry", "sw_wet", "q4")),
    estimate(d[quarter == 3], "July–September rainfall and Q3 payments", "q3"),
    estimate(d[quarter == 3 & year >= 2021], "Dry July–September and Q3 payments, 2021 onward", c("q3_dry", "q3_wet"))
  ))[, dataset := source]
}
results <- rbindlist(lapply(c("IMD", "CHIRPS v3"), run))
stopifnot(all(results[, uniqueN(n), by = .(model, outcome)]$V1 == 1))
fwrite(results, file.path(out, "matched_estimates.csv"))
print(results[term %chin% c("q3_dry", "sw_dry", "q3"),
              .(dataset, model, outcome, n, geographies, states, pct, low, high, p)], nrows = 30)
print(matched[quarter == 3, .(q3_observations = .N, imd_dry = sum(IMD_q3 < -1),
                              chirps_dry = sum(`CHIRPS v3_q3` < -1),
                              both_dry = sum(IMD_q3 < -1 & `CHIRPS v3_q3` < -1),
                              anomaly_correlation = cor(IMD_q3, `CHIRPS v3_q3`))])
