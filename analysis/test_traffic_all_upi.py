"""A second source: does car traffic also predict UPI payments across all apps, month by month?

The toll result (`test_fastag_tolls.py`) uses PhonePe's own quarterly counts. NPCI, which runs
UPI, has published transactions by district and month across every app since March 2026
(`data/npci_upi/all_upi_district_month.csv`). If payments follow the people present, a district's
all-app count should also move with car traffic at its plazas, from one month to the next.

Growth is measured over one month, traffic on the plazas that reported in both months, and
districts are compared within a state and month. Eight months give seven changes.

Tables written:
  crosswalk   NPCI district names matched to Pulse labels and district polygons
  estimates   elasticity of all-app transactions to car and to goods traffic
  by_month    the same for each month taken alone
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, log_idea, match_districts, save_tests
from test_fastag_tolls import CLASSES

# NPCI spellings that name matching cannot settle by itself: (state, NPCI name) -> Pulse district
ALIASES = {
    ("andhra pradesh", "y s r"): "ysr kadapa", ("assam", "kamrup metro"): "kamrup metropolitan", ("assam", "kamrup rural"): "kamrup", ("assam", "sibsagar"): "sivasagar",
    ("assam", "south salmara"): "south salmara mankachar", ("bihar", "kaimur bhabua"): "kaimur", ("bihar", "purnia"): "purnea", ("chhattisgarh", "baloda bazar"): "balodabazar bhatapara",
    ("chhattisgarh", "balrampur"): "balrampur ramanujganj", ("chhattisgarh", "dakshin bastar dantewara"): "dantewada", ("chhattisgarh", "kawardha kabirdham"): "kabirdham",
    ("chhattisgarh", "uttar bastar kanker"): "north bastar kanker", ("jammu and kashmir", "badgam"): "budgam", ("jammu and kashmir", "bandipura"): "bandipore", ("jammu and kashmir", "punch"): "poonch",
    ("jammu and kashmir", "riasi"): "reasi", ("jammu and kashmir", "shupiyan"): "shopian", ("karnataka", "ramanagara"): "bengaluru south", ("ladakh", "leh"): "leh ladakh",
    ("madhya pradesh", "narsimhapur"): "narsinghpur", ("mizoram", "saiha"): "siaha", ("odisha", "keonjhar kendujhar"): "kendujhar", ("odisha", "nuaparha"): "nuapada", ("odisha", "rayagarha"): "rayagada",
    ("punjab", "firozpur"): "ferozepur", ("punjab", "sas nagar sahibzada ajit singh nagar"): "sas nagar", ("rajasthan", "dhaulpur"): "dholpur", ("telangana", "kumuram bheem"): "kumuram bheem asifabad",
    ("uttar pradesh", "kheri"): "lakhimpur kheri", ("west bengal", "haora"): "howrah", ("west bengal", "hugli"): "hooghly", ("west bengal", "koch bihar"): "cooch behar",
    ("west bengal", "south 24parganas"): "south twenty four parganas",
}
MIN_COUNT = 1e6  # early months are rounded to the nearest 10,000, so smaller districts would carry rounding noise


def districts():
    """NPCI district-months with the Pulse label and district polygon of each district."""
    u = pd.read_csv(DATA / "npci_upi" / "all_upi_district_month.csv")
    u["district"] = u.district_source_slug.str.replace("-", " ")
    x = match_districts(u[["state", "district"]], aliases=ALIASES).rename(columns={"source_district": "district"})
    polygons = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name"]].rename(columns={"district": "pulse_district"})
    x = x.merge(polygons, on=["state", "pulse_district"], how="left")
    u = u.merge(x, on=["state", "district"])
    u["m"] = u.year * 12 + u.month - 1
    return u, x


def monthly(u, key):
    """All-app transactions summed to `key` by month, with growth on the month before, for places whose districts all report every month."""
    a = u.dropna(subset=[key]).groupby(["state", key, "m"], as_index=False).agg(upi=("transaction_count", lambda s: s.sum(min_count=1)), parts=("pulse_district", "nunique"))
    a = a.rename(columns={key: "unit"})
    a = a[a.upi.gt(0) & a.groupby("unit").parts.transform("nunique").eq(1)]
    a = a[a.groupby("unit").upi.transform("min") >= MIN_COUNT].sort_values(["unit", "m"], ignore_index=True)
    a["log_upi"] = np.log(a.upi)
    before = a[["unit", "m", "log_upi"]].assign(m=a.m + 1).rename(columns={"log_upi": "before"})
    a = a.merge(before, on=["unit", "m"], how="left")
    a["dy"], a["month"], a["st"] = a.log_upi - a.before, a.m % 12 + 1, a.state + "|" + a.m.astype(str)
    return a


def monthly_traffic():
    """Growth of car and goods traffic over one month in each district polygon, on plazas that reported both months."""
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"])
    where = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])[["plaza_id", "state", "polygon_name"]]
    m = m.merge(where, on="plaza_id")
    m["unit"], m["m"] = m.state + "|" + m.polygon_name, m.year * 12 + m.month - 1
    for name, columns in CLASSES.items():
        m[name] = m[columns].sum(axis=1, min_count=1)
    m = m[m.cars.gt(0) & m.goods.gt(0)][["plaza_id", "unit", "m", "cars", "goods"]]
    before = m.assign(m=m.m + 1).rename(columns={"cars": "cars_before", "goods": "goods_before"})[["plaza_id", "m", "cars_before", "goods_before"]]
    s = m.merge(before, on=["plaza_id", "m"]).groupby(["unit", "m"]).agg(cars=("cars", "sum"), cars_before=("cars_before", "sum"), goods=("goods", "sum"), goods_before=("goods_before", "sum"), plazas=("plaza_id", "nunique"))
    return pd.DataFrame({"d_cars": np.log(s.cars / s.cars_before), "d_goods": np.log(s.goods / s.goods_before), "plazas": s.plazas}).reset_index()


def panel():
    u, x = districts()
    u["polygon"] = u.state + "|" + u.polygon_name
    a = monthly(u, "polygon").merge(monthly_traffic(), on=["unit", "m"], how="left").dropna(subset=["dy", "d_cars", "d_goods"])
    return a[a.groupby("st").unit.transform("size") > 1], x


def estimates(a):
    rows = []
    for absorb, how in ((("st",), "month on month, within state"), (("st", "unit"), "month on month, within state, own average growth removed")):
        rows.append(Within(a, "dy", "d_cars", absorb=absorb).row(wild=True, change=how, vehicles="cars", model="alone", areas=a.unit.nunique()))
        rows.append(Within(a, "dy", ["d_cars", "d_goods"], absorb=absorb).row(wild=True, change=how, vehicles="cars", model="beside goods", areas=a.unit.nunique()))
        rows.append(Within(a, "dy", "d_goods", absorb=absorb).row(wild=True, change=how, vehicles="goods", model="alone", areas=a.unit.nunique()))
        rows.append(Within(a, "dy", ["d_goods", "d_cars"], absorb=absorb).row(wild=True, change=how, vehicles="goods", model="beside cars", areas=a.unit.nunique()))
    low, high = a.groupby("m").dy.transform(lambda v: v.quantile(0.01)), a.groupby("m").dy.transform(lambda v: v.quantile(0.99))
    trimmed = a.assign(dy=a.dy.clip(low, high))
    rows.append(Within(trimmed, "dy", ["d_cars", "d_goods"], absorb=("st",)).row(wild=True, change="month on month, within state, payment growth capped at each month's 1st and 99th percentile", vehicles="cars", model="beside goods", areas=a.unit.nunique()))
    return pd.DataFrame(rows)


def by_month(a):
    rows = [Within(a[a.month.eq(k)], "dy", ["d_cars", "d_goods"], absorb=("st",)).row(month=f"2026-{k:02d}", vehicles="cars", model="beside goods") for k in sorted(a.month.unique())]
    return pd.DataFrame(rows)


def main():
    a, x = panel()
    tables = {"crosswalk": x, "estimates": estimates(a), "by_month": by_month(a)}
    save_tests("traffic_all_upi", **tables)
    e = tables["estimates"]
    print(x.method.value_counts().to_dict(), "| polygons", a.unit.nunique(), "| rows", len(a), "| months of change", sorted(a.month.unique()))
    print(e[["change", "vehicles", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters"]].round(4).to_string(index=False))
    print(tables["by_month"][["month", "estimate", "ci_low", "ci_high", "p", "n"]].round(4).to_string(index=False))
    main_row, beside = (e[(e.vehicles == "cars") & (e.model == model)].iloc[0].to_dict() for model in ("alone", "beside goods"))
    positive = int((tables["by_month"].estimate > 0).sum())
    log_idea("traffic_all_upi", "Car traffic at a district's toll plazas predicts its UPI payments across all apps, month by month", f"{a.unit.nunique()} district polygons with a located toll plaza x month",
             "April to October 2026", "elasticity of all-app UPI transactions (NPCI) to car traffic, one month on the last, within state and month", main_row, "promising",
             f"an independent source and every app; with goods traffic held fixed the car estimate is {beside['estimate']:.3f} ({beside['ci_low']:.3f} to {beside['ci_high']:.3f}), positive in {positive} of {len(tables['by_month'])} months, "
             "and goods traffic beside cars is negative; only eight months of data exist")


if __name__ == "__main__":
    main()
