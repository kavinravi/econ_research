"""Figures for the national rainfall and payments write-up."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from bihar_figures import AQUA, AXIS, BLUE, ORANGE, forest, pvalue
from india_rain import OUT
from india_verdict import CLAIM, pick, read, verdict

FIGURES = OUT / "figures"


def signed(x):
    text = f"{x:+.1f}"
    return "0.0" if text in ("+0.0", "-0.0") else text.replace("-", "−")


def interval(row):
    return f"{signed(row.estimate_pct)} ({signed(row.ci_low)} to {signed(row.ci_high)})"


def payments():
    """Every headline payment effect, with the size the slide deck claimed for a dry spell."""
    h, v = verdict()
    labels = {
        "monsoon 1 SD wetter, next 12 months": "Monsoon, each SD wetter (straight line)",
        "monsoon 1 SD drier than normal, next 12 months": "Monsoon 1 SD drier than normal",
        "monsoon 1 SD wetter than normal, next 12 months": "Monsoon 1 SD wetter than normal",
        "deficient monsoon, next 12 months": "Deficient monsoon (20% short or worse)",
        "excess monsoon, next 12 months": "Excess monsoon (20% over or more)",
        "most rural third: monsoon 1 SD wetter, next 12 months": "Most rural third: each SD wetter",
        "quarter 1 SD drier than normal, same quarter": "Same quarter: 1 SD drier than normal",
        "quarter 1 SD wetter than normal, same quarter": "Same quarter: 1 SD wetter than normal",
    }
    rows = []
    for _, r in h.iterrows():
        rows.append({"label": labels[r.estimate], "x": r.estimate_pct, "low": r.ci_low, "high": r.ci_high,
                     "text": interval(r), "p": pvalue(r.p_placebo)})
    fig, ax = plt.subplots(figsize=(7.1, 3.25))
    fig.subplots_adjust(left=0.35, right=0.69, top=0.83, bottom=0.15)
    forest(ax, rows, "Change in PhonePe transactions, percent (95% placebo interval)",
           [("estimate (95% interval)", "text"), ("p, placebo\nmonsoons", "p")], column_gap=0.62)
    n = len(rows)
    for i, r in enumerate(rows):  # the claim applies to the two "drier" rows
        if "drier" in r["label"]:
            y = n - 1 - i + 0.3
            ax.plot([CLAIM[0] - 1, CLAIM[0] + 1], [y, y], color=ORANGE, lw=2, solid_capstyle="round", zorder=2)
            ax.plot(CLAIM[0], y, "D", ms=4.5, mfc=ORANGE, mec="white", mew=1, zorder=3)
    y = n - 1 - 1 - 0.3
    ax.plot([v.benchmark_dry_low, v.benchmark_dry_high], [y, y], color=AQUA, lw=2, solid_capstyle="round", zorder=2)
    ax.plot(v.benchmark_dry_pct, y, "s", ms=4.5, mfc=AQUA, mec="white", mew=1, zorder=3)
    ax.set_xlim(-4.6, 2.6)
    ax.axhline(1.5, color=AXIS, lw=0.6, ls=(0, (2, 2)))
    handles = [
        plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="District estimate, 788 districts"),
        plt.Line2D([], [], marker="D", ms=4.5, mfc=ORANGE, mec="white", color=ORANGE, lw=2, label="Slide-deck claim for a dry spell"),
        plt.Line2D([], [], marker="s", ms=4.5, mfc=AQUA, mec="white", color=AQUA, lw=2, label="What lost farm income alone predicts"),
    ]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=3, frameon=False,
               fontsize=7.5, handletextpad=0.4, columnspacing=1.2)
    fig.savefig(FIGURES / "payments.png")
    plt.close(fig)


def chain():
    """What a monsoon one SD drier than normal does at each step from fields to payments."""
    crops, works = read("mechanism_crops.csv"), read("mechanism_public_works.csv")
    wages, lights = read("mechanism_farm_wages.csv"), read("mechanism_night_lights.csv")
    h, _ = verdict()
    pay = pick(h, estimate="monsoon 1 SD drier than normal, next 12 months")
    steps = [
        ("Kharif crop output", pick(crops, test="rain -> kharif output", term="1 SD drier"), BLUE),
        ("Kharif yield per hectare", pick(crops, test="rain -> kharif yield", term="1 SD drier"), BLUE),
        ("Kharif area sown", pick(crops, test="rain -> kharif area", term="1 SD drier"), BLUE),
        ("Public-works persondays", pick(works, test="rain -> public-works persondays", term="1 SD drier"), BLUE),
        ("Farm wage, October–December", pick(wages, test="rain -> farm wage, October-December", term="1 SD drier"), BLUE),
        ("Night lights, same year", pick(lights, test="rain -> night lights, same calendar year", term="1 SD drier"), BLUE),
        ("PhonePe transactions, next 12 months", pay, ORANGE),
    ]
    rows = [{"label": label, "x": r.estimate_pct, "low": r.ci_low, "high": r.ci_high, "color": color,
             "text": interval(r), "p": pvalue(r.p_placebo)} for label, r, color in steps]
    fig, ax = plt.subplots(figsize=(7.1, 2.95))
    fig.subplots_adjust(left=0.33, right=0.67, top=0.82, bottom=0.17)
    forest(ax, rows, "Change when the monsoon is 1 SD drier than normal, percent (95% placebo interval)",
           [("estimate (95% interval)", "text"), ("p, placebo\nmonsoons", "p")], column_gap=0.62)
    handles = [
        plt.Line2D([], [], marker="o", ms=6.5, mfc=BLUE, mec="white", color=BLUE, lw=2, label="Steps between rain and payments"),
        plt.Line2D([], [], marker="o", ms=6.5, mfc=ORANGE, mec="white", color=ORANGE, lw=2, label="Payments"),
    ]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.005, 1.0), ncol=2, frameon=False,
               fontsize=7.5, handletextpad=0.4, columnspacing=1.2)
    fig.savefig(FIGURES / "chain.png")
    plt.close(fig)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    payments()
    chain()


if __name__ == "__main__":
    main()
