"""Figures for the report on car traffic at toll plazas and visitors as predictors of PhonePe transactions.

Every figure is drawn from the result tables in results/predictors, written by test_fastag_tolls.py
and test_visitors.py. The map also reads the district outlines and the plazas' coordinates. Blue is
the series the report is about; grey is what it is compared with; orange marks the quarter of a
large gathering.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from bihar_figures import AXIS, BLUE, FADE, INK, MUTED, ORANGE, forest
from matplotlib.patches import PathPatch
from matplotlib.path import Path
from predictors import DATA
from predictors_figures import WIDE, pct, per10, read, save, signed
from rural_stall_figures import head

PALE_BLUE, LAND = "#c3daf7", "#ececec"
# Short names for the gatherings in data/mass_gatherings/events.csv, as the charts label them.
EVENTS = {"Kumbh Mela 2019 (Ardh Kumbh)": "Kumbh Mela 2019", "Haridwar Kumbh Mela 2021": "Kumbh Mela 2021", "Maha Kumbh 2025": "Maha Kumbh 2025",
          "Medaram Sammakka Saralamma Jatara 2020": "Medaram Jatara 2020", "Medaram Sammakka Saralamma Jatara 2022": "Medaram Jatara 2022",
          "Medaram Sammakka Saralamma Jatara 2024": "Medaram Jatara 2024", "Medaram Sammakka Saralamma Jatara 2026": "Medaram Jatara 2026",
          "Thamirabarani (Tamiraparani) Maha Pushkaram 2018": "Tamiraparani Pushkaram 2018", "Brahmaputra Pushkaram 2019": "Brahmaputra Pushkaram 2019",
          "Tungabhadra Pushkaralu 2020": "Tungabhadra Pushkaralu 2020", "Pranahita Pushkaralu 2022": "Pranahita Pushkaralu 2022", "Ganga Pushkaralu 2023": "Ganga Pushkaralu 2023",
          "Saraswati Pushkaralu 2025": "Saraswati Pushkaralu 2025", "Ajmer Urs (814th), Dec 2025": "Ajmer Urs, Dec 2025"}
SHOCKS = {"jammu and kashmir": "Attack on tourists at Pahalgam\nJammu and Kashmir, Apr–Jun 2025", "himachal pradesh": "Floods and road closures\nHimachal Pradesh, Jul–Sep 2023",
          "sikkim": "Teesta flood\nSikkim, Oct–Dec 2023", "kerala": "Wayanad landslide\nKerala, Jul–Sep 2024", "uttarakhand": "Joshimath subsidence\nUttarakhand, Jan–Mar 2023"}
CLASSES = {"car_jeep": "Cars and jeeps", "bus_truck": "Buses and two-axle lorries", "axle_4_6": "Four- to six-axle lorries", "lcv": "Light commercial vehicles",
           "axle_3": "Three-axle lorries", "osv": "Oversized vehicles"}


def percent(ax, axis="y", digits=0, sign=True):
    text = lambda v, _: (f"{v:+.{digits}f}%" if sign and v else f"{v:.{digits}f}%").replace("-", "−")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(text)


def tidy(ax, grid="y"):
    ax.grid(axis=grid)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def whisker(ax, x, low, high, mid, color=BLUE, vertical=True):
    """A dot with its 95% interval."""
    if vertical:
        ax.plot([x, x], [low, high], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(x, mid, "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
    else:
        ax.plot([low, high], [x, x], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(mid, x, "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)


def quarters_axis(ax, years, quarters):
    """Quarters along the x axis, labelled with the year at each January-March."""
    ax.set_xticks([i for i, q in enumerate(quarters) if q == 1])
    ax.set_xticklabels([str(y) for y, q in zip(years, quarters) if q == 1])
    ax.set_xlim(-0.8, len(years) - 0.2)


def binned():
    """Growth in transactions against growth in traffic, both relative to the state: cars, and goods vehicles with car traffic held fixed."""
    b = read("fastag_tolls_bins")
    panels = [("cars", "Cars and jeeps", "Each dot is a twentieth of all district-quarters", BLUE),
              ("goods, car traffic held fixed", "Lorries and buses", "The same, with car traffic held fixed", FADE)]
    fig, axes = plt.subplots(1, 2, figsize=(WIDE, 2.95), sharex=True, sharey=True, constrained_layout=True)
    for ax, (key, title, note, color) in zip(axes, panels):
        d = b[b.vehicles.eq(key)]
        slope = d.slope.iloc[0]
        grid = np.linspace(d.traffic_growth_against_state.min(), d.traffic_growth_against_state.max(), 50)
        ax.axhline(0, color=AXIS, lw=1, zorder=1)
        ax.axvline(0, color=AXIS, lw=1, zorder=1)
        ax.plot(pct(grid), pct(slope * grid), color=INK, lw=1.2, zorder=2)
        ax.plot(pct(d.traffic_growth_against_state), pct(d.transaction_growth_against_state), "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
        ax.text(0.97, 0.06, f"{signed(per10(slope), 1)}% transactions\nper 10% more traffic", transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, fontweight="bold", color=INK, linespacing=1.25)
        ax.set_xlabel("Growth in traffic at the district's toll plazas,\nagainst the rest of its state that quarter")
        percent(ax, "x")
        tidy(ax, "both")
        head(ax, title, note)
    axes[0].set_ylabel("Growth in PhonePe transactions,\nagainst the rest of the state")
    percent(axes[0], "y", 1)
    save(fig, "people_binned")


def outline(geometry):
    """A matplotlib path for a shapely polygon or multipolygon."""
    parts = geometry.geoms if geometry.geom_type == "MultiPolygon" else [geometry]
    vertices, codes = [], []
    for part in parts:
        for ring in (part.exterior, *part.interiors):
            xy = np.asarray(ring.coords)[:, :2]
            vertices.append(xy)
            codes += [Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY]
    return Path(np.concatenate(vertices), codes)


def coverage():
    """Where the placed toll plazas are, and what kinds of vehicle pass them."""
    from prepare_district_crosswalk import load  # the district outlines every other table is keyed to

    polygons = load()[0]
    polygons["unit"] = polygons.state + "|" + polygons.district
    covered = set(read("fastag_tolls_areas").unit)
    assert covered <= set(polygons.unit)
    plazas = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])
    classes = read("fastag_tolls_vehicle_classes").set_index("vehicle_class").loc[list(CLASSES)]

    fig, (ax, bar) = plt.subplots(1, 2, figsize=(WIDE, 3.45), gridspec_kw={"width_ratios": [1.12, 1]}, constrained_layout=True)
    for geometry, unit in zip(polygons.geometry, polygons.unit):
        ax.add_patch(PathPatch(outline(geometry), facecolor=PALE_BLUE if unit in covered else LAND, edgecolor="white", lw=0.25, zorder=1))
    ax.plot(plazas.longitude, plazas.latitude, "o", ms=1.7, mfc=BLUE, mec="none", zorder=2)
    ax.set_xlim(67.5, 98)
    ax.set_ylim(6.3, 37.4)
    ax.set_aspect(1 / np.cos(np.radians(22)))
    ax.axis("off")
    for y, marker, size, color, text in ((36.3, "s", 7, PALE_BLUE, f"{len(covered)} district areas in the test"), (34.6, "o", 3.2, BLUE, f"{len(plazas)} toll plazas placed"),
                                         (32.9, "s", 7, LAND, "no placed plaza")):
        ax.plot(81.3, y, marker, ms=size, mfc=color, mec="none")
        ax.text(82.3, y, text, fontsize=7.8, color=INK, va="center")
    y = np.arange(len(classes))[::-1]
    bar.barh(y, 100 * classes.share, height=0.6, color=[BLUE if c == "cars" else FADE for c in classes.counted_as], zorder=2)
    for yi, share in zip(y, classes.share):
        bar.text(100 * share + 1.2, yi, "under 1%" if share < 0.005 else f"{100 * share:.0f}%", va="center", fontsize=8.5, fontweight="bold", color=INK)
    bar.set_yticks(y)
    bar.set_yticklabels([CLASSES[c] for c in classes.index], color=INK)
    bar.set_xlim(0, 78)
    bar.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    bar.set_xlabel(f"Share of FASTag toll transactions,\nJanuary–November {int(classes.year.iloc[0])}")
    tidy(bar, "x")
    head(bar, "What passes the plazas", "Blue: people travelling. Grey: goods traffic")
    save(fig, "people_coverage")


def examples():
    """Two districts quarter by quarter: car traffic and transactions, each against the rest of the state."""
    e = read("fastag_tolls_examples")
    places = [("Prayagraj", "Uttar Pradesh · Maha Kumbh, January–February 2025", {(2025, 1): "Maha Kumbh"}),
              ("Mulugu", "Telangana · Medaram Jatara, February 2024 and 2026", {(2024, 1): "Medaram\nJatara", (2026, 1): "Medaram\nJatara"})]
    rows = [("car_traffic_growth_against_state", "Car traffic at its toll plazas"), ("transaction_growth_against_state", "PhonePe transactions")]
    fig, axes = plt.subplots(2, 2, figsize=(WIDE, 3.9), sharex=True, sharey="row", constrained_layout=True)
    for column, (name, note, events) in enumerate(places):
        d = e[e.name.eq(name)].sort_values(["year", "quarter"]).reset_index(drop=True)
        colors = [ORANGE if (y, q) in events else BLUE for y, q in zip(d.year, d.quarter)]
        for row, (series, label) in enumerate(rows):
            ax = axes[row, column]
            values = pct(d[series])
            ax.bar(range(len(d)), values, width=0.62, color=colors, zorder=2)
            ax.axhline(0, color=AXIS, lw=1, zorder=1)
            for i, (y, q) in enumerate(zip(d.year, d.quarter)):
                if (y, q) in events:
                    ax.text(i, values[i] + (4 if row == 0 else 1.0), f"{signed(values[i], 0)}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=INK)
                    if row == 0:
                        ax.text(i - 0.75, values[i] * 0.62, events[(y, q)], ha="right", va="center", fontsize=7.6, color=MUTED, linespacing=1.15)
            tidy(ax)
            quarters_axis(ax, d.year, d.quarter)
            if row == 0:
                head(ax, name, note)
            if column == 0:
                ax.set_ylabel(f"{label},\ngrowth against the state")
        axes[0, column].set_ylim(-75, 135)
        axes[1, column].set_ylim(-24, 24)
    percent(axes[0, 0])
    percent(axes[1, 0])
    save(fig, "people_examples")


def checks():
    """Cars against goods vehicles under three ways of measuring, and the car estimate under each check."""
    e = read("fastag_tolls_estimates").query("districts == 'all districts with a plaza'")
    c = read("fastag_tolls_checks").set_index("check")
    lenses = [("quarter on quarter", "Quarter on\nquarter"), ("quarter on quarter, own seasonal pattern removed", "Seasonal\npattern\nremoved"), ("year on year", "Year on\nyear")]
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 3.45), gridspec_kw={"width_ratios": [1, 1.38]}, constrained_layout=True)
    for x, (change, _) in enumerate(lenses):
        for offset, vehicles, model, color in ((-0.14, "cars", "beside goods", BLUE), (0.14, "goods", "beside cars", FADE)):
            r = e[e.change.eq(change) & e.vehicles.eq(vehicles) & e.model.eq(model)].iloc[0]
            whisker(left, x + offset, per10(r.ci_low), per10(r.ci_high), per10(r.estimate), color)
    left.axhline(0, color=AXIS, lw=1, zorder=1)
    left.set_xticks(range(len(lenses)))
    left.set_xticklabels([label for _, label in lenses], fontsize=7.8)
    left.set_xlim(-0.55, len(lenses) - 0.45)
    left.set_ylabel("More transactions per 10% more traffic")
    percent(left, "y", 1)
    tidy(left)
    left.text(0.99, 0.985, "● cars and jeeps", transform=left.transAxes, ha="right", va="top", fontsize=8, fontweight="bold", color=BLUE)
    left.text(0.99, 0.915, "● lorries and buses", transform=left.transAxes, ha="right", va="top", fontsize=8, fontweight="bold", color=MUTED)
    head(left, "Cars, not lorries", "Each with the other held fixed")

    labels = [("all quarters", "Every quarter, 2022–2026"), ("through 2025 Q2, before the annual pass", "Before the annual pass\n(to June 2025)"),
              ("without Prayagraj and Mulugu, hosts of the largest gatherings", "Without Prayagraj\nand Mulugu"),
              ("without the 1% highest and lowest growth in transactions", "Without extreme quarters\nfor transactions"),
              ("without the 1% highest and lowest growth in car traffic", "Without extreme quarters\nfor car traffic"),
              ("only plazas placed by the same name in the highway authority's list", "Only plazas placed\nby exact name"), ("beside phones present", "Holding phones present fixed"),
              ("districts with one matched plaza", "Districts with one plaza"), ("districts with two or more matched plazas", "Districts with two or more")]
    rows = []
    for key, label in labels:
        r = c.loc[key]
        rows.append({"label": label, "x": per10(r.estimate), "low": per10(r.ci_low), "high": per10(r.ci_high), "text": f"{signed(per10(r.estimate), 2)}%"})
    apart = c[c.index.str.contains("one state left out")]
    rows.append({"label": "Each state left out in turn\n(range of the estimate)", "x": per10(apart.estimate.mean()), "low": per10(apart.estimate.min()), "high": per10(apart.estimate.max()), "color": FADE,
                 "text": f"{signed(per10(apart.estimate.min()), 2)}% to {signed(per10(apart.estimate.max()), 2)}%"})
    forest(right, rows, "More transactions per 10% more cars")
    right.tick_params(axis="y", labelsize=7.5)
    right.tick_params(length=0)
    percent(right, "x", 1)
    right.set_xlim(0, 1.02)
    for i, row in enumerate(rows):
        right.text(row["high"] + 0.03, len(rows) - 1 - i, row["text"], fontsize=7.6, color=INK, va="center")
    head(right, "Cars under each check", "Seasonal pattern removed throughout")
    save(fig, "people_checks")


def forecast():
    """How much of later quarters a rule fitted on earlier years explains: car traffic by year, and beside the other rules."""
    later = read("fastag_tolls_later_years").query("vehicles == 'cars' and change == 'quarter on quarter'").assign(year=lambda x: x.year.astype(str)).set_index("year")
    b = read("fastag_tolls_beside_the_seasonal_rule").assign(year=lambda x: x.year.astype(str)).query("year == 'pooled'").set_index("rule")
    rules = [("Rural season\n(share rural × calendar quarter)", "rural share x calendar quarter", FADE), ("Car traffic at toll plazas", "car traffic at toll plazas", BLUE),
             ("Rural season and car traffic", "rural share x calendar quarter, and car traffic", BLUE), ("Rural season, two-wheeler sales\nand phone activity", "rural share x calendar quarter, two-wheelers and phones", FADE),
             ("All four together", "all four", BLUE)]
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 2.95), gridspec_kw={"width_ratios": [1, 1.5]}, constrained_layout=True)
    years = ["2024", "2025", "2026"]
    values = [100 * later.loc[y].r2_oos for y in years]
    left.bar(range(3), values, width=0.56, color=BLUE, zorder=2)
    for x, v in enumerate(values):
        left.text(x, v + 0.25, f"{v:.1f}%", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=INK)
    left.set_xticks(range(3))
    left.set_xticklabels(years)
    left.set_ylim(0, 10)
    left.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    left.set_ylabel("Share of that year's growth differences\nbetween districts explained")
    tidy(left)
    head(left, "Car traffic alone, year by year", "Rule fitted on the two years before")

    for y, (label, key, color) in zip(range(len(rules) - 1, -1, -1), rules):
        r = b.loc[key]
        whisker(right, y, 100 * r.r2_low, 100 * r.r2_high, 100 * r.r2_oos, color, vertical=False)
        right.text(100 * r.r2_high + 0.7, y, f"{100 * r.r2_oos:.0f}%", fontsize=8.5, fontweight="bold", color=INK, va="center")
    right.axvline(0, color=AXIS, lw=1, zorder=1)
    right.set_yticks(range(len(rules)))
    right.set_yticklabels([label for label, _, _ in rules][::-1], color=INK, fontsize=7.9)
    right.set_ylim(-0.6, len(rules) - 0.4)
    right.set_xlim(-1, 24)
    right.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    right.set_xlabel("Share of 2024–26 growth differences explained")
    tidy(right, "x")
    head(right, "Beside the rules already found", "Same districts and quarters for every rule")
    save(fig, "people_forecast")


def tourist_bands():
    """The link from phones present to transactions by how visitor-dependent a district is, and what it explains in later years."""
    by = read("visitors_phones_by_dependence").query("change == 'quarter on quarter'").set_index("areas_group")
    later = read("visitors_phones_later_years").query("change == 'quarter on quarter'").assign(year=lambda x: x.year.astype(str)).set_index(["areas_group", "year"])
    bands = [("bottom 80%", "Least visited\nfour fifths"), ("80th to 90th", "80th–90th\npercentile"), ("90th to 95th", "90th–95th\npercentile"), ("top 5%", "Most visited\n5%")]
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 3.0), gridspec_kw={"width_ratios": [1.25, 1]}, constrained_layout=True)
    for x, (key, _) in enumerate(bands):
        r = by.loc[key]
        whisker(left, x, per10(r.ci_low), per10(r.ci_high), per10(r.estimate), BLUE if x else FADE)
        left.text(x + 0.13, per10(r.estimate), f"{signed(per10(r.estimate), 1)}%", fontsize=8.5, fontweight="bold", color=INK, va="center")
    left.axhline(0, color=AXIS, lw=1, zorder=1)
    left.set_xticks(range(len(bands)))
    left.set_xticklabels([f"{label}\n({by.loc[key].median_places_to_stay_per_100k:.1f})" for key, label in bands], fontsize=7.5)
    left.set_xlim(-0.5, len(bands) - 0.35)
    left.set_ylabel("More transactions per 10% more phones")
    percent(left, "y", 0)
    tidy(left)
    head(left, "Tighter where visitors matter more", "In brackets: places to stay per 100,000 residents (median)")

    years = ["2023", "2024", "2025", "2026"]
    for offset, key, color, label in ((-0.19, "top 20%", BLUE, "most visited fifth"), (0.19, "bottom 80%", FADE, "the rest")):
        values = [100 * later.loc[(key, y)].r2_oos for y in years]
        right.bar(np.arange(len(years)) + offset, values, width=0.34, color=color, zorder=2)
        if key == "top 20%":
            for x, v in enumerate(values):
                right.text(x + offset, v + 0.6, f"{v:.0f}%", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=INK)
    right.axhline(0, color=AXIS, lw=1, zorder=1)
    right.set_xticks(range(len(years)))
    right.set_xticklabels(years)
    right.set_ylim(-3, 29)
    right.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    right.set_ylabel("Share of that year's growth\ndifferences explained")
    tidy(right)
    right.text(0.02, 0.97, "■ most visited fifth", transform=right.transAxes, fontsize=7.8, color=BLUE, fontweight="bold", va="top")
    right.text(0.02, 0.89, "■ the rest", transform=right.transAxes, fontsize=7.8, color=MUTED, fontweight="bold", va="top")
    head(right, "As a forecast of later years", "Rule fitted on the two years before")
    save(fig, "people_tourist_bands")


def tourist_examples():
    """Three tourist districts: growth in phones present and in transactions, each against the rest of the state."""
    e = read("visitors_phones_examples")
    places = [("Kullu", "Himachal Pradesh · Manali"), ("Rudraprayag", "Uttarakhand · Kedarnath"), ("The Nilgiris", "Tamil Nadu · Ooty")]
    fig, axes = plt.subplots(1, 3, figsize=(WIDE, 2.3), constrained_layout=True)
    for ax, (name, note) in zip(axes, places):
        d = e[e.name.eq(name)].sort_values(["year", "quarter"]).reset_index(drop=True)
        x = np.arange(len(d))
        ax.axhline(0, color=AXIS, lw=1, zorder=1)
        ax.plot(x, pct(d.phones_growth_against_state), color=FADE, lw=2, zorder=2)
        ax.plot(x, pct(d.transaction_growth_against_state), color=BLUE, lw=2, zorder=3)
        tidy(ax)
        quarters_axis(ax, d.year, d.quarter)
        ax.tick_params(axis="x", labelsize=7.4)
        percent(ax)
        head(ax, name, note)
    axes[0].set_ylabel("Growth on the previous quarter,\nagainst the rest of the state")
    lines = [plt.Line2D([], [], color=BLUE, lw=2), plt.Line2D([], [], color=FADE, lw=2)]
    fig.legend(lines, ["PhonePe transactions", "Phones present (devices that ran a speed test)"], loc="outside lower center", ncols=2, frameon=False, fontsize=8, handlelength=1.6, columnspacing=2.2)
    save(fig, "people_tourist_examples")


def gatherings():
    """Every dated gathering: how far the host district's growth in the event quarter stood above the same quarter of its other years."""
    g = read("visitors_gatherings").sort_values("lift", ascending=False).reset_index(drop=True)
    crowd = g.attendance_per_resident
    fig, ax = plt.subplots(figsize=(WIDE, 4.35), constrained_layout=True)
    n = len(g)
    for i, r in g.iterrows():
        y = n - 1 - i
        color = BLUE if r.attendance_per_resident > 1 else FADE
        ax.plot([0, pct(r.lift)], [y, y], color=color, lw=2, solid_capstyle="round", zorder=2)
        ax.plot(pct(r.lift), y, "o", ms=6.5, mfc=color, mec="white", mew=1.5, zorder=3)
    ax.axvline(0, color=AXIS, lw=1, zorder=1)
    ax.set_yticks(range(n))
    ax.set_yticklabels([f"{EVENTS[r.event]} · {r.district.replace(' district', '').title()}" for r in g.itertuples()][::-1], color=INK, fontsize=7.9)
    ax.set_ylim(-0.7, n - 0.3)
    ax.set_xlim(-19, 26)
    percent(ax, "x")
    ax.set_xlabel("Extra growth in the host district's transactions in the quarter of the gathering")
    tidy(ax, "x")
    axis = ax.get_yaxis_transform()
    ax.text(1.03, n - 0.3, "Reported visitors\nper resident", transform=axis, ha="left", va="bottom", fontsize=7.5, color=MUTED, linespacing=1.15)
    for i, value in enumerate(crowd):
        text = "no figure" if pd.isna(value) else f"{value:.0f}" if value >= 10 else f"{value:.1f}" if value >= 0.05 else "under 0.1"
        ax.text(1.03, n - 1 - i, text, transform=axis, ha="left", va="center", fontsize=8, color=INK if value > 1 else MUTED)
    ax.text(2, 4.5, "● more reported visitors\n    than residents", ha="left", va="center", fontsize=8, fontweight="bold", color=BLUE, linespacing=1.2)
    ax.text(2, 2.9, "● fewer, or no figure", ha="left", va="center", fontsize=8, fontweight="bold", color=MUTED)
    save(fig, "people_gatherings")


