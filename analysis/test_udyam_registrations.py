"""Small-business registrations and payments: do transactions grow faster in a district where more businesses register?

A shop or workshop that registers on the Udyam portal is a business that takes payments, so a
district where registrations pick up should add PhonePe transactions. The Ministry of MSME gave
Parliament registrations by district for the financial years 2021-22 to 2025-26. The change in
log transactions over a financial year (April to March) is related to the change in log
registrations, comparing districts within a state and year. "A year later" relates this year's
payments to next year's registrations: an estimate as large as the main one means a shared trend.
Trading firms were let onto the portal in 2021 and jump in 2022-23, so manufacturing and
services are also tested on their own.
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, log_idea, pulse_panel, save_tests


def panel():
    p = pulse_panel("district")
    p["year_start"] = p.year - (p.quarter == 1)  # January-March belongs to the financial year that began the April before
    full = p.groupby(["state", "district", "year_start"]).quarter.transform("nunique").eq(4)
    y = p[full].groupby(["state", "district", "year_start"], as_index=False).transaction_count.sum()
    u = pd.read_csv(DATA / "udyam_registrations" / "district_year.csv").rename(columns={"pulse_district": "district"})
    u = u.groupby(["state", "district", "year_start"], as_index=False)[["registrations", "manufacturing", "services", "trading", "micro"]].sum()
    d = u.merge(y, on=["state", "district", "year_start"]).sort_values(["state", "district", "year_start"], ignore_index=True)
    d["unit"], d["makers_and_services"] = d.state + "|" + d.district, d.manufacturing + d.services
    by = d.groupby("unit")
    d["dy"] = np.log(d.transaction_count) - np.log(by.transaction_count.shift(1))
    for column in ("registrations", "makers_and_services", "trading"):
        logs = np.log(d[column].where(d[column] >= 50))  # a district that registered under 50 firms in a year is new or too thin for a growth rate
        d[f"dx_{column}"] = logs - logs.groupby(d.unit).shift(1)
        d[f"next_{column}"] = d.groupby("unit")[f"dx_{column}"].shift(-1)
    d["st"] = d.state + "|" + d.year_start.astype(str)
    return d


def main():
    d = panel()
    rows = []
    for column, name in (("registrations", "all registrations"), ("makers_and_services", "manufacturing and services"), ("trading", "trading")):
        for test, x, frame in (("same year", f"dx_{column}", d), ("a year later", f"next_{column}", d), ("2024-25 and 2025-26", f"dx_{column}", d[d.year_start >= 2024])):
            rows.append(Within(frame, "dy", x, absorb=("st",), cluster="state").row(wild=test == "same year", series=name, test=test))
        rows.append(Within(d, "dy", f"dx_{column}", absorb=("st", "unit"), cluster="state").row(wild=False, series=name, test="same year, each district against its own average growth"))
    t = pd.DataFrame(rows)
    save_tests("udyam_registrations", tests=t)
    later = t[(t.series == "all registrations") & (t.test == "a year later")].iloc[0]
    log_idea("udyam_registrations", "Small-business registrations predict payments", "781 districts x financial year", "2021-22 to 2025-26",
             "change in log count over a financial year on the change in log Udyam registrations, state-by-year effects", rows[0], "no signal",
             note=f"next year's registrations relate to this year's payments as strongly ({later.estimate:.3f}), so the link is a shared trend; annual data only")
    pd.set_option("display.width", 220)
    print(t[["series", "test", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "clusters"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
