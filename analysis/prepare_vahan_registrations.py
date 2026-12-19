"""Build state-month new vehicle registrations from the pinned VAHAN dashboard extract.

Reads `data/vahan_registrations/raw/vehicle-statistics.parquet` (needs pyarrow): one row per
state code, transport office, month, metric and name. Two of its metrics partition the same
registrations, by vehicle category and by vehicle class. Totals and the wheel-count groups use
the category partition; cars and tractors exist only in the class partition.
"""

import pandas as pd

from predictors import state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = DATA / "vahan_registrations"
SNAPSHOT = "2026-09-08"  # mirror commit date; VAHAN back-fills, so later extracts will differ
LAST = 2026 * 12 + 8  # September 2026 holds only its first days and is dropped
CATEGORY, CLASS = "Registration Category", "Registration Class"
STATES = {  # vehicle registration prefixes used by the source
    "AN": "Andaman and Nicobar Islands", "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam",
    "BR": "Bihar", "CG": "Chhattisgarh", "CH": "Chandigarh", "DD": "Dadra and Nagar Haveli and Daman and Diu",
    "DL": "Delhi", "GA": "Goa", "GJ": "Gujarat", "HP": "Himachal Pradesh", "HR": "Haryana", "JH": "Jharkhand",
    "JK": "Jammu and Kashmir", "KA": "Karnataka", "KL": "Kerala", "LD": "Lakshadweep", "MH": "Maharashtra",
    "ML": "Meghalaya", "MN": "Manipur", "MP": "Madhya Pradesh", "MZ": "Mizoram", "NL": "Nagaland", "PB": "Punjab",
    "PY": "Puducherry", "RJ": "Rajasthan", "SK": "Sikkim", "TN": "Tamil Nadu", "TR": "Tripura", "UK": "Uttarakhand",
    "UP": "Uttar Pradesh", "WB": "West Bengal",
}
GROUPS = {  # tidy column: (metric, names summed; None means every name)
    "registrations_total": (CATEGORY, None),
    "registrations_two_wheeler": (CATEGORY, ["TWO WHEELER(NT)", "TWO WHEELER(T)", "TWO WHEELER (Invalid Carriage)"]),
    "registrations_three_wheeler": (CATEGORY, ["THREE WHEELER(NT)", "THREE WHEELER(T)", "THREE WHEELER (Invalid Carriage)"]),
    "registrations_light_motor_vehicle": (CATEGORY, ["LIGHT MOTOR VEHICLE"]),
    "registrations_goods_vehicle": (CATEGORY, ["LIGHT GOODS VEHICLE", "MEDIUM GOODS VEHICLE", "HEAVY GOODS VEHICLE"]),
    "registrations_car": (CLASS, ["Motor Car"]),
    "registrations_tractor": (CLASS, ["Agricultural Tractor"]),
    "registrations_total_by_class": (CLASS, None),
}
KEYS = ["state", "year", "month"]


def main():
    d = pd.read_parquet(FOLDER / "raw" / "vehicle-statistics.parquet")
    d = d[d.Metric.isin([CATEGORY, CLASS]) & (d.Year * 12 + d.Month <= LAST)]
    assert d.Count.ge(0).all() and set(d.State) == set(STATES)
    cell = ["State", "RTO", "Year", "Month", "Metric", "Name"]
    twice = d[d.duplicated(cell, keep=False)]
    assert set(zip(twice.State, twice.RTO)) == {("MH", 58)}  # one office listed under two names in 2026
    d = d.groupby(cell, as_index=False).Count.max()
    d["Name"] = d.Name.str.lstrip("-").str.strip()
    d = d.assign(state=d.State.map(STATES).map(state_key)).rename(columns={"Year": "year", "Month": "month"})

    columns = {}
    for column, (metric, names) in GROUPS.items():
        part = d[d.Metric.eq(metric)]
        if names is not None:
            assert set(names) <= set(part.Name), column
            part = part[part.Name.isin(names)]
        columns[column] = part.groupby(KEYS).Count.sum()
    out = pd.DataFrame(columns).reset_index()
    counts = list(GROUPS)
    assert out[["registrations_total", "registrations_total_by_class"]].notna().all().all()
    print("state-months with no row for a group, set to zero:", out[counts].isna().sum()[lambda s: s > 0].to_dict(),
          sorted(out[out[counts].isna().any(axis=1)].state.unique()))
    out[counts] = out[counts].fillna(0).astype("int64")  # a state reporting the partition without the group had none

    pulse = set(pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state)
    months = out[["year", "month"]].drop_duplicates()
    assert set(out.state) <= pulse and len(out) == len(STATES) * len(months) == 33 * 68
    inside = ["registrations_two_wheeler", "registrations_three_wheeler", "registrations_light_motor_vehicle",
              "registrations_goods_vehicle"]
    assert (out[inside].sum(axis=1) <= out.registrations_total).all()
    yearly = out.groupby("year")[["registrations_total", "registrations_total_by_class"]].sum()
    gap = yearly.registrations_total_by_class / yearly.registrations_total - 1
    assert gap.abs().max() < 0.01, gap  # the two partitions agree nationally within 1% each year
    save("vahan_registrations", "state_month.csv", out.assign(snapshot_date=SNAPSHOT), KEYS)

    differ = (out.registrations_total_by_class / out.registrations_total - 1).abs() > 0.05
    span = out.assign(ym=out.year * 100 + out.month, differ=differ).groupby("state").agg(
        first_month=("ym", "min"), last_month=("ym", "max"), months=("ym", "size"),
        months_class_total_differs_over_5pct=("differ", "sum"),
        registrations_total_2025=("registrations_total", lambda s: s[out.loc[s.index, "year"].eq(2025)].sum()))
    cover = span.reindex(sorted(pulse)).rename_axis("state").reset_index()
    cover.insert(1, "in_source", cover.months.notna())
    for column in cover.columns[2:]:
        cover[column] = cover[column].astype("Int64")
    save("vahan_registrations", "coverage.csv", cover, ["state"])
    print(yearly.assign(gap_pct=(100 * gap).round(2)).to_string())
    print(cover[~cover.in_source | cover.months_class_total_differs_over_5pct.gt(0)].to_string(index=False))


if __name__ == "__main__":
    main()
