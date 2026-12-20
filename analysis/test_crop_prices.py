"""Crop prices and payments: do districts transact more when the crops they grow get dearer?

Each district gets a price index: the log world price of each crop, weighted by that crop's
share of the district's cropped area in 2013 to 2017, before the payments data begin. The
shares are taken among the crops that have a world price (about two thirds of India's cropped
area), and districts where those crops cover under a quarter of the land are left out. The
mechanism would be farm income. World prices are set outside the district, and the World Bank
publishes them every month, so the index can be computed for any future quarter.

Checks beyond `screen`: the same test with the index measured one to four quarters earlier;
farming districts against the rest, since a farm-income effect should be larger where more
people farm; and a placebo that hands every crop the price history of a random unrelated
commodity, to see how often made-up indexes do as well.
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, change, earlier, log_idea, pulse_panel, save_tests, screen

WORLD = {"rice": "Rice, Thai 5%", "wheat": "Wheat, US HRW", "cotton lint": "Cotton, A Index", "soyabean": "Soybeans", "maize": "Maize",
         "rapeseed and mustard": "Rapeseed oil", "groundnut": "Groundnuts", "sugarcane": "Sugar, world", "coconut": "Coconut oil", "sunflower": "Sunflower oil"}
AGGREGATES = ["total foodgrain", "oilseeds total", "pulses total"]
BASE_YEARS = (2013, 2017)
MIN_COVERED = 0.25


def crop_shares():
    """District by crop: share of 2013-17 cropped area, among crops with a world price, and the share of all land they cover."""
    a = pd.read_csv(DATA / "des_crops_apy" / "district_crop_season_year.csv")
    a = a[a.agri_year_start.between(*BASE_YEARS) & ~a.crop.isin(AGGREGATES)]
    a = a.merge(pd.read_csv(DATA / "des_crops_apy" / "pulse_district_match.csv"), on=["state", "district"])
    area = a.assign(unit=a.pulse_state + "|" + a.pulse_district).groupby(["unit", "crop"]).area_ha.sum().unstack(fill_value=0.0)
    priced = area[list(WORLD)]
    covered = priced.sum(axis=1) / area.sum(axis=1)
    return priced.div(priced.sum(axis=1), axis=0)[covered >= MIN_COVERED], covered


def log_prices():
    """Quarter by commodity: log of the quarter's average world price, complete quarters only."""
    p = pd.read_csv(DATA / "commodity_prices" / "world_month.csv")
    p["t"] = p.year * 4 + (p.month - 1) // 3
    q = p.groupby(["commodity", "t"]).price_usd.agg(["mean", "size"])
    return np.log(q["mean"].where(q["size"] == 3)).unstack("commodity")


def farm_share():
    """Pulse district -> share of 2011 workers who were cultivators or farm labourers, for its census area."""
    codes, pulse = census_clusters()
    c = pd.read_csv(DATA / "census2011_districts" / "district.csv")
    c["cluster"] = c.census2011_code.map(codes)
    g = c.dropna(subset=["cluster"]).groupby("cluster")[["cultivators", "agricultural_labourers", "workers_total"]].sum()
    return pulse.map((g.cultivators + g.agricultural_labourers) / g.workers_total)


def panel(shares=None, prices=None, assignment=WORLD):
    shares = crop_shares()[0] if shares is None else shares
    prices = log_prices() if prices is None else prices
    by_crop = prices[[assignment[c] for c in shares.columns]].dropna()
    index = pd.DataFrame(by_crop.to_numpy() @ shares.to_numpy().T, index=by_crop.index, columns=shares.index)
    index = index.rename_axis(columns="unit").stack().rename("crop_price_index").reset_index()
    return pulse_panel("district").merge(index, on=["unit", "t"], how="inner", validate="one_to_one")


def lag_profile(d, absorb):
    rows = []
    f = d[["unit", "state", "t"]].assign(dy=change(d, "log_count"), dx=change(d, "crop_price_index"), st=d.state + "|" + d.t.astype(str))
    for lag in range(-4, 5):
        f["x"] = earlier(f, "dx", lag)["dx"] if lag else f.dx
        rows.append(Within(f.dropna(subset=["dy", "x"]), "dy", "x", absorb=absorb).row(quarters_earlier=lag))
    return pd.DataFrame(rows)


