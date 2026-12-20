"""Figures for the short report on the rural July-September stall and the ideas that did not work.

Every figure is drawn from the result tables in results/predictors, written by test_rural_season.py
and test_seasonal_leads.py. Orange always marks the July-September quarter; blue the other three.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from bihar_figures import AXIS, BLUE, FADE, INK, MUTED, ORANGE
from predictors_figures import WIDE, pct, read, save, signed

QUARTERS = ["Jan–\nMar", "Apr–\nJun", "Jul–\nSep", "Oct–\nDec"]
HUES = [BLUE, BLUE, ORANGE, BLUE]

# Why each of the other ideas was set aside. The names are the first cells of the README's table of
# ideas, so the report can pull each idea's estimate from there.
DROPPED = [
    ("No link: the estimate cannot be told apart from zero",
     ["World crop prices by district crop mix", "Urban labour-force participation", "PM-KISAN instalment timing", "Assembly elections", "Rural wages", "GST collected in the state",
      "State inflation", "Bank deposits and credit", "Internet subscribers", "Mobile internet speed", "Fuel sales", "Electricity supplied", "Public-works employment"]),
    ("A link that fails a timing or placebo check", ["Women's cash-transfer schemes", "Festival timing"]),
    ("A link only in the pandemic years", ["Unusually hot days", "Night lights", "COVID-19 cases"]),
    ("A link that rests on two places", ["Internet shutdowns"]),
    ("A link that does not carry over to later years", ["Goods arriving in a state", "Vehicle purchases", "Smartphone activity"]),
    ("A real link whose source has stopped", ["Foot traffic"]),
    ("A lasting difference between places, not a predictor of change", ["District make-up in 2011", "Survey poverty and women's internet use"]),
]
KEPT = ("Held up on every check", ["rural districts stall every July–September"])


def per10(slope):
    """Percent difference in growth that goes with 10 points more rural share."""
    return pct(0.1 * slope)


def percent_axis(ax, digits=0):
    ax.yaxis.set_major_formatter(lambda v, _: (f"{v:+.{digits}f}%" if v else "0%").replace("-", "−"))


def whiskers(ax, xs, rows, colors, zero=True):
    """A dot with its 95% interval for each row of a result table, slopes shown per 10 points more rural."""
    for x, (_, r), color in zip(xs, rows.iterrows(), colors):
        ax.plot([x, x], [per10(r.ci_low), per10(r.ci_high)], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(x, per10(r.estimate), "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
    if zero:
        ax.axhline(0, color=AXIS, lw=1, zorder=1)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def head(ax, title, note=None):
    ax.set_title(title, fontsize=8.8, fontweight="bold", color=INK, loc="left", pad=16 if note else 7)
    if note:
        ax.text(0, 1.035, note, transform=ax.transAxes, fontsize=7.6, color=MUTED, ha="left", va="bottom")


def bands():
    """Median growth by calendar quarter in four groups of districts, from the most urban to the most rural."""
    b = read("rural_season_bands")
    names = {"under 50% rural": "Under 50% rural", "50 to 75%": "50% to 75% rural", "75 to 90%": "75% to 90% rural", "over 90% rural": "Over 90% rural"}
    fig, axes = plt.subplots(1, 4, figsize=(WIDE, 2.5), sharey=True, constrained_layout=True)
    for ax, (_, r) in zip(axes, b.iterrows()):
        values = [pct(r[f"median_growth_q{q}"]) for q in (1, 2, 3, 4)]
        ax.bar(range(4), values, width=0.58, color=HUES, zorder=2)
        ax.text(2, values[2] + 0.45, f"{values[2]:.0f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=INK)
        ax.set_xticks(range(4))
        ax.set_xticklabels(QUARTERS, fontsize=7.6)
        head(ax, names[r.band], f"{int(r.areas)} district areas")
        ax.grid(axis="y")
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        ax.set_ylim(0, 22)
    axes[0].set_ylabel("Median growth on the previous quarter")
    axes[0].yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    save(fig, "rural_stall_bands")


def repeats():
    """The July-September gap year by year, and how often the more rural half of a state grew slower."""
    q = read("rural_season_by_quarter").query("quarter == 3")
    h = read("rural_season_halves").set_index("quarter")
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 2.95), gridspec_kw={"width_ratios": [1.5, 1]}, constrained_layout=True)
    whiskers(left, q.year, q, [ORANGE] * len(q))
    left.set_xticks(q.year)
    left.set_ylabel("Growth gap in July–September\nper 10 points more rural")
    percent_axis(left)
    head(left, "The July–September gap, year by year", "Each dot is one year; the line through it is the 95% interval")
    left.text(2020.5, per10(q.ci_low.min()) * 0.99, "pandemic years", fontsize=7.5, color=MUTED, ha="center", va="top")

    share = 100 * h.state_quarters_where_rural_half_grew_slower / h.state_quarters
    right.bar(range(4), share, width=0.58, color=HUES, zorder=2)
    for x, quarter in enumerate(h.index):
        right.text(x, share[quarter] + 2, f"{int(h.state_quarters_where_rural_half_grew_slower[quarter])} of {int(h.state_quarters[quarter])}", ha="center", va="bottom", fontsize=8, color=INK)
    right.axhline(50, color=MUTED, lw=1, ls=(0, (4, 3)), zorder=3)
    right.text(3.42, 51.5, "even odds", fontsize=7.5, color=MUTED, ha="right", va="bottom")
    right.set_xticks(range(4))
    right.set_xticklabels(QUARTERS, fontsize=7.6)
    right.set_ylim(0, 100)
    right.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    right.grid(axis="y")
    right.set_axisbelow(True)
    right.tick_params(length=0)
    head(right, "How often the rural half lagged", "Share of state-quarters, 2024–26")
    save(fig, "rural_stall_repeats")


def holds():
    """The same dip in every UPI app, and how much of later years a rule from earlier years explains."""
    c = read("rural_season_checks")
    months = c[c.check.eq("districts of the same state, all-app UPI by month, 2026")].assign(month=lambda x: x.period.str.extract(r"(\d+)").astype(int)).sort_values("month")
    later = read("rural_season_later_years").query("year == 'pooled' and compared_within == 'state and quarter' and fitted_on == 'the 2 years before' and outcome_capped_at.isna()").set_index("predictor")
    leads = read("seasonal_leads_later_years").query("year == 'pooled' and fitted_on == 'the 2 years before' and outcome_capped_at.isna()").set_index("rule")
    rules = [("Rural share and\nthe calendar", later.loc["rural share x four calendar quarters"]),
             ("…and the rain a quarter\nnormally brings", later.loc["rural share x four calendar quarters, and normal seasonal rain"]),
             ("…and two-wheeler sales\nand phone activity", leads.loc["all three"])]
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 2.95), gridspec_kw={"width_ratios": [1, 1.12]}, constrained_layout=True)

    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    whiskers(left, range(len(months)), months, [ORANGE if m in (7, 8, 9) else BLUE for m in months.month])
    left.set_xticks(range(len(months)))
    left.set_xticklabels([names[m - 1] for m in months.month])
    left.set_ylabel("Growth on the previous month\nper 10 points more rural")
    left.set_yticks(np.arange(-1.0, 1.01, 0.5))
    percent_axis(left, 1)
    head(left, "All UPI apps together, 2026", "NPCI counts for every app, month by month")

    for y, (label, r) in zip(range(len(rules) - 1, -1, -1), rules):
        right.plot([100 * r.r2_low, 100 * r.r2_high], [y, y], color=BLUE, lw=2, solid_capstyle="round", zorder=2)
        right.plot(100 * r.r2_oos, y, "o", ms=6.5, mfc=BLUE, mec="white", mew=1.5, zorder=3)
        right.text(100 * r.r2_high + 0.7, y, f"{100 * r.r2_oos:.0f}%", fontsize=8.5, fontweight="bold", color=INK, va="center")
    right.axvline(0, color=AXIS, lw=1, zorder=1)
    right.set_yticks(range(len(rules)))
    right.set_yticklabels([label for label, _ in rules][::-1], color=INK, fontsize=8)
    right.set_ylim(-0.6, len(rules) - 0.4)
    right.set_xlim(-1, 21)
    right.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    right.set_xlabel("Share of 2024–26 growth differences\nbetween districts explained")
    right.grid(axis="x")
    right.set_axisbelow(True)
    right.tick_params(length=0)
    head(right, "As a forecast of later years", "Rule fitted on the two years before each year")
    save(fig, "rural_stall_holds")


def rain():
    """Normal rain and the rural growth gap by calendar quarter, where the rainy season differs."""
    s = read("rural_season_state_profiles")
    states = [("uttar pradesh", "Uttar Pradesh"), ("tamil nadu", "Tamil Nadu")]
    fig, axes = plt.subplots(2, 2, figsize=(WIDE, 3.9), sharex=True, sharey="row", gridspec_kw={"height_ratios": [1, 1.25]}, constrained_layout=True)
    for column, (key, name) in enumerate(states):
        r = s[s.state.eq(key)].sort_values("quarter")
        top, bottom = axes[0, column], axes[1, column]
        top.bar(range(4), 1000 * r.normal_rain_m, width=0.58, color=HUES, zorder=2)
        wettest = int(r.normal_rain_m.to_numpy().argmax())
        top.text(wettest, 1000 * r.normal_rain_m.max() + 25, "rainiest quarter", ha="center", va="bottom", fontsize=7.6, color=MUTED)
        top.grid(axis="y")
        top.set_axisbelow(True)
        top.tick_params(length=0)
        top.set_ylim(0, 1000)
        head(top, name, f"{int(r.areas.iloc[0])} district areas")
        whiskers(bottom, range(4), r, HUES)
        bottom.set_xticks(range(4))
        bottom.set_xticklabels(QUARTERS, fontsize=7.6)
        bottom.set_xlim(-0.6, 3.6)
    axes[0, 0].set_ylabel("Normal rain in\nthe quarter (mm)")
    axes[1, 0].set_ylabel("Growth gap per 10 points\nmore rural")
    percent_axis(axes[1, 0])
    save(fig, "rural_stall_rain")


def spending():
    """Transactions, two-wheeler purchases and active phones in rural districts, by calendar quarter."""
    s = read("seasonal_leads_rural_swing")
    panels = [("log_count", "PhonePe transactions"), ("log_two_wheelers", "New two-wheelers registered"), ("log_phones", "Phones running a speed test")]
    fig, axes = plt.subplots(1, 3, figsize=(WIDE, 2.2), sharey=True, constrained_layout=True)
    for ax, (series, name) in zip(axes, panels):
        whiskers(ax, range(4), s[s.series.eq(series)].sort_values("calendar_quarter"), HUES)
        ax.set_xticks(range(4))
        ax.set_xticklabels(QUARTERS, fontsize=7.6)
        ax.set_xlim(-0.6, 3.6)
        head(ax, name)
    axes[0].set_ylabel("Growth gap per 10 points\nmore rural")
    percent_axis(axes[0])
    save(fig, "rural_stall_spending")


def tally():
    """Every idea tested, as one dot, grouped by the reason it was set aside."""
    groups = DROPPED + [KEPT]
    fig, ax = plt.subplots(figsize=(WIDE, 0.2 * len(groups) + 0.08))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    ax.set_xlim(0, 1)
    ax.set_ylim(len(groups) - 0.5, -0.5)
    ax.axis("off")
    for y, (reason, names) in enumerate(groups):
        kept = reason == KEPT[0]
        ax.text(0.0, y, reason, fontsize=8.3, fontweight="bold" if kept else "normal", color=INK, va="center")
        for k in range(len(names)):
            ax.plot(0.565 + 0.0215 * k, y, "o", ms=7.0, mfc=ORANGE if kept else FADE, mec="white", mew=1.0)
        ax.text(0.565 + 0.0215 * len(names) + 0.004, y, names[0] if kept else str(len(names)), fontsize=8.3, fontweight="bold", color=INK, va="center")
        if y:
            ax.plot([0, 1], [y - 0.5, y - 0.5], color=AXIS, lw=0.5)
    save(fig, "rural_stall_tally")


def main():
    for draw in (bands, repeats, holds, rain, spending, tally):
        draw()


if __name__ == "__main__":
    main()
