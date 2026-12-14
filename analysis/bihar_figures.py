"""Figures for the Bihar rainfall, rice, income and payments write-up."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from scipy import stats

OUT = Path(__file__).resolve().parent / "results" / "bihar_rain_rice"
FIGURES = OUT / "figures"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, AXIS, FADE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#9a9a9a"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": MUTED, "axes.linewidth": 0.8,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelsize": 8, "ytick.labelsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "grid.color": GRID, "grid.linewidth": 0.8, "figure.dpi": 200, "savefig.dpi": 300,
    "pdf.fonttype": 42,
})


def read(name):
    return pd.read_csv(OUT / name)


def pct(log_points):
    return 100 * np.expm1(log_points)


def pvalue(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}" if p < 0.0995 else f"{p:.2f}"


def forest(ax, rows, xlabel, columns=(), zero=True, column_gap=0.2):
    """Point estimates with 95% intervals, one labelled row each, optional text columns."""
    n = len(rows)
    for i, row in enumerate(rows):
        y = n - 1 - i
        color = row.get("color", BLUE)
        if row.get("low") is not None:
            ax.plot([row["low"], row["high"]], [y, y], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(row["x"], y, "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
        if row.get("reference") is not None:  # the original note's figure, shown hollow
            ax.plot(row["reference"], y + 0.28, "D", ms=4.5, mfc="white", mec=MUTED, mew=1.2, zorder=3)
    ax.set_yticks(range(n))
    ax.set_yticklabels([r["label"] for r in rows][::-1], color=INK)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.7, n - 0.3)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    if zero:
        ax.axvline(0, color=AXIS, lw=1, zorder=1)
    transform = ax.get_yaxis_transform()
    for k, (title, key) in enumerate(columns):
        x = 1.04 + column_gap * k
        ax.text(x, n - 0.3, title, transform=transform, ha="left", va="bottom", fontsize=7.5, color=MUTED,
                linespacing=1.15)
        for i, row in enumerate(rows):
            ax.text(x, n - 1 - i, row.get(key, ""), transform=transform, ha="left", va="center", fontsize=8)


def rain_to_rice():
    r = read("rain_to_rice.csv")
    main = r[r.model.str.startswith("chirps_v3|2018-2023") & r.outcome.eq("log_rice_mt")].set_index("term")
    note = {"jjas_dry": -10.5, "jjas_wet": 9.4, "jas_dry": 1.2, "jas_wet": 1.5}
    labels = {
        "jjas_dry": "Dry June–September\n(below −1 SD)", "jjas_wet": "Wet June–September\n(above +1 SD)",
        "jas_dry": "Dry July–September", "jas_wet": "Wet July–September",
    }
    rows = []
    for term, label in labels.items():
        m = main[main.model.str.endswith("dry_wet")].loc[term]
        rows.append({"label": label, "x": pct(m.estimate), "low": pct(m.ci_low), "high": pct(m.ci_high),
                     "reference": note[term], "p1": pvalue(m.p_cluster), "p2": pvalue(m.p_placebo)})
    for term, label in [("jjas_z", "Each +1 SD of June–September rain"), ("jas_z", "Each +1 SD of July–September rain")]:
        m = main[main.model.str.endswith("|linear")].loc[term]
        rows.append({"label": label, "x": pct(m.estimate), "low": pct(m.ci_low), "high": pct(m.ci_high),
                     "color": ORANGE, "p1": pvalue(m.p_cluster), "p2": pvalue(m.p_placebo)})
    fig, ax = plt.subplots(figsize=(7.1, 2.7))
    fig.subplots_adjust(left=0.34, right=0.74, top=0.79, bottom=0.18)
    forest(ax, rows, "Difference in Kharif rice output, percent (95% interval)",
           [("p, district\nclusters", "p1"), ("p, placebo\nmonsoons", "p2")], column_gap=0.33)
    handles = [
        plt.Line2D([], [], marker="D", ms=4.5, mfc="white", mec=MUTED, mew=1.2, ls="", label="Original note"),
        plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="Rebuilt: dry or wet year vs normal"),
        plt.Line2D([], [], marker="o", ms=6.5, mfc=ORANGE, mec="white", color=ORANGE, lw=2, label="Rebuilt: continuous rainfall"),
    ]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=3, frameon=False,
               fontsize=7.5, handletextpad=0.4, columnspacing=1.2)
    fig.savefig(FIGURES / "rain_to_rice.png")
    plt.close(fig)


def rice_to_payments(plausible=(0.0, 0.08)):
    r = read("rice_to_payments.csv").set_index("model")
    labels = [
        ("q4 count", "Oct–Dec count (the note's model)", BLUE),
        ("q4 count, district trends", "  with district growth trends", BLUE),
        ("q4 count, year-on-year changes", "  year-on-year changes", BLUE),
        ("q4 count, year-on-year changes, without 2020", "  year-on-year changes, no 2020", BLUE),
        ("q4 value", "Oct–Dec rupee value", ORANGE),
        ("next q1 count", "Next Jan–Mar count", FADE),
        ("q3 count (before harvest)", "Jul–Sep count (before harvest)", FADE),
    ]
    rows = []
    for model, label, color in labels:
        m = r.loc[model]
        spatial = stats.t.ppf(0.975, m.districts - 1) * m.se_conley
        p_spatial = 2 * stats.t.sf(abs(m.estimate / m.se_conley), m.districts - 1)
        rows.append({"label": label, "x": 10 * m.estimate, "low": 10 * (m.estimate - spatial),
                     "high": 10 * (m.estimate + spatial), "color": color, "p1": pvalue(m.p_cluster),
                     "p2": pvalue(p_spatial)})
    fig, ax = plt.subplots(figsize=(7.1, 2.8))
    fig.subplots_adjust(left=0.34, right=0.74, top=0.86, bottom=0.22)
    ax.axvspan(10 * plausible[0], 10 * plausible[1], color=AQUA, alpha=0.13, lw=0, zorder=0)
    forest(ax, rows, "Change in payments when rice output is 10% higher,\npercent (95% interval, spatial errors)",
           [("p, district\nclusters", "p1"), ("p, spatial\nerrors", "p2")], column_gap=0.33)
    ax.text(10 * np.mean(plausible), len(rows) - 0.3, "range rice's income\nshare would predict", ha="center",
            va="bottom", fontsize=7, color=MUTED, linespacing=1.1)
    fig.savefig(FIGURES / "rice_to_payments.png")
    plt.close(fig)


def prior_posterior():
    b = read("rice_to_payments.csv").set_index("model").loc["q4 count"]
    grid = np.linspace(-0.2, 0.2, 801)
    panels = [("Weak prior: Normal(0, 1)", 0.0, 1.0), ("Informed prior: Normal(0.04, 0.04)", 0.04, 0.04)]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.0))
    fig.subplots_adjust(left=0.03, right=0.97, top=0.86, bottom=0.22, wspace=0.1)
    for ax, (title, m0, s0) in zip(axes, panels):
        se = b.se_conley
        precision = 1 / se**2 + 1 / s0**2
        mean, sd = (b.estimate / se**2 + m0 / s0**2) / precision, precision**-0.5
        # The data curve is dashed and drawn last so it stays visible where the posterior sits on top of it.
        curves = [("Prior", stats.norm.pdf(grid, m0, s0), FADE, "-"), ("Posterior", stats.norm.pdf(grid, mean, sd), ORANGE, "-"),
                  ("Data alone", stats.norm.pdf(grid, b.estimate, se), BLUE, (0, (3, 2.2)))]
        for name, density, color, style in curves:
            ax.plot(grid, density, color=color, lw=2, ls=style, label=name)
        ax.fill_between(grid, stats.norm.pdf(grid, mean, sd), color=ORANGE, alpha=0.1, lw=0)
        ax.axvline(0, color=AXIS, lw=1, zorder=0)
        ax.set_title(title, fontsize=8.5, loc="left", color=INK)
        ax.set_yticks([])
        ax.set_xlabel("Elasticity of Oct–Dec payment counts to rice output")
        low, high = stats.norm.ppf([0.025, 0.975], mean, sd)
        ax.text(0.98, 0.95, f"posterior 95%:\n{signed(low, 3)} to {signed(high, 3)}", transform=ax.transAxes, ha="right",
                va="top", fontsize=7.5, color=MUTED, linespacing=1.15)
        ax.set_xlim(-0.2, 0.2)
        ax.set_xticks([-0.2, -0.1, 0, 0.1, 0.2])
        ax.set_ylim(0, 1.12 * max(density.max() for _, density, _, _ in curves[1:]))
    axes[0].legend(frameon=False, fontsize=7.5, loc="upper left", handlelength=1.4)
    fig.savefig(FIGURES / "prior_posterior.png")
    plt.close(fig)


def signed(x, digits=2):
    return f"{x:+.{digits}f}".replace("-", "−")


def network():
    """The note's network with the fitted estimate and 95% interval on every arrow."""
    rain = read("rain_to_rice.csv")
    a = rain[rain.model.eq("chirps_v3|2018-2023|jjas|linear") & rain.outcome.eq("log_rice_mt")].iloc[0]
    b = read("rice_to_payments.csv").set_index("model").loc["q4 count"]
    wages = read("income_and_wages.csv").set_index("model")
    d, e = wages.loc["rice to wage"], wages.loc["wage to payments"]
    route = read("chain_with_wages.csv")
    route = route[route.specification.eq("jjas_z -> log_rice_mt -> log_wage_men_q4 -> log_count_q4")].set_index("path")
    through = route.loc["via_rice_and_mediator"]
    nodes = ["Monsoon rain\nJune–September", "Kharif rice\noutput", "Farm wages\nOctober–December",
             "PhonePe count\nOctober–December"]
    labels = [
        f"{signed(pct(a.estimate), 1)}% rice per SD of rain\n({signed(pct(a.ci_low), 1)} to {signed(pct(a.ci_high), 1)}), p = {pvalue(a.p_cluster)}",
        f"elasticity {signed(d.estimate)}\n({signed(d.ci_low)} to {signed(d.ci_high)}), p = {pvalue(d.p_cluster)}",
        f"elasticity {signed(e.estimate)}\n({signed(e.ci_low)} to {signed(e.ci_high)}), p = {pvalue(e.p_cluster)}",
    ]
    fig, ax = plt.subplots(figsize=(7.1, 1.95))
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    box_w, box_h, y = 0.185, 0.24, 0.47
    centres = np.linspace(box_w / 2 + 0.005, 1 - box_w / 2 - 0.005, len(nodes))
    for x, label in zip(centres, nodes):
        ax.add_patch(FancyBboxPatch((x - box_w / 2, y - box_h / 2), box_w, box_h, boxstyle="round,pad=0,rounding_size=0.03",
                                    fc="#eef5fd", ec=BLUE, lw=1.2))
        ax.text(x, y, label, ha="center", va="center", fontsize=8, fontweight="bold", linespacing=1.25)
    for i, label in enumerate(labels):
        x0, x1 = centres[i] + box_w / 2, centres[i + 1] - box_w / 2
        ax.add_patch(FancyArrowPatch((x0 + 0.004, y), (x1 - 0.004, y), arrowstyle="-|>", mutation_scale=10, color=MUTED, lw=1.2))
        ax.text((x0 + x1) / 2, y - box_h / 2 - 0.05, label, ha="center", va="top", fontsize=7.4, linespacing=1.3)
    # The note's own comparison skips the wage node.
    ax.add_patch(FancyArrowPatch((centres[1], y + box_h / 2 + 0.01), (centres[3], y + box_h / 2 + 0.01),
                                 connectionstyle="arc3,rad=-0.22", arrowstyle="-|>", mutation_scale=10, color=MUTED, lw=1.2))
    ax.text((centres[1] + centres[3]) / 2, 0.955,
            f"rice to payments, the note's comparison: elasticity {signed(b.estimate, 3)} "
            f"({signed(b.ci_low)} to {signed(b.ci_high)}), p = {pvalue(b.p_cluster)}",
            ha="center", va="top", fontsize=7.4)
    ax.text(0.5, 0.02,
            f"Whole route, rain → rice → wages → payments: {signed(100 * through.estimate, 2)}% payments per SD of rain "
            f"({signed(100 * through.boot_low, 2)}% to {signed(100 * through.boot_high, 2)}%)",
            ha="center", va="bottom", fontsize=7.6, fontweight="bold")
    fig.savefig(FIGURES / "network.png")
    plt.close(fig)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    network()
    rain_to_rice()
    rice_to_payments()
    prior_posterior()


if __name__ == "__main__":
    main()
