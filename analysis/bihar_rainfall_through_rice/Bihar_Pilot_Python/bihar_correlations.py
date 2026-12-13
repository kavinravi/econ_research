"""Run with Python 3, pandas, NumPy and Matplotlib. Keep the CSV alongside."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent
D = pd.read_csv(HERE / "bihar_rice_rain_phonepe.csv")
assert len(D) == 228 and not D.duplicated(["district_key", "harvest_year"]).any()
assert D.groupby("district_key").size().eq(6).all()
assert D.groupby("harvest_year").size().eq(38).all()
ink, muted, grid = "#183044", "#465B6B", "#E0E8EC"
teal, ochre = "#007A73", "#A95912"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False,
    "text.color": ink, "axes.labelcolor": ink, "xtick.color": muted, "ytick.color": muted,
    "axes.edgecolor": grid, "font.size": 12, "axes.axisbelow": True,
})

def adjusted(v):
    s = pd.Series(v, index=D.index)
    return (s - s.groupby(D.district_key).transform("mean")
            - s.groupby(D.harvest_year).transform("mean") + s.mean())

def heading(fig, label, title, desc):
    fig.text(.07, .955, label, color=teal, weight="bold", size=11, va="top")
    fig.text(.07, .897, title, size=24, weight="bold", va="top")
    fig.text(.07, .804, desc, color=muted, size=11.5, va="top")

def footer(fig, note):
    fig.text(.07, .062, note, color=muted, size=9.5, va="bottom", linespacing=1.45)

def rainfall():
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    fig.subplots_adjust(left=.13, right=.95, bottom=.225, top=.66)
    heading(fig, "01  /  RAINFALL AND RICE", "The dry-season result depends on the rain window",
            "Bihar Kharif rice production, compared with seasons within ±1 SD of normal rainfall")
    bars = []
    for col, label, color, offset in [
        ("chirps_jun_sep_z", "June–September", teal, -.18),
        ("chirps_jul_sep_z", "July–September", ochre, .18),
    ]:
        z = D[col].to_numpy()
        flags = [(z < -1), (z > 1)]
        X = np.column_stack([adjusted(f.astype(float)) for f in flags])
        coeff = np.linalg.lstsq(X, adjusted(np.log(D.rice_production_tonnes)), rcond=None)[0]
        result = 100 * np.expm1(coeff)
        print(label, "dry/wet counts", [int(f.sum()) for f in flags], "percent", result)
        bars.append(result)
        artists = ax.bar(np.arange(2) + offset, result, width=.29, color=color, label=label)
        labels = [f"{x:+.1f}%\n(n={int(f.sum())})" for x, f in zip(result, flags)]
        ax.bar_label(artists, labels=labels, padding=5, size=11, color=color, weight="bold")
    assert np.allclose(bars, [[-10.4628, 9.41715], [1.20517, 1.47679]], atol=1e-4)
    ax.axhline(0, color=ink, lw=.95)
    ax.set(ylim=(-15.5, 15.5), xlim=(-.6, 1.6),
           yticks=[-10, -5, 0, 5, 10],
           xticks=[0, 1], xticklabels=["Dry  ·  below −1 SD", "Wet  ·  above +1 SD"],
           ylabel="Difference in rice production")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:.0f}%"))
    ax.grid(axis="y", color=grid)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2)
    footer(fig, "District and harvest-year differences removed; n counts district-years. No causal or threshold claim.\n"
                "38 districts, 2018–2023 • Bihar DES Kharif rice and district CHIRPS (1991–2020 baseline)")
    fig.savefig(HERE / "01_rainfall_and_rice.png", dpi=190)
    plt.close(fig)

def payments():
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 6.2))
    fig.subplots_adjust(left=.105, right=.95, bottom=.215, top=.695, wspace=.36)
    heading(fig, "02  /  RICE AND PHONEPE", "The payment correlation fades after adjustment",
            "Same 228 district-years in both panels. PhonePe counts are from October–December.")
    x, y = np.log(D.rice_production_tonnes), np.log(D.phonepe_q4)
    actual = []
    for ax, a, b, title, color in [
        (axs[0], x, y, "Raw comparison", teal),
        (axs[1], adjusted(x), adjusted(y), "District + year adjusted", ochre),
    ]:
        r = np.corrcoef(a, b)[0, 1]
        actual.append(r)
        xx = np.linspace(a.min(), a.max(), 100)
        ax.scatter(a, b, s=23, color=color, alpha=.36, linewidths=0)
        ax.plot(xx, np.polyval(np.polyfit(a, b, 1), xx), color=color, lw=2.5)
        ax.set_title(title, loc="left", weight="bold", pad=13)
        ax.set(xlabel="Log rice production" if ax is axs[0] else "Adjusted log rice production",
               ylabel="Log Q4 PhonePe count" if ax is axs[0] else "Adjusted log Q4 PhonePe count")
        ax.grid(color=grid, alpha=.65)
        ax.text(.025, .975, f"Pearson r = {r:+.3f}", transform=ax.transAxes, va="top",
                size=11, weight="bold", color=color,
                bbox=dict(boxstyle="round,pad=.35", fc="white", ec=grid, alpha=.95))
    print("Raw / adjusted Q4 Pearson r:", actual)
    assert np.allclose(actual, [.3292, -.0450], atol=1e-4)
    footer(fig, "The right panel removes persistent district differences and shared annual changes from both variables.\n"
                "38 districts, 2018–2023 • Bihar DES Kharif rice and district PhonePe counts • Each dot is one district-year")
    fig.savefig(HERE / "02_rice_and_phonepe.png", dpi=190)
    plt.close(fig)

if __name__ == "__main__":
    rainfall()
    payments()