def shocks_and_counts():
    """Five shocks that kept tourists away, and counted pilgrims against the host district's transactions."""
    s = read("visitors_shocks").dropna(subset=["state"])
    c = read("visitors_counted_visitors").query("primary and year >= 2023").copy()
    fit = read("visitors_counted_visitors_fit").query("years == '2023 onward'").iloc[0]
    key = [c.site, c.district]
    c["x"] = c.change_in_log_visitors - c.groupby(key).change_in_log_visitors.transform("mean")
    c["y"] = c.change_in_log_transactions_against_state - c.groupby(key).change_in_log_transactions_against_state.transform("mean")
    fig, (left, right) = plt.subplots(1, 2, figsize=(WIDE, 2.85), gridspec_kw={"width_ratios": [1.28, 1]}, constrained_layout=True)
    n = len(s)
    for i, r in enumerate(s.itertuples()):
        y = n - 1 - i
        left.plot([pct(r.surprise_most_dependent_fifth), pct(r.surprise_rest)], [y, y], color=AXIS, lw=2, solid_capstyle="round", zorder=1)
        left.plot(pct(r.surprise_rest), y, "o", ms=6.5, mfc=FADE, mec="white", mew=1.5, zorder=3)
        left.plot(pct(r.surprise_most_dependent_fifth), y, "o", ms=6.5, mfc=BLUE, mec="white", mew=1.5, zorder=4)
    left.axvline(0, color=AXIS, lw=1, zorder=0)
    left.set_yticks(range(n))
    left.set_yticklabels([SHOCKS[state] for state in s.state][::-1], color=INK, fontsize=7.6, linespacing=1.2)
    left.set_ylim(-0.6, n - 0.25)
    left.set_xlim(-22, 12)
    left.set_xticks([-20, -10, 0, 10])
    percent(left, "x")
    left.set_xlabel("Growth in transactions that quarter,\nagainst the district's usual")
    tidy(left, "x")
    left.text(-21.3, n - 0.12, "● most visited fifth of the state", fontsize=7.8, fontweight="bold", color=BLUE, va="center")
    left.text(-21.3, n - 0.47, "● the state's other districts", fontsize=7.8, fontweight="bold", color=MUTED, va="center")
    left.set_ylim(-0.6, n + 0.2)
    head(left, "When visitors stayed away", "Five shocks, listed before estimating")

    grid = np.linspace(c.x.min(), c.x.max(), 20)
    right.axhline(0, color=AXIS, lw=1, zorder=1)
    right.axvline(0, color=AXIS, lw=1, zorder=1)
    right.plot(pct(grid), pct(fit.elasticity * grid), color=INK, lw=1.2, zorder=2)
    right.plot(pct(c.x), pct(c.y), "o", ms=6.5, mfc=BLUE, mec="white", mew=1.5, zorder=3)
    for site, year, dx, dy, ha in (("Kedarnath", 2023, -2.5, 0, "right"), ("Kedarnath", 2024, 2.5, 1.6, "left"), ("Mata Vaishno Devi", 2025, 1.5, -2.6, "left")):
        r = c[c.site.eq(site) & c.year.eq(year)].iloc[0]
        right.text(pct(r.x) + dx, pct(r.y) + dy, f"{site.replace('Mata ', '')} {year}", fontsize=7.4, color=MUTED, va="center", ha=ha)
    percent(right, "x")
    percent(right, "y")
    right.set_xlabel("Change in counted visitors,\nagainst the site's average change")
    right.set_ylabel("Change in the host district's\ntransactions, against the state")
    tidy(right, "both")
    head(right, "When pilgrims are counted", f"{int(fit.site_years)} site-years, 2023 on")
    save(fig, "people_shocks_counts")


def main():
    for draw in (binned, coverage, examples, checks, forecast, tourist_bands, tourist_examples, gatherings, shocks_and_counts):
        draw()


if __name__ == "__main__":
    main()
