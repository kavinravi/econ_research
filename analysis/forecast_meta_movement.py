"""A prediction on record from Meta's movement shares, for PhonePe's October-December 2026 quarter.

`test_meta_movement.py` found, in the one month that could be tested (October over September
2026, UPI transactions across all apps), that a district had more transactions when more of its
residents were 100 km or more from home, and `test_meta_movement_gatherings.py` that this share
rises in a district on the days it hosts a gathering. One month is thin. PhonePe has not yet
published October-December 2026 (July-September appeared on 30 November), so this script writes
down, dated by its commit, what the share says about that quarter.

For every Meta district (GADM 3.6) with complete months of September, October and November:
the mean share of residents 100 km or more from home over October and November, less the share
in September, in percentage points, and the same for the two nearer distances. September is the
only month of July-September the source still held when it was fetched; December was not yet
complete. Each district also gets its change less the average of its state's districts and the
fifth of that gap it falls in.

The test this fixes, to be run when PhonePe posts the quarter:
  outcome    log transactions in 2026 Q4 less log transactions in 2026 Q3, summed over the Pulse
             districts of each Meta district
  estimate   the coefficient on the change in the share 100 km or more from home, beside the
             changes in the two nearer distances, with state effects, clustered by state
  expected   positive. The one month gave 0.129 log points per percentage point (0.064 to
             0.194), and 0.102 beside the district's usual October-December lift
  also       beside the district's usual lift of October-December over July-September in
             PhonePe counts of 2023 to 2025; and the share of each fifth that beats its state
  dropped    if the coefficient's 95% interval includes zero

Table written: `results/predictors/meta_movement_on_record_2026q4.csv`.

Run from the analysis directory:
    ../.venv/bin/python forecast_meta_movement.py
"""
import pandas as pd

from predictors import DATA, save_tests

SHARES = {"share_100km_plus": "far", "share_10_100km": "mid", "share_0_10km": "near"}
BEFORE, AFTER = [9], [10, 11]


def main():
    d = pd.read_csv(DATA / "meta_movement" / "district_month.csv")
    d = d[d.year.eq(2026) & d.days.eq(d.days_in_month)]
    whole = d.groupby("gadm_id").month.agg(set)
    d = d[d.gadm_id.isin(whole[whole.apply(lambda m: set(BEFORE + AFTER) <= m)].index)]

    def mean(months):
        part = d[d.month.isin(months)]
        days = part.groupby("gadm_id").days.sum()
        return pd.DataFrame({name: 100 * (part[k] * part.days).groupby(part.gadm_id).sum() / days for k, name in SHARES.items()})

    before, after = mean(BEFORE), mean(AFTER)
    out = d.drop_duplicates("gadm_id").set_index("gadm_id")[["state", "gadm_state", "gadm_name", "pulse_districts"]]
    out["share_far_september"], out["share_far_october_november"] = before.far, after.far
    for name in SHARES.values():
        out[f"change_{name}"] = after[name] - before[name]
    out = out[out.pulse_districts.notna()].reset_index()
    out = out[out.groupby("state").gadm_id.transform("size") > 1]
    out["change_far_against_state"] = out.change_far - out.groupby("state").change_far.transform("mean")
    out["fifth"] = pd.qcut(out.change_far_against_state.rank(method="first"), 5, labels=False) + 1
    out["rank_in_state"] = out.groupby("state").change_far.rank(ascending=False, method="first").astype(int)
    out["districts_in_state"] = out.groupby("state").gadm_id.transform("size")
    out["expected"] = out.fifth.map({1: "below its state", 2: "below its state", 3: "near its state", 4: "above its state", 5: "above its state"})
    out = out.sort_values(["state", "rank_in_state"]).round(4)
    save_tests("meta_movement", on_record_2026q4=out)
    pd.set_option("display.width", 220)
    print(len(out), "districts in", out.state.nunique(), "states")
    print(out.change_far_against_state.describe().round(3).to_string())
    show = ["state", "gadm_name", "share_far_september", "share_far_october_november", "change_far", "change_far_against_state", "rank_in_state", "districts_in_state"]
    print(out.sort_values("change_far_against_state")[show].head(8).to_string(index=False))
    print(out.sort_values("change_far_against_state")[show].tail(8).to_string(index=False))


if __name__ == "__main__":
    main()
