"""Retail investing and payments: do transactions grow faster in a state where mutual-fund assets grow faster?

Mutual-fund instalments and share purchases are paid over UPI, so a state where households take up
investing should add payments. The series is the Association of Mutual Funds in India's monthly
average assets under management by state (all investors, companies included), averaged over the
quarter. The four-quarter change in log transactions is related to the four-quarter change in log
assets, with state and quarter fixed effects. Equity assets, which households hold most of, are
tested alongside the total; equity stops in 2026 Q2 because AMFI changed its categories that August.
"""
import numpy as np
import pandas as pd

from predictors import DATA, log_idea, pulse_panel, save_tests, screen


def panel():
    d = pulse_panel("state")
    a = pd.read_csv(DATA / "retail_investing" / "state_quarter.csv")
    full = a[a.months.eq(3)]
    d = d.merge(full[["state", "year", "quarter", "aaum_total_avg", "aaum_equity_avg"]], on=["state", "year", "quarter"], how="left")
    d["log_assets"], d["log_equity"] = np.log(d.aaum_total_avg.where(d.aaum_total_avg > 0)), np.log(d.aaum_equity_avg.where(d.aaum_equity_avg > 0))
    return d.sort_values(["unit", "t"], ignore_index=True)


def main():
    d = panel()
    total, verdict = screen(d, "log_assets", series="all mutual-fund assets")
    equity, _ = screen(d, "log_equity", series="equity funds")
    tests = pd.concat([total, equity], ignore_index=True)
    save_tests("retail_investing", tests=tests)
    log_idea("retail_investing", "Mutual-fund assets predict payments", "36 states x quarter", "2018 Q1 to 2026 Q3", "four-quarter change in log count on four-quarter change in log mutual-fund assets, state and quarter effects",
             total.iloc[0], "no signal", note=str(verdict.verdict), holdout_r2=verdict.later_r2_oos)
    pd.set_option("display.width", 250)
    print(tests.iloc[:, :14].round(4).to_string(index=False))
    print(verdict)


if __name__ == "__main__":
    main()
