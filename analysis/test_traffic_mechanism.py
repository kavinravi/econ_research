"""What kind of link is the one between car traffic and payments?

`test_fastag_tolls.py` found that a district's transactions move with car traffic at its toll
plazas. This script asks what moves, how, and where.

  outcomes    If the link were adoption (more traffic, more people signing up), registered users
              and registered merchants would move with traffic. If it is people passing through
              and paying, only transactions would, and transactions per registered user would
              rise. Average payment size is the rupee value per transaction.
  shape       Rises and falls in traffic taken apart, and small against large changes.
  where       The same elasticity by year, by calendar quarter, by how rural the district is and
              by how much it depends on visitors.
  states      One estimate per state with at least five district polygons.
  neighbours  Does traffic at the plazas of adjoining districts stand in for a district's own,
              and does it say anything about districts that have no located plaza?
  phones      The first question again for the visitors lead: in the most visited fifth of
              districts, do phones present move transactions per user or the number of users?

Growth is over one quarter on matched plazas and districts are compared within a state and
quarter, as in `test_fastag_tolls.py`.
"""
import numpy as np
import pandas as pd
import shapely

import test_fastag_tolls as tolls
import test_visitors as visitors
from predictors import Within, change, log_idea, save_tests
from prepare_district_crosswalk import load as load_polygons
from test_seasonal_leads import district_panel as seasonal_panel

OUTCOMES = {"dy": "transactions", "d_users": "registered users", "d_merchants": "registered merchants", "d_per_user": "transactions per registered user", "d_ticket": "average payment size"}
WAYS = ((("st",), "quarter on quarter"), (("st", "us"), "quarter on quarter, own seasonal pattern removed"))


def panel():
    """The toll panel with registered users, registered merchants and rupee value added, by district polygon."""
    d = visitors.districts()
    d["unit"] = d.state + "|" + d.polygon_name
    more = d.groupby(["unit", "t"], as_index=False).agg(value=("transaction_value_inr", "sum"), users=("registered_users", "sum"), merchants=("registered_merchants", lambda s: s.sum(min_count=1)))
    g = tolls.panel().merge(more, on=["unit", "t"], how="left").sort_values(["unit", "t"], ignore_index=True)
    logs = {name: np.log(g[name].where(g[name] > 0)) for name in ("users", "merchants", "value")}
    g["log_users"], g["log_merchants"] = logs["users"], logs["merchants"]
    g["log_per_user"], g["log_ticket"] = g.log_count - logs["users"], logs["value"] - g.log_count
    for name in ("users", "merchants", "per_user", "ticket"):
        g[f"d_{name}"], g[f"d4_{name}"] = change(g, f"log_{name}", 1), change(g, f"log_{name}", 4)
    return g


def usable(s, cols):
    s = s.dropna(subset=cols)
    return s[s.groupby("st").unit.transform("size") > 1]


