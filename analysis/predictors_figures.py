"""Figures for the report on outside predictors of PhonePe payments.

Every figure is drawn from the result tables in results/predictors, written by the test_*.py scripts.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from bihar_figures import AQUA, AXIS, BLUE, FADE, GRID, INK, MUTED, ORANGE, forest
from predictors import RESULTS

FIGURES = RESULTS / "figures"
WIDE = 7.1


def read(name):
    return pd.read_csv(RESULTS / f"{name}.csv")


def pct(log_points):
    return 100 * np.expm1(log_points)


def signed(x, digits=1):
    text = f"{x:+.{digits}f}"
    return ("0." + "0" * digits if float(text) == 0 else text).replace("-", "−")


def p_text(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}" if p < 0.0995 else f"{p:.2f}"


def best_p(row):
    """The bootstrap p-value where one was computed, otherwise the clustered one."""
    return row.p_wild if "p_wild" in row and pd.notna(row.p_wild) else row.p


def per10(elasticity):
    """Percent more of the outcome that goes with 10% more of the lead."""
    return 100 * (1.1 ** elasticity - 1)


def episode(state, base):
    """Transactions per user in a state relative to the rest of India, as an index: the four quarters in `base` = 100."""
    e = read("internet_shutdowns_checks_episodes")
    e = e[e.state.eq(state)].assign(when=lambda x: x.year + (x.quarter - 0.5) / 4)
    return e.assign(index=100 * e.relative / e[e.when.between(*base)].relative.mean())


EPISODES = {"jammu and kashmir": ("Jammu and Kashmir", (2018.5, 2022.5), (2018.5, 2019.5)), "manipur": ("Manipur", (2021.5, 2025.9), (2022.0, 2023.0))}


def row_of(r, label, scale=1.0, percent=False, ten=False, digits=2, **extra):
    """One forest-plot row from a result row. `percent` turns log points into percent changes, `ten` an elasticity into percent per 10%."""
    f = per10 if ten else (lambda v: pct(v * scale)) if percent else (lambda v: v * scale)
    x, low, high = f(r.estimate), f(r.ci_low), f(r.ci_high)
    return {"label": label, "x": x, "low": min(low, high), "high": max(low, high),
            "text": f"{signed(x, digits)} ({signed(min(low, high), digits)} to {signed(max(low, high), digits)})", "p": p_text(best_p(r)), **extra}


def save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f"{name}.png")
    plt.close(fig)


def binned_panel(ax, bins, slope, x_scale, xlabel, ylabel, percent_x=False):
    """Twenty groups of observations, from the largest fall in the lead to the largest rise, with the fitted line."""
    x = pct(bins.x) if percent_x else bins.x * x_scale
    ax.plot(x, pct(bins.y), "o", ms=6.5, mfc=BLUE, mec="white", mew=1.5, zorder=3)
    grid = np.linspace(bins.x.min(), bins.x.max(), 50)
    ax.plot(pct(grid) if percent_x else grid * x_scale, pct(slope * grid), color=INK, lw=1.2, zorder=2)
    ax.axhline(0, color=AXIS, lw=1, zorder=1)
    ax.axvline(0, color=AXIS, lw=1, zorder=1)
    ax.grid(True)
    ax.set_axisbelow(True)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)


def overview():
    """How much of the movement in payment growth each lead accounts for, in the comparison where it was tested."""
    mob = read("google_mobility_checks_pooled").query("sample == 'all quarters' and outcome == 'log_count'").iloc[0]
    veh = read("vahan_registrations_tests").query("term == 'log_vehicles' and shift == 0 and outcome == 'log_count'").iloc[0]
    vd = read("vahan_districts_tests").query("term == 'log_vehicles' and shift == 0 and outcome == 'log_count' and compared_within == 'area, and state by quarter'").iloc[0]
    shut = read("internet_shutdowns_tests").query("shift == 0 and outcome == 'log_count'").iloc[0]
    goods = read("gst_revenue_tests").query("term == 'log_eway_incoming' and shift == 0 and outcome == 'log_count'").iloc[0]
    dev = read("ookla_speedtest_tests").query("term == 'log_devices' and shift == 0 and outcome == 'log_count' and compared_within == 'district, and state by quarter'").iloc[0]
    rows = [("Vehicle purchases\nstates, 2022–26", veh), ("Foot traffic\ndistricts within a state, 2020–22", mob), ("Internet shutdowns\ndistricts, 2018–26", shut),
            ("Goods arriving\nstates, 2019–26", goods), ("Smartphone activity\ndistricts within a state, 2020–26", dev), ("Vehicle purchases\ndistricts within a state, 2022–26", vd)]
    fig, ax = plt.subplots(figsize=(WIDE, 2.1))
    fig.subplots_adjust(left=0.46, right=0.97, top=0.98, bottom=0.21)
    y = np.arange(len(rows))[::-1]
    values = [100 * r.partial_r2 for _, r in rows]
    ax.barh(y, values, height=0.46, color=BLUE, zorder=2)
    for yi, v in zip(y, values):
        ax.text(v + 0.35, yi, f"{v:.1f}%" if v < 10 else f"{v:.0f}%", va="center", fontsize=8.5)
    ax.set_yticks(y)
    ax.set_yticklabels([label.replace("\n", ", ") for label, _ in rows], color=INK)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, 24)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_xlabel("Share of differences in transaction growth accounted for, percent")
    save(fig, "overview")


def foot_traffic():
    bins = read("google_mobility_checks_bins")
    pooled = read("google_mobility_checks_pooled").query("sample == 'all quarters' and outcome == 'log_count'").iloc[0]
    q = read("google_mobility_checks_by_quarter").query("outcome == 'log_count'").reset_index(drop=True)
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDE, 2.95), gridspec_kw={"width_ratios": [1, 1.25]})
    fig.subplots_adjust(left=0.085, right=0.985, top=0.86, bottom=0.2, wspace=0.3)
    binned_panel(a, bins, pooled.estimate, 10, "Change in visits to shops, points", "Change in transactions, percent")
    a.set_title("Each dot: one-twentieth of district-quarters", loc="left", fontsize=8.5, color=MUTED)
    for i, r in q.iterrows():
        color = BLUE if r.period == "calm" else ORANGE
        b.plot([i, i], [pct(r.ci_low), pct(r.ci_high)], color=color, lw=2, solid_capstyle="round", zorder=2)
        b.plot(i, pct(r.estimate), "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
    b.axhline(0, color=AXIS, lw=1, zorder=1)
    b.set_xticks(range(len(q)))
    b.set_xticklabels([f"Q{int(r.quarter)}\n{int(r.year)}" if r.quarter == 1 or i == 0 else f"Q{int(r.quarter)}" for i, r in q.iterrows()])
    b.tick_params(axis="x", length=0)
    b.grid(axis="y")
    b.set_axisbelow(True)
    b.set_ylabel("More transactions per 10-point rise\nin visits, percent")
    for i, text, dx, ha in [(0, "first lockdown\neases", 0.18, "left"), (3, "Delta wave", 0.18, "left"), (4, "Delta\neases", 0.18, "left"), (6, "Omicron\nwave", 0, "center")]:
        r = q.iloc[i]
        b.text(i + dx, pct(r.ci_high) + (0.25 if ha == "center" else -0.2), text, ha=ha, va="bottom" if ha == "center" else "top", fontsize=7.5, color=MUTED, linespacing=1.1)
    b.set_ylim(-1.2, 11.2)
    b.set_xlim(-0.5, len(q) - 0.35)
    b.set_title("The same link, quarter by quarter (orange: waves)", loc="left", fontsize=8.5, color=MUTED)
    save(fig, "foot_traffic")


def foot_traffic_detail():
    place = read("google_mobility_checks_by_place").query("model == 'all five together'").set_index("term")
    names = {"d_retail_and_recreation": "Shops and recreation", "d_grocery_and_pharmacy": "Groceries and pharmacies", "d_transit_stations": "Bus and train stations",
             "d_workplaces": "Workplaces", "d_residential": "Time spent at home"}
    rows = [row_of(place.loc[t], label, percent=True, digits=1) for t, label in names.items()]
    direction = read("google_mobility_checks_direction").set_index("term")
    urban = read("google_mobility_checks_by_urban").set_index("sample")
    rows2 = [row_of(direction.loc["fall"], "When visits fell", percent=True, digits=1, color=ORANGE), row_of(direction.loc["rise"], "When visits rose", percent=True, digits=1, color=ORANGE),
             row_of(urban.loc["least urban third"], "Least urban third of districts", percent=True, digits=1), row_of(urban.loc["middle third"], "Middle third", percent=True, digits=1),
             row_of(urban.loc["most urban third"], "Most urban third of districts", percent=True, digits=1)]
    fig = plt.figure(figsize=(WIDE, 2.5))
    a, b = fig.add_axes([0.235, 0.2, 0.2, 0.66]), fig.add_axes([0.765, 0.2, 0.215, 0.66])
    forest(a, rows, "Percent per 10 points")
    forest(b, rows2, "Percent per 10 points")
    fig.text(0.005, 0.93, "By kind of place, all five in one model", fontsize=8.5, color=MUTED)
    fig.text(0.5, 0.93, "By direction, and by how urban the district is", fontsize=8.5, color=MUTED)
    b.set_xlim(left=0)
    save(fig, "foot_traffic_detail")


def goods():
    t = read("eway_bills_checks_timing").query("k == 4")
    fig = plt.figure(figsize=(WIDE, 2.95))
    a, b = fig.add_axes([0.105, 0.2, 0.4, 0.6]), fig.add_axes([0.745, 0.2, 0.235, 0.66])
    for outcome, color, shift_x, label in [("log_count", BLUE, -0.09, "Number of transactions"), ("log_value", ORANGE, 0.09, "Rupee value")]:
        r = t[t.outcome.eq(outcome)].sort_values("shift")
        a.vlines(r["shift"] + shift_x, r.ci_low, r.ci_high, color=color, lw=2, zorder=2)
        a.plot(r["shift"] + shift_x, r.estimate, "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3, label=label)
    a.axhline(0, color=AXIS, lw=1, zorder=1)
    a.axvspan(0.5, 4.6, color=BLUE, alpha=0.06, lw=0)
    a.set_xlim(-4.6, 4.6)
    a.set_xticks([-4, -2, -1, 0, 1, 2, 4])
    a.set_xticklabels(["4", "2", "1", "0", "1", "2", "4"])
    a.text(3.1, 0.9, "goods come first", transform=a.get_xaxis_transform(), ha="center", fontsize=8, color=MUTED)
    a.grid(axis="y")
    a.set_axisbelow(True)
    a.set_xlabel("←  goods later      quarters apart      goods earlier  →")
    a.set_ylabel("Extra payment growth per 1%\nmore goods arriving, percent")
    a.legend(loc="lower left", bbox_to_anchor=(-0.03, 1.0), ncol=2, frameon=False, fontsize=8, handletextpad=0.2, columnspacing=1.2)
    fig.text(0.005, 0.93, "When: goods measured earlier or later than the payments", fontsize=8.5, color=MUTED)
    f = read("eway_bills_checks_flows").query("outcome == 'log_count'").set_index("term")
    rows = [row_of(f.loc[k], label) for k, label in [("log_arriving", "Consignments arriving\nfrom other states"), ("log_within", "Consignments moving\nwithin the state"),
                                                       ("log_leaving", "Consignments leaving\nfor other states"), ("log_arriving_value", "Rupee value of\ngoods arriving")]]
    forest(b, rows, "Percent per 1% more goods")
    fig.text(0.56, 0.93, "Which movement of goods (transactions)", fontsize=8.5, color=MUTED)
    save(fig, "goods")


def goods_scatter():
    bins = read("eway_bills_checks_bins")
    main = read("gst_revenue_tests").query("term == 'log_eway_incoming' and shift == 0").set_index("outcome")
    h = read("eway_bills_checks_holdout").query("shift == 0 and year != 'pooled'")
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDE, 2.75), gridspec_kw={"width_ratios": [1.2, 1]})
    fig.subplots_adjust(left=0.085, right=0.985, top=0.86, bottom=0.2, wspace=0.32)
    binned_panel(a, bins[bins.outcome.eq("log_count")], main.loc["log_count"].estimate, 1, "Growth in goods arriving, percent", "Growth in transactions, percent", percent_x=True)
    a.set_title("Each dot: one-fifteenth of state-quarters", loc="left", fontsize=8.5, color=MUTED)
    x, width = np.arange(len(h) // 2), 0.37
    for k, (outcome, color, name) in enumerate([("log_count", BLUE, "Transactions"), ("log_value", ORANGE, "Rupee value")]):
        v = h[h.outcome.eq(outcome)].corr_oos.to_numpy()
        b.bar(x + (k - 0.5) * (width + 0.03), v, width=width, color=color, zorder=2, label=name)
        for xi, vi in zip(x + (k - 0.5) * (width + 0.03), v):
            b.text(xi, vi + (0.02 if vi >= 0 else -0.02), f"{vi:.2f}".replace("-", "−"), ha="center", va="bottom" if vi >= 0 else "top", fontsize=7.5)
    b.axhline(0, color=AXIS, lw=1, zorder=1)
    b.set_xticks(x)
    b.set_xticklabels(h[h.outcome.eq("log_count")].year.astype(int))
    b.tick_params(axis="x", length=0)
    b.set_ylim(-0.3, 0.8)
    b.grid(axis="y")
    b.set_axisbelow(True)
    b.set_ylabel("Correlation, predicted and actual")
    b.set_title("Does the earlier rule rank states rightly?", loc="left", fontsize=8.5, color=MUTED)
    b.legend(loc="upper right", frameon=False, fontsize=8, handlelength=1, borderaxespad=0.2)
    save(fig, "goods_scatter")


def vehicles():
    state = read("vahan_registrations_tests").query("term == 'log_vehicles' and shift == 0").set_index("outcome")
    d = read("vahan_districts_tests").query("term == 'log_vehicles' and shift == 0").set_index(["compared_within", "outcome"])
    rows = []
    for outcome, color in [("log_count", BLUE), ("log_value", ORANGE)]:
        rows += [row_of(state.loc[outcome], "States compared across India", ten=True, digits=2, color=color),
                 row_of(d.loc[("area and quarter", outcome)], "Districts compared across India", ten=True, digits=2, color=color),
                 row_of(d.loc[("area, and state by quarter", outcome)], "Districts compared within their state", ten=True, digits=2, color=color)]
    fig, ax = plt.subplots(figsize=(WIDE, 2.7))
    fig.subplots_adjust(left=0.335, right=0.68, top=0.8, bottom=0.17)
    forest(ax, rows, "Extra payment growth where registrations grew 10% faster, percent", [("estimate (95% interval)", "text"), ("p", "p")], column_gap=0.64)
    ax.axhline(2.5, color=AXIS, lw=0.8)
    handles = [plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="Number of transactions"),
               plt.Line2D([], [], marker="o", ms=6.5, mfc=ORANGE, mec="white", color=ORANGE, lw=2, label="Rupee value of transactions")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=2, frameon=False, fontsize=8.5)
    save(fig, "vehicles")


def vehicles_detail():
    t = read("vahan_districts_timing").query("k == 4 and outcome == 'log_count'").set_index(["term", "shift"])
    cars = read("vahan_districts_tests").query("term == 'log_cars' and outcome == 'log_count' and compared_within == 'area, and state by quarter'").set_index("shift")
    rows = [row_of(t.loc[("log_two_wheelers", 0)], "Two-wheelers, same year", ten=True, digits=2), row_of(t.loc[("log_two_wheelers", -4)], "Two-wheelers, the year after", ten=True, digits=2, color=FADE),
            row_of(cars.loc[0], "Cars, same year", ten=True, digits=2), row_of(cars.loc[-4], "Cars, the year after", ten=True, digits=2, color=FADE),
            row_of(t.loc[("log_vehicles", 0)], "All vehicles, same year", ten=True, digits=2), row_of(t.loc[("log_vehicles", -4)], "All vehicles, the year after", ten=True, digits=2, color=FADE)]
    bins = read("vahan_districts_bins").query("outcome == 'log_count'")
    slope = read("vahan_districts_tests").query("term == 'log_vehicles' and shift == 0 and outcome == 'log_count' and compared_within == 'area, and state by quarter'").estimate.iloc[0]
    fig = plt.figure(figsize=(WIDE, 2.75))
    a, b = fig.add_axes([0.085, 0.2, 0.33, 0.66]), fig.add_axes([0.72, 0.2, 0.24, 0.66])
    binned_panel(a, bins, slope, 1, "Growth in registrations, percent", "Growth in transactions, percent", percent_x=True)
    a.set_ylim(-1.6, 1.6)
    a.set_title("Districts against their own state", loc="left", fontsize=8.5, color=MUTED)
    forest(b, rows, "Percent per 10% more vehicles")
    fig.text(0.5, 0.93, "By kind of vehicle (grey: the timing check)", fontsize=8.5, color=MUTED)
    save(fig, "vehicles_detail")


def shutdown_episodes():
    fig, axes = plt.subplots(1, 2, figsize=(WIDE, 2.7), sharey=True)
    fig.subplots_adjust(left=0.115, right=0.975, top=0.84, bottom=0.14, wspace=0.08)
    for ax, (state, (title, span, base)) in zip(axes, EPISODES.items()):
        s = episode(state, base)
        s = s[s.when.between(*span)]
        index = s["index"]
        for _, r in s.iterrows():
            if r.shutdown_share >= 0.25:
                ax.axvspan(r.when - 0.125, r.when + 0.125, color=ORANGE, alpha=0.18, lw=0)
            elif r.throttle_share >= 0.1:
                ax.axvspan(r.when - 0.125, r.when + 0.125, color=AQUA, alpha=0.14, lw=0)
        ax.plot(s.when, index, color=BLUE, lw=2, solid_joinstyle="round", zorder=3)
        low = index.idxmin()
        ax.plot(s.when[low], index[low], "o", ms=6.5, mfc=BLUE, mec="white", mew=1.5, zorder=4)
        ax.annotate(f"{index[low]:.0f}", (s.when[low], index[low]), textcoords="offset points", xytext=(7, -2), fontsize=8.5)
        ax.axhline(100, color=MUTED, lw=1.2, ls=(0, (6, 4)), zorder=1)
        ax.set_title(title, loc="left", fontsize=9, color=INK)
        ax.set_xticks(range(int(np.ceil(span[0])), int(np.floor(span[1])) + 1))
        ax.set_xlim(*span)
        ax.set_ylim(0, 125)
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Transactions per user, relative to the\nrest of India (year before = 100)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=ORANGE, alpha=0.3, lw=0, label="Internet shut for a quarter of the days or more"),
               plt.Rectangle((0, 0), 1, 1, color=AQUA, alpha=0.25, lw=0, label="Mobile internet held to 2G speeds")]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.99, 1.0), ncol=2, frameon=False, fontsize=8.5)
    save(fig, "shutdown_episodes")


def shutdown_reasons():
    r = read("internet_shutdowns_checks_by_reason").query("compared_within == 'district, and state by quarter' and outcome == 'log_count'").set_index("reason")
    order = [("violence, protest or conflict", "During violence, protest or conflict"), ("exam, festival, election or official visit", "For an exam, festival, election\nor official visit"),
             ("precaution, reason not given (other tracker)", "Precaution, reason not recorded"), ("after trouble began (other tracker)", "After trouble began, reason not recorded")]
    rows = [row_of(r.loc[k], label, scale=100, digits=0) for k, label in order]
    fig, ax = plt.subplots(figsize=(WIDE, 2.25))
    fig.subplots_adjust(left=0.36, right=0.7, top=0.86, bottom=0.21)
    forest(ax, rows, "Change in a day's transactions per day shut down, percent", [("estimate (95% interval)", "text"), ("p", "p")], column_gap=0.57)
    ax.set_xlim(-180, 80)
    save(fig, "shutdown_reasons")


def devices():
    t = read("ookla_speedtest_tests").query("compared_within == 'district, and state by quarter' and outcome == 'log_count'").set_index(["term", "shift"])
    rows = []
    for term, name in [("log_devices", "Devices running a test"), ("log_tests", "Speedtest runs"), ("log_download", "Download speed")]:
        rows += [row_of(t.loc[(term, 0)], f"{name}, same year", ten=True, digits=2), row_of(t.loc[(term, 1)], "    a quarter earlier", ten=True, digits=2, color=AQUA),
                 row_of(t.loc[(term, -4)], "    the year after", ten=True, digits=2, color=FADE)]
    fig, ax = plt.subplots(figsize=(WIDE, 2.4))
    fig.subplots_adjust(left=0.3, right=0.7, top=0.83, bottom=0.18)
    forest(ax, rows, "Extra transaction growth where the measure grew 10% faster, percent", [("estimate (95% interval)", "text"), ("p", "p")], column_gap=0.52)
    for y in (2.5, 5.5):
        ax.axhline(y, color=AXIS, lw=0.8)
    handles = [plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="Same year"),
               plt.Line2D([], [], marker="o", ms=6.5, mfc=AQUA, mec="white", color=AQUA, lw=2, label="Measured a quarter earlier"),
               plt.Line2D([], [], marker="o", ms=6.5, mfc=FADE, mec="white", color=FADE, lw=2, label="Measured the year after (timing check)")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=3, frameon=False, fontsize=8.5)
    save(fig, "devices")


def later_years():
    """Of the differences between places in later years, the share explained by a rule fitted on the years before."""
    def pooled(name, query="year == 'pooled'"):
        return read(name).query("year == 'pooled' and outcome == 'log_count'").query(query)

    def row(r, label, color=BLUE):
        x, low, high = 100 * r.r2_oos, 100 * r.r2_low, 100 * r.r2_high
        return {"label": label, "x": x, "low": low, "high": high, "color": color, "text": f"{signed(x)} ({signed(low)} to {signed(high)})",
                "rank": f"{signed(r.corr_oos, 2)} ({signed(r.corr_low, 2)} to {signed(r.corr_high, 2)})"}

    def pair(table, label):
        t = table.set_index("shift")
        return [row(t.loc[0], label), row(t.loc[1], "    a quarter earlier", AQUA)]

    c = pooled("combined_leads_holdout", "geography == 'district areas' and compared_within == 'quarter' and leads == 'all together'").set_index("timing")
    rows = [row(pooled("google_mobility_checks_holdout").iloc[0], "Foot traffic (districts in a state)"),
            *pair(pooled("eway_bills_checks_holdout"), "Goods arriving (states)"),
            *pair(pooled("vahan_registrations_holdout", "regressors == 'log_vehicles'"), "Vehicle purchases (states)"),
            *pair(pooled("vahan_districts_holdout", "regressors == 'log_vehicles' and compared_within == 'state and quarter'"), "Vehicle purchases (districts in a state)"),
            row(pooled("internet_shutdowns_holdout", "shift == 0 and compared_within == 'quarter'").iloc[0], "Internet shutdowns (districts)"),
            *pair(pooled("ookla_speedtest_holdout", "regressors == 'log_devices'"), "Smartphone activity (districts in a state)"),
            row(c.loc["same quarter"], "Three leads together (districts)"), row(c.loc["previous quarter"], "    a quarter earlier", AQUA)]
    fig, ax = plt.subplots(figsize=(WIDE, 3.25))
    fig.subplots_adjust(left=0.345, right=0.6, top=0.84, bottom=0.14)
    forest(ax, rows, "Share of later differences explained, percent", [("share explained\n(95% interval)", "text"), ("ranking: correlation\n(95% interval)", "rank")], column_gap=0.76)
    ax.set_xlim(-27, 20)
    for y in (1.5, 3.5, 4.5, 6.5, 8.5, 10.5):
        ax.axhline(y, color=AXIS, lw=0.8)
    handles = [plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="Lead measured in the same quarter as the payments"),
               plt.Line2D([], [], marker="o", ms=6.5, mfc=AQUA, mec="white", color=AQUA, lw=2, label="Lead measured a quarter earlier")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=2, frameon=False, fontsize=8.5)
    save(fig, "later_years")


def main():
    for figure in (overview, foot_traffic, foot_traffic_detail, goods, goods_scatter, vehicles, vehicles_detail, shutdown_episodes, shutdown_reasons, devices, later_years):
        figure()


if __name__ == "__main__":
    main()
