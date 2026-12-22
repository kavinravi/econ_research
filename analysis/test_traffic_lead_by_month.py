"""Does a month's car traffic say anything about the next month's payments?

Car traffic at a district's toll plazas moves with its UPI transactions in the same month
(`test_traffic_all_upi.py`) and the same quarter (`test_traffic_timing.py`). In quarterly data the
quarter before added nothing. Months are a finer test of the same question: if last month's
traffic still says something about this month's payments, the toll reports give a month's notice;
if next month's traffic "predicts" this month as well, the two only drift together.

Fixed before the first run:
  outcome     growth over one month in a district polygon's all-app UPI transactions (NPCI),
              April to October 2026, polygons with a located toll plaza
  terms       growth in car traffic this month, the month before and the month after, each on the
              plazas that reported in both of its months, all three together, with goods traffic
              of the same three months held fixed
  estimate    within state and month, standard errors clustered by state, wild bootstrap; again
              with each district's own average growth removed
  verdict     from the month before
Transaction counts only.

Tables written:
  estimates   the three car-traffic terms, with and without each district's own average growth

Run from the analysis directory:
    ../.venv/bin/python test_traffic_lead_by_month.py
"""
import pandas as pd

from predictors import Within, log_idea, save_tests
from test_traffic_all_upi import districts, monthly, monthly_traffic

TERMS = {"this month": 0, "the month before": 1, "the month after": -1}


def panel():
    u, _ = districts()
    u["polygon"] = u.state + "|" + u.polygon_name
    a = monthly(u, "polygon")
    road = monthly_traffic()
    for name, shift in TERMS.items():
        tag = name.replace(" ", "_")
        part = road.assign(m=road.m + shift).rename(columns={"d_cars": f"cars_{tag}", "d_goods": f"goods_{tag}"})[["unit", "m", f"cars_{tag}", f"goods_{tag}"]]
        a = a.merge(part, on=["unit", "m"], how="left")
    columns = [f"{kind}_{name.replace(' ', '_')}" for name in TERMS for kind in ("cars", "goods")]
    a = a.dropna(subset=["dy"] + columns)
    return a[a.groupby("st").unit.transform("size") > 1], columns


def main():
    a, columns = panel()
    rows = []
    for absorb, how in ((("st",), "within state and month"), (("st", "unit"), "within state and month, own average growth removed")):
        for name in TERMS:
            first = f"cars_{name.replace(' ', '_')}"
            rows.append(Within(a, "dy", [first] + [c for c in columns if c != first], absorb=absorb, cluster="state").row(wild=True, car_traffic_of=name, change=how, areas=a.unit.nunique(), months=a.m.nunique()))
    e = pd.DataFrame(rows)
    save_tests("traffic_lead_by_month", estimates=e)
    pd.set_option("display.width", 250)
    print(e[["change", "car_traffic_of", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "months", "clusters"]].round(4).to_string(index=False))
    plain = e[e.change.eq("within state and month")].set_index("car_traffic_of")
    own = e[e.change.ne("within state and month")].set_index("car_traffic_of")
    before, now, after = plain.loc["the month before"], plain.loc["this month"], plain.loc["the month after"]
    log_idea("traffic_lead_by_month", "Last month's car traffic at a district's toll plazas says something about this month's UPI payments",
             f"{int(before.areas)} district polygons with a located toll plaza x month", f"{int(before.months)} months of change in 2026",
             "elasticity of all-app UPI transactions to car traffic a month earlier, beside this month's and next month's and goods traffic of all three, within state and month", before,
             "promising" if before.p_wild < 0.05 and before.estimate > 0 else "weak" if before.p_wild < 0.10 and before.estimate > 0 else "no signal",
             f"this month {now.estimate:.3f} ({now.ci_low:.3f} to {now.ci_high:.3f}); the month after {after.estimate:.3f} ({after.ci_low:.3f} to {after.ci_high:.3f}); with each district's own average growth removed: "
             f"before {own.loc['the month before'].estimate:.3f}, this month {own.loc['this month'].estimate:.3f}, after {own.loc['the month after'].estimate:.3f}")


if __name__ == "__main__":
    main()