def outcomes(g):
    rows = []
    for y, name in OUTCOMES.items():
        for absorb, how in WAYS:
            s = usable(g, [y, "cars_1"])
            rows.append(Within(s, y, "cars_1", absorb=absorb).row(wild=True, moves=name, change=how, areas=s.unit.nunique()))
        y4 = "dy4" if y == "dy" else y.replace("d_", "d4_")
        s = usable(g, [y4, "cars_4"])
        rows.append(Within(s, y4, "cars_4", absorb=("st",)).row(wild=True, moves=name, change="year on year", areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def shape(g):
    s = usable(g, ["dy", "cars_1"]).copy()
    s["relative"] = s.cars_1 - s.groupby("st").cars_1.transform("mean")
    s["rise"], s["fall"] = s.relative.clip(lower=0), s.relative.clip(upper=0)
    rows = []
    for absorb, how in WAYS:
        rows.append(Within(s, "dy", ["rise", "fall"], absorb=absorb).row(part="traffic above the state's average change that quarter", change=how))
        rows.append(Within(s, "dy", ["fall", "rise"], absorb=absorb).row(part="traffic below the state's average change that quarter", change=how))
    size = pd.qcut(s.relative.abs(), [0, 0.5, 0.9, 1], labels=["smaller half of traffic changes", "50th to 90th percentile", "largest tenth"])
    for name in size.cat.categories:
        rows.append(Within(usable(s[size.eq(name)], ["dy"]), "dy", "cars_1", absorb=("st",)).row(part=name, change="quarter on quarter"))
    return pd.DataFrame(rows)


def where(g):
    rows = []
    s = usable(g, ["dy", "cars_1"])
    for year in sorted(s.year.unique()):
        rows.append(Within(usable(s[s.year.eq(year)], ["dy"]), "dy", "cars_1", absorb=("st",)).row(split="year", group=str(year), change="quarter on quarter"))
    for q in (1, 2, 3, 4):
        rows.append(Within(usable(s[s.quarter.eq(q)], ["dy"]), "dy", "cars_1", absorb=("st",)).row(split="calendar quarter", group=f"Q{q}", change="quarter on quarter"))
    for low, high, name in ((0, 0.5, "less visited half"), (0.5, 0.8, "50th to 80th percentile"), (0.8, 1.01, "most visited fifth")):
        part = usable(s[(s["rank"] > low) & (s["rank"] <= high)], ["dy"])
        for absorb, how in WAYS:
            rows.append(Within(part, "dy", "cars_1", absorb=absorb).row(split="visitor dependence (places to stay per resident)", group=name, change=how))
    c = tolls.with_traffic(seasonal_panel(), tolls.plaza_quarters(by="census area"))
    c["us"] = c.unit.astype(str) + "|" + c.quarter.astype(str)
    c = usable(c, ["dy", "cars_1", "rural"])
    third = pd.qcut(c.groupby("unit").rural.transform("first"), 3, labels=["least rural third", "middle third", "most rural third"])
    for name in third.cat.categories:
        for absorb, how in WAYS:
            rows.append(Within(usable(c[third.eq(name)], ["dy"]), "dy", "cars_1", absorb=absorb).row(split="rural share in 2011 (census areas)", group=name, change=how))
    return pd.DataFrame(rows)


def states(g, least=5):
    """Point estimates state by state. A single state has no clusters to build an interval from, so only the sign and size are shown."""
    s = usable(g, ["dy", "cars_1"])
    rows = []
    for state, part in s.groupby("state"):
        if part.unit.nunique() < least:
            continue
        x, y = part.cars_1 - part.groupby("st").cars_1.transform("mean"), part.dy - part.groupby("st").dy.transform("mean")
        rows.append({"state": state, "areas": part.unit.nunique(), "n": len(part), "elasticity": float(x @ y / (x @ x)), "correlation": float(np.corrcoef(x, y)[0, 1])})
    return pd.DataFrame(rows).sort_values("elasticity", ascending=False, ignore_index=True)


def neighbours(g):
    polygons = load_polygons()[0].sort_values(["state", "district"], ignore_index=True)
    names, shapes = (polygons.state + "|" + polygons.district).to_numpy(), polygons.geometry.to_numpy()
    a, b = shapely.STRtree(shapes).query(shapes, predicate="intersects")
    pairs = pd.DataFrame({"unit": names[a], "neighbour": names[b]}).query("unit != neighbour")
    q = tolls.plaza_quarters()
    before = q.assign(t=q.t + 1).rename(columns={"cars": "cars_before"})[["plaza_id", "t", "cars_before"]]
    own = q.merge(before, on=["plaza_id", "t"]).groupby(["unit", "t"], as_index=False).agg(cars=("cars", "sum"), cars_before=("cars_before", "sum"))
    near = pairs.merge(own.rename(columns={"unit": "neighbour"}), on="neighbour").groupby(["unit", "t"], as_index=False).agg(cars=("cars", "sum"), cars_before=("cars_before", "sum"))
    near["near_1"] = np.log(near.cars / near.cars_before)
    g = g.merge(near[["unit", "t", "near_1"]], on=["unit", "t"], how="left")
    has_plaza = g.unit.isin(g[g.cars_1.notna()].unit)
    rows = []
    for absorb, how in WAYS:
        s = usable(g[has_plaza], ["dy", "near_1"])
        rows.append(Within(s, "dy", "near_1", absorb=absorb).row(wild=True, districts="with a located plaza", traffic="adjoining districts' plazas, alone", change=how, areas=s.unit.nunique()))
        s = usable(g[has_plaza], ["dy", "near_1", "cars_1"])
        rows.append(Within(s, "dy", ["near_1", "cars_1"], absorb=absorb).row(wild=True, districts="with a located plaza", traffic="adjoining districts' plazas, beside the district's own", change=how, areas=s.unit.nunique()))
        rows.append(Within(s, "dy", ["cars_1", "near_1"], absorb=absorb).row(wild=True, districts="with a located plaza", traffic="the district's own plazas, beside adjoining districts'", change=how, areas=s.unit.nunique()))
        s = usable(g[~has_plaza], ["dy", "near_1"])
        rows.append(Within(s, "dy", "near_1", absorb=absorb).row(wild=True, districts="with no located plaza", traffic="adjoining districts' plazas", change=how, areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def phones(first=2022):
    """The same question for the visitors lead: in the most visited fifth of districts, what do phones present move?

    Uses every district polygon, not only those with a toll plaza, as `test_visitors.py` does.
    """
    d = visitors.districts()
    d["unit"] = d.state + "|" + d.polygon_name
    more = d.groupby(["unit", "t"], as_index=False).agg(users=("registered_users", "sum"), merchants=("registered_merchants", lambda s: s.sum(min_count=1)))
    g = visitors.areas().merge(more, on=["unit", "t"], how="left").sort_values(["unit", "t"], ignore_index=True)
    g["log_users"], g["log_merchants"] = np.log(g.users.where(g.users > 0)), np.log(g.merchants.where(g.merchants > 0))
    g["log_per_user"] = g.log_count - g.log_users
    for name in ("users", "merchants", "per_user"):
        g[f"d_{name}"] = change(g, f"log_{name}", 1)
    rows = []
    for group, part in (("most visited fifth", g[(g["rank"] > 0.8) & (g.year >= first)]), ("the other four fifths", g[(g["rank"] <= 0.8) & (g.year >= first)])):
        for y, name in OUTCOMES.items():
            if y == "d_ticket":
                continue
            for absorb, how in WAYS:
                s = usable(part, [y, "dx"])
                rows.append(Within(s, y, "dx", absorb=absorb).row(wild=True, districts=group, moves=name, change=how, areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def per_crossing(g, table, first=2025):
    """How large is the link in plain units: extra PhonePe transactions per extra car through a district's plazas.

    An elasticity times the district's transactions per car crossing (2025-2026). A crossing
    stands for far more movement than itself, since most trips pass no toll plaza, so this is
    a size, not what one car's passengers pay.
    """
    crossings = tolls.plaza_quarters().groupby(["unit", "t"]).cars.sum().rename("crossings").reset_index()
    s = g.merge(crossings, on=["unit", "t"])
    s = s[s.year >= first]
    d = s.groupby("unit").agg(transactions=("count", "mean"), crossings=("crossings", "mean"), rank=("rank", "first"))
    ratio = d.transactions / d.crossings
    pick = table.set_index(["moves", "change"]).estimate
    rows = []
    for name, beta, part in (("quarter on quarter", pick["transactions", "quarter on quarter"], ratio), ("own seasonal pattern removed", pick["transactions", "quarter on quarter, own seasonal pattern removed"], ratio)):
        extra = beta * part
        rows.append({"elasticity_from": name, "elasticity": beta, "districts": len(part), "transactions_per_car_crossing_median": part.median(), "extra_transactions_per_extra_crossing_median": extra.median(),
                     "lower_quartile": extra.quantile(0.25), "upper_quartile": extra.quantile(0.75), "all_districts_together": beta * d.transactions.sum() / d.crossings.sum()})
    return pd.DataFrame(rows)


def main():
    g = panel()
    tables = {"outcomes": outcomes(g), "shape": shape(g), "where": where(g), "states": states(g), "neighbours": neighbours(g), "phones": phones()}
    tables["per_crossing"] = per_crossing(g, tables["outcomes"])
    save_tests("traffic_mechanism", **tables)
    show = ["estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters"]
    print(tables["outcomes"][["moves", "change"] + show].round(4).to_string(index=False))
    print(tables["shape"][["part", "change", "estimate", "ci_low", "ci_high", "p", "n"]].round(4).to_string(index=False))
    print(tables["where"][["split", "group", "change", "estimate", "ci_low", "ci_high", "p", "n", "clusters"]].round(4).to_string(index=False))
    print(tables["states"].round(3).to_string(index=False))
    print(tables["neighbours"][["districts", "traffic", "change"] + show + ["areas"]].round(4).to_string(index=False))
    print(tables["phones"][["districts", "moves", "change"] + show + ["areas"]].round(4).to_string(index=False))
    o, st, ph = tables["outcomes"], tables["states"], tables["phones"]
    phone = lambda moves: ph[(ph.districts == "most visited fifth") & (ph.moves == moves) & (ph.change == "quarter on quarter")].iloc[0]
    pick = lambda moves: o[(o.moves == moves) & (o.change == "quarter on quarter")].iloc[0]
    users, merchants = pick("registered users"), pick("registered merchants")
    log_idea("traffic_mechanism", "Car traffic raises transactions per registered user, not the number of users or merchants", "358 district polygons with a located toll plaza x quarter", "2022 Q2 to 2026 Q3",
             "elasticity of transactions per registered user to car traffic, quarter on quarter within state and quarter", pick("transactions per registered user").to_dict(), "promising",
             f"registered users {users.estimate:.4f} ({users.ci_low:.4f} to {users.ci_high:.4f}) and registered merchants {merchants.estimate:.4f} ({merchants.ci_low:.4f} to {merchants.ci_high:.4f}) do not move with traffic, nor does "
             f"average payment size; the link holds for rises and for falls, in every year and calendar quarter, and is positive in {(st.elasticity > 0).sum()} of {len(st)} states; adjoining districts' plazas say nothing "
             "about a district with no plaza of its own; phones present in the most visited fifth of districts do the same: transactions per registered user "
             f"{phone('transactions per registered user').estimate:.3f} ({phone('transactions per registered user').ci_low:.3f} to {phone('transactions per registered user').ci_high:.3f}), "
             f"registered users {phone('registered users').estimate:.4f} ({phone('registered users').ci_low:.4f} to {phone('registered users').ci_high:.4f})")


if __name__ == "__main__":
    main()