def placebo(d, shares, prices, absorb, draws=499, seed=11):
    """Estimates when each crop is given the price history of a random commodity that is not a crop it could stand for."""
    pool = [c for c in prices.columns if c not in WORLD.values() and prices.loc[d.t.min() - 4:d.t.max(), c].notna().all()]
    rng, y = np.random.default_rng(seed), d[["unit", "state", "t"]].assign(dy=change(d, "log_count"), st=d.state + "|" + d.t.astype(str))
    out = []
    for _ in range(draws):
        fake = dict(zip(shares.columns, rng.choice(pool, len(shares.columns), replace=False)))
        f = panel(shares, prices, fake)
        f = y.merge(f[["unit", "t"]].assign(dx=change(f, "crop_price_index")), on=["unit", "t"]).dropna(subset=["dy", "dx"])
        fit = Within(f, "dy", "dx", absorb=absorb)
        out.append({"estimate": fit.beta, "t": fit.beta / fit.se})
    return pd.DataFrame(out)


def main():
    shares, covered = crop_shares()
    prices = log_prices()
    d = panel(shares, prices)
    d["farm_share"] = d.unit.map(farm_share())
    tables, summaries, lags, fakes = [], [], [], []
    for group, absorb in (("t", ("unit", "t")), ("state_t", ("unit", "st"))):
        compared = "all districts" if group == "t" else "districts of the same state"
        table, summary = screen(d, "crop_price_index", group=group, compared=compared, sample="all")
        tables.append(table), summaries.append(summary)
        for name, rows in (("more farming", d.farm_share >= d.farm_share.median()), ("less farming", d.farm_share < d.farm_share.median())):
            table, summary = screen(d[rows], "crop_price_index", group=group, wild=False, compared=compared, sample=name)
            tables.append(table), summaries.append(summary)
        lags.append(lag_profile(d, absorb).assign(compared=compared))
        fake = placebo(d, shares, prices, absorb)
        real = tables[-3].set_index("test").loc["all years"]
        fakes.append({"compared": compared, "estimate": real.estimate, "t": real.estimate / real.se, "draws": len(fake),
                      "share_of_made_up_indexes_as_strong": (fake.t.abs() >= abs(real.estimate / real.se)).mean(),
                      "made_up_t_p05": fake.t.quantile(0.05), "made_up_t_p95": fake.t.quantile(0.95)})
    tables, summaries, lags, fakes = pd.concat(tables), pd.DataFrame(summaries), pd.concat(lags), pd.DataFrame(fakes)
    save_tests("crop_prices", tests=tables, screen=summaries, lags=lags, placebo=fakes)
    row = summaries.iloc[0]
    log_idea("crop_prices", "Districts transact more when the world prices of the crops they grow rise", f"{d.unit.nunique()} districts x quarter", "2019 Q1 to 2026 Q3",
             "four-quarter change in log count on four-quarter change in the district's crop price index (log points)", row,
             verdict="promising" if row.verdict == "passes" else "weak" if row.passed >= 3 else "no signal",
             note=f"{row.verdict}; later years: correlation {row.later_corr_oos:.2f} ({row.later_corr_low:.2f} to {row.later_corr_high:.2f})", holdout_r2=row.later_r2_oos)
    show = ["compared", "sample", "estimate", "ci_low", "ci_high", "p", "p_wild", "a_year_later", "a_year_later_p", "latest_estimate", "latest_p", "later_r2_oos", "later_corr_oos", "later_corr_low", "later_corr_high", "passed"]
    print(f"{d.unit.nunique()} districts, {shares.shape[1]} crops; land covered by priced crops: median {covered.median():.2f}")
    print(summaries[show].round(3).to_string(index=False))
    print(tables[tables["sample"].eq("all")][["compared", "test", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "clusters"]].round(3).to_string(index=False))
    print(lags[["compared", "quarters_earlier", "estimate", "ci_low", "ci_high", "p"]].round(3).to_string(index=False))
    print(fakes.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
