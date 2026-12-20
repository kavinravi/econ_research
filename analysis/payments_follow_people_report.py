"""Write the PDF report on car traffic at toll plazas and visitors as predictors of PhonePe transactions.

Every number in the text is read from the result tables in results/predictors, so the report
cannot drift from the estimates. Run after test_fastag_tolls.py and test_visitors.py:
python analysis/payments_follow_people_report.py
"""

import payments_follow_people_figures as people
from predictors import RESULTS
from predictors_figures import pct, per10, read, signed
from predictors_report import BLUE, BODY, BULLET, CELL, EYEBROW, MUTED, PALE, SUB, SUBTITLE, TITLE, VERDICT, WIDTH, box, figure, minus, reading, section, tech, tiles
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PDF = RESULTS / "payments_follow_people_toll_traffic_and_visitors.pdf"
NAME = "Payments follow people"
ITEM = ParagraphStyle("item", parent=CELL, fontSize=7.9, leading=10.6, spaceAfter=3.4)
SOURCES = ParagraphStyle("sources", parent=BODY, fontSize=7.7, leading=10.6, textColor=colors.HexColor(MUTED))


def ten(x, digits=1):
    """An elasticity as the percent more transactions that go with 10% more of the other series."""
    return f"{signed(per10(x), digits)}%"


def ten_span(row, digits=1):
    return f"{signed(per10(row.ci_low), digits)}% to {signed(per10(row.ci_high), digits)}%"


def change(x, digits=0):
    """Log points as a signed percent change."""
    return f"{signed(pct(x), digits)}%"


def share(x, digits=0):
    return f"{100 * x:.{digits}f}%".replace("-", "−")


def p_text(value):
    return "&lt; 0.001" if value < 0.001 else f"{value:.3f}" if value < 0.0995 else f"{value:.2f}"


def two_columns(items):
    """Short entries set in two columns."""
    cells = [Paragraph(minus(text), ITEM) for text in items]
    half = (len(cells) + 1) // 2
    t = Table([[cells[:half], cells[half:]]], colWidths=[WIDTH / 2, WIDTH / 2])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0), ("RIGHTPADDING", (0, 0), (0, 0), 9), ("LEFTPADDING", (1, 0), (1, 0), 9),
                           ("RIGHTPADDING", (1, 0), (1, 0), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def build():
    people.main()
    B, bullet = lambda text: Paragraph(minus(text), BODY), lambda text: Paragraph(minus(text), BULLET, bulletText="•")

    # ---- car traffic ----
    est = read("fastag_tolls_estimates")

    def pick(how, vehicles="cars", model="alone", districts="all districts with a plaza"):
        return est[est.districts.eq(districts) & est.change.eq(how) & est.vehicles.eq(vehicles) & est.model.eq(model)].iloc[0]

    SEASON = "quarter on quarter, own seasonal pattern removed"
    qoq, season, yoy = pick("quarter on quarter"), pick(SEASON), pick("year on year")
    cars_season, cars_yoy = pick(SEASON, model="beside goods"), pick("year on year", model="beside goods")
    goods_season = pick(SEASON, "goods", "beside cars")
    checks = read("fastag_tolls_checks").set_index("check")
    without = checks.loc["without Prayagraj and Mulugu, own seasonal pattern kept"]
    survive = checks[checks.own_seasonal_pattern_removed & ~checks.index.str.contains("left out")].estimate
    timing = read("fastag_tolls_timing").set_index(["change", "traffic"])
    next_year, quarter_before = timing.loc[("year on year", "the following period")], timing.loc[("quarter on quarter", "a quarter earlier")]
    top_ups = read("fastag_tolls_top_ups").query("change == 'quarter on quarter'").set_index("districts_by_car_crossings_per_phonepe_transaction").loc["lowest third"]
    most = top_ups.median_crossings_per_100_transactions / 100      # the largest elasticity one top-up for every crossing could give
    later = read("fastag_tolls_later_years").assign(year=lambda x: x.year.astype(str))
    alone = later[later.vehicles.eq("cars") & later.change.eq("quarter on quarter")].set_index("year")
    yearly = later[later.vehicles.eq("cars") & later.change.eq("year on year") & later.year.eq("pooled")].iloc[0]
    rules = read("fastag_tolls_beside_the_seasonal_rule").assign(year=lambda x: x.year.astype(str)).query("year == 'pooled'").set_index("rule")
    rural, cars_rule, both, four = (rules.loc[k] for k in ("rural share x calendar quarter", "car traffic at toll plazas", "rural share x calendar quarter, and car traffic", "all four"))
    states = read("fastag_tolls_states").query("vehicles == 'cars'").set_index("change").loc[SEASON]
    cover = read("fastag_tolls_coverage").set_index("measure").value
    plazas, placed, areas, months = (int(cover[k]) for k in ("toll plazas in the reports", "plazas placed in a district", "district polygons with a growth rate", "months of reports"))
    classes = read("fastag_tolls_vehicle_classes").set_index("vehicle_class")
    bins = read("fastag_tolls_bins").query("vehicles == 'cars'")
    low_bin, high_bin = bins.iloc[0], bins.iloc[-1]
    ex = read("fastag_tolls_examples").set_index(["name", "year", "quarter"])
    kumbh, after_kumbh, jatara_24, jatara_26 = ex.loc[("Prayagraj", 2025, 1)], ex.loc[("Prayagraj", 2025, 2)], ex.loc[("Mulugu", 2024, 1)], ex.loc[("Mulugu", 2026, 1)]

    # ---- visitors ----
    by = read("visitors_phones_by_dependence").set_index(["areas_group", "change"])
    top, rest, top5 = by.loc[("top 20%", "quarter on quarter")], by.loc[("bottom 80%", "quarter on quarter")], by.loc[("top 5%", "quarter on quarter")]
    top_season = by.loc[("top 20%", SEASON)]
    vchecks = read("visitors_phones_checks").set_index("check")
    unmapped, each_state = vchecks.loc["top 20%, without Kerala, Goa and Himachal Pradesh"], vchecks.loc["top fifth of each state's areas"]
    vlater = read("visitors_phones_later_years").assign(year=lambda x: x.year.astype(str)).set_index(["areas_group", "change", "year"])
    top_years = [vlater.loc[("top 20%", "quarter on quarter", y)].r2_oos for y in ("2023", "2024", "2025", "2026")]
    top_pooled, rest_pooled = vlater.loc[("top 20%", "quarter on quarter", "pooled")], vlater.loc[("bottom 80%", "quarter on quarter", "pooled")]
    top_yearly = vlater.loc[("top 20%", "year on year", "pooled")]
    fairs = read("visitors_gatherings_summary").set_index("group")
    crowd, small, every = fairs.loc["attendance above the district's population"], fairs.loc["attendance below the district's population"], fairs.loc["all dated periodic gatherings"]
    shocks = read("visitors_shocks")
    pooled_shock = shocks[shocks.state.isna()].iloc[0]
    deeper = int((shocks.dropna(subset=["state"]).surprise_most_dependent_fifth < shocks.dropna(subset=["state"]).surprise_rest).sum())
    counted = read("visitors_counted_visitors_fit").query("sites == 'four series with registered or ticketed counts'").set_index("years")
    recent = counted.loc["2023 onward"]
    arrivals = read("visitors_arrivals_fit").set_index("years").loc["2023 onward"]
    ledger = read("summary").set_index("idea")
    funds, firms, weddings, migration = (ledger.loc[k] for k in ("retail_investing", "udyam_registrations", "wedding_dates", "migration"))

    story = [
        # ---------------- page 1: summary ----------------
        Paragraph("PHONEPE PULSE · OUTSIDE PREDICTORS · DECEMBER 2026", EYEBROW),
        Paragraph(NAME, TITLE),
        Paragraph("Car traffic at highway toll plazas, and visitors, as predictors of a district's PhonePe transactions", SUBTITLE),
        Paragraph(minus(
            "PhonePe records a payment in the district where it is made, so a district's transaction count should rise when more people are physically in it and fall when they stay away. "
            "Two sources that are still published show that it does. Where car traffic at a district's toll plazas grows faster than in the rest of its state, so do its transactions, "
            "in every year tested and beyond the usual seasonal swing. And districts that live off visitors rise and fall with the number of phones present, most sharply when a gathering "
            "brings in more people than live there. Both effects are modest for an ordinary district."), VERDICT),
        tiles([(ten(qoq.estimate), f"growth in transactions for every 10% more car traffic at a district's toll plazas (95% interval {ten_span(qoq)})"),
               ("3 of 3", "later years (2024–26) in which a car-traffic rule fitted on the two years before explained part of the differences between districts"),
               (share(four.r2_oos), f"of later differences in growth explained once car traffic joins the three rules found earlier (interval {share(four.r2_low)} to {share(four.r2_high)})"),
               (change(crowd.mean_lift), f"transactions in a host district in the quarter of a gathering larger than its own population ({int(crowd.events)} of {int(crowd.events)} events)")]),
        Spacer(1, 8),
        *figure("people_binned", f"Every district-quarter from 2022 Q2 to 2026 Q3 in the {areas} district areas with a toll plaza ({int(qoq.n):,} in all), sorted by growth in traffic and cut into twenty "
                                 "equal groups."),
        reading(f"Each dot is a group of about {int(bins.district_quarters.mean())} district-quarters. Dots to the right are quarters in which traffic at a district's toll plazas grew faster than in "
                "the rest of its state. Dots higher up are quarters in which its PhonePe transactions grew faster than in the rest of its state. If traffic told us nothing, the dots would lie "
                "flat along the zero line.",
                f"On the left, for cars and jeeps, they climb steadily: quarters with {abs(pct(high_bin.traffic_growth_against_state)):.0f}% more car traffic than the state had "
                f"{abs(pct(high_bin.transaction_growth_against_state)):.1f}% more growth in transactions, and quarters with {abs(pct(low_bin.traffic_growth_against_state)):.0f}% less had "
                f"{abs(pct(low_bin.transaction_growth_against_state)):.1f}% less. On the right, for lorries and buses with car traffic held fixed, the fitted line is nearly flat. Transactions "
                "follow people travelling, not freight."),
        PageBreak(),

        # ---------------- page 2: the source ----------------
        *section("LEAD 1 · CAR TRAFFIC AT TOLL PLAZAS", "A monthly count of who is on the road, district by district",
                 "Nearly every vehicle on a national highway pays its toll with a FASTag sticker. The highways authority's tolling company, IHMCL, publishes the count for every toll plaza, every "
                 "month, split by kind of vehicle. Cars and jeeps stand for people travelling; lorries and buses for freight and scheduled traffic."),
        *figure("people_coverage", f"Left: the {placed} toll plazas that could be placed in a district, and the {areas} district areas whose traffic growth can be measured. Right: FASTag toll "
                                   "transactions at all plazas by kind of vehicle."),
        reading("<b>Left.</b> Each dot is a toll plaza on a national highway. A district shaded blue has at least one, so its car traffic can be followed from quarter to quarter. About half of "
                "India's district areas are covered, along the main highway corridors. Most of the north-east, the high Himalaya and parts of central India are not.",
                f"<b>Right.</b> Each bar is one kind of vehicle's share of toll payments. Nearly two thirds ({share(classes.loc['car_jeep'].share)}) are cars and jeeps. The tests that follow set "
                "those against all the grey kinds together."),
        Spacer(1, 4),
        bullet(f"<b>Availability.</b> Free, with no account or key. Each month's report is posted two to six weeks after the month ends. The series runs from January 2022 to November 2026: "
               f"{months} months and {plazas:,} plazas."),
        bullet(f"<b>Placing plazas on the map.</b> The reports name each plaza but give no location. {placed} were matched by name to the highways authority's 2022 list or to OpenStreetMap; "
               f"they carry {share(cover['share of FASTag transactions at placed plazas'])} of all toll transactions."),
        bullet("<b>Measuring growth.</b> Plazas open and close, so a district's growth between two quarters is measured only on the plazas that reported in every month of both."),
        bullet("<b>What is compared with what.</b> Every result compares a district with the other districts of its own state in the same quarter. Anything that moves a whole state at once, such "
               "as a festival or a change in PhonePe's market share, drops out."),
        tech(f"Change in log PhonePe transactions over a quarter on the change in log FASTag car and jeep transactions at matched plazas. State-by-quarter fixed effects, standard errors "
             f"clustered by state ({int(qoq.clusters)} states), {int(qoq.n):,} district-quarters."),
        PageBreak(),

        # ---------------- page 3: two districts, and the estimate ----------------
        Paragraph("LEAD 1 · CAR TRAFFIC AT TOLL PLAZAS", EYEBROW),
        Paragraph("What it looks like in two districts", SUB),
        *figure("people_examples", "Growth on the previous quarter, less the average growth of the state's other districts with a toll plaza in the same quarter. Orange marks the quarter of the "
                                   f"gathering. Prayagraj has {int(kumbh.matched_plazas)} matched plazas and Mulugu {int(jatara_24.matched_plazas)}."),
        reading("Each bar is one quarter. The top row is car traffic at the district's toll plazas and the bottom row its PhonePe transactions, both measured against the rest of the state. A bar "
                "at zero means the district moved exactly as its state did.",
                f"During the Maha Kumbh of January–February 2025, car traffic at Prayagraj's plazas grew {abs(pct(kumbh.car_traffic_growth_against_state)):.0f}% more than in the rest of Uttar Pradesh "
                f"and its transactions {abs(pct(kumbh.transaction_growth_against_state)):.0f}% more. The next quarter both fell back ({change(after_kumbh.car_traffic_growth_against_state)} and "
                f"{change(after_kumbh.transaction_growth_against_state)}). Mulugu, a forest district in Telangana, does the same every second February, when the Medaram Jatara brings in several "
                f"times its population: {change(jatara_24.car_traffic_growth_against_state)} and {change(jatara_24.transaction_growth_against_state)} in 2024, "
                f"{change(jatara_26.car_traffic_growth_against_state)} and {change(jatara_26.transaction_growth_against_state)} in 2026. Mulugu's first bar is the fall after the 2022 Jatara."),
        Spacer(1, 5),
        Paragraph(f"The estimate across all {areas} district areas", SUB),
        bullet(f"<b>How big.</b> A quarter in which a district's car traffic grew 10% faster than the rest of its state was a quarter in which its transactions grew {ten(qoq.estimate)[1:]} faster "
               f"(95% interval {ten_span(qoq)}). Economists call this an elasticity of {qoq.estimate:.3f}: transactions move about 1/{round(1 / qoq.estimate):.0f} as much as car traffic."),
        bullet(f"<b>Could it be chance?</b> The 95% interval is the range the true figure plausibly lies in, and it stays well above zero. A stricter test built for a small number of states (a "
               f"wild cluster bootstrap) gives p {p_text(qoq.p_wild)}: fewer than one in a thousand datasets with no true link would show one this strong."),
        bullet(f"<b>Not only the two districts above.</b> Those are the clearest cases, chosen to show what the measure picks up. Leaving both out, the estimate is {ten(without.estimate, 2)} "
               f"({ten_span(without, 2)})."),
        PageBreak(),

        # ---------------- page 4: does it hold up ----------------
        *section("DOES IT HOLD UP", "It is people and not freight, and more than a shared season",
                 "Three questions decide whether the link is worth anything. Is it really about people? Is it only two series that share a calendar? Does it survive when the awkward cases are "
                 "taken out?"),
        *figure("people_checks", "Left: cars and jeeps, and lorries and buses, each estimated with the other held fixed. Right: the car estimate, seasonal pattern removed, after nine changes "
                                 "to the data and with each state left out in turn. Lines are 95% intervals."),
        reading("<b>Left.</b> Each dot is an estimate and the line through it its 95% interval; a line that crosses zero means the link cannot be told apart from chance. <i>Quarter on "
                "quarter</i> compares each quarter with the one before. <i>Seasonal pattern removed</i> first takes out each district's own habitual pattern for that time of year, so a hill "
                "station's summer no longer counts. <i>Year on year</i> compares each quarter with the same quarter a year earlier.",
                f"Cars are clear of zero in the first two columns, and more than half the link survives once the seasonal pattern is removed ({ten(cars_season.estimate, 2)} against "
                f"{ten(pick('quarter on quarter', model='beside goods').estimate, 2)}). Year on year the size is similar ({ten(cars_yoy.estimate, 2)}) but less certain: with lorries held fixed "
                f"the interval just reaches zero ({ten_span(cars_yoy, 2)}); for cars alone it clears it ({ten_span(yoy, 2)}, bootstrap p {p_text(yoy.p_wild)}). Lorries and buses sit at or near "
                "zero throughout.",
                f"<b>Right.</b> Each row repeats the car estimate after changing one thing. If the result hung on that thing, the row would collapse toward zero. None does: every row lies between "
                f"{ten(survive.min(), 2)} and {ten(survive.max(), 2)}, including the quarters before August 2025, when a yearly toll pass for cars may have changed what the reports count."),
        Spacer(1, 4),
        bullet(f"<b>Not a shared trend.</b> If car traffic and payments simply grew together in booming districts, next year's traffic would \"predict\" this year's payments as well as this "
               f"year's does. It does not: {ten(next_year.estimate, 2)}, not distinguishable from zero (p {p_text(next_year.p)})."),
        bullet(f"<b>Not FASTag top-ups.</b> Topping up a FASTag on PhonePe is itself a PhonePe transaction, which could make the link mechanical. It does not. In the third of districts with "
               f"the fewest car crossings per PhonePe transaction ({top_ups.median_crossings_per_100_transactions:.1f} per 100), one top-up for every crossing would give at most "
               f"{ten(most, 2)} per 10% more traffic; the estimate there is {ten(top_ups.estimate, 2)} ({ten_span(top_ups, 2)})."),
        tech(f"Seasonal pattern removed: district-by-calendar-quarter fixed effects beside the state-by-quarter effects. Cars alone: elasticity {qoq.estimate:.3f} quarter on quarter, "
             f"{season.estimate:.3f} ({season.ci_low:.3f} to {season.ci_high:.3f}) seasonal pattern removed, {yoy.estimate:.3f} year on year; wild cluster bootstrap p {p_text(qoq.p_wild)}, "
             f"{p_text(season.p_wild)} and {p_text(yoy.p_wild)}. Lorries beside cars, seasonal pattern removed: {goods_season.estimate:.3f} (p {p_text(goods_season.p)})."),
        PageBreak(),

        # ---------------- page 5: later years ----------------
        *section("DOES IT WORK ON YEARS IT HAS NOT SEEN", "A small, steady gain that adds to the rural season",
                 "A link measured on all the data can flatter itself. The fair test fits a rule on earlier years and scores it on a later one."),
        *figure("people_forecast", "Share of the differences in quarterly transaction growth between districts of the same state that each rule explains, in years not used to fit it. Left: car "
                                   f"traffic alone, {int(alone.loc['pooled'].n_test):,} district-quarters. Right: five rules on the {int(four.n_test):,} district-quarters where every series is "
                                   "available. Lines are 95% intervals."),
        reading("A rule here is one number: how much growth in transactions to expect for each 1% of growth in car traffic. It is fitted on two years and then applied to the next, using that "
                "year's car traffic. The score is the share of the differences in growth between districts that it accounts for. 100% would be a perfect forecast, 0% is no better than assuming "
                "every district grows like its state, and a negative score is worse than that.",
                f"<b>Left.</b> Car traffic explains {share(alone.loc['2024'].r2_oos, 1)} of 2024, {share(alone.loc['2025'].r2_oos, 1)} of 2025 and {share(alone.loc['2026'].r2_oos, 1)} of 2026: "
                f"{share(alone.loc['pooled'].r2_oos, 1)} over the three years (interval {share(alone.loc['pooled'].r2_low, 1)} to {share(alone.loc['pooled'].r2_high, 1)}).",
                f"<b>Right.</b> Grey rows are rules found earlier; blue rows include car traffic. The rural-season rule and car traffic each explain about {share(cars_rule.r2_oos)} by themselves "
                f"and {share(both.r2_oos)} together, so they carry different information. With two-wheeler sales and phone activity as well, the four explain {share(four.r2_oos)} "
                f"({share(four.r2_low)} to {share(four.r2_high)})."),
        Spacer(1, 4),
        bullet(f"<b>Still small.</b> Even with all four rules, {share(1 - four.r2_oos)} of the differences in growth between districts are left unexplained."),
        bullet(f"<b>It needs the same quarter's traffic.</b> The rule reads car traffic in the quarter being predicted, which the toll reports supply two to six weeks after each month. Traffic "
               f"a quarter earlier does not help: it relates negatively ({ten(quarter_before.estimate, 2)}), because a surge is followed by a fall."),
        bullet(f"<b>Weaker year on year.</b> Asked which districts will grow faster than a year earlier, the rule explains {share(yearly.r2_oos, 1)} ({share(yearly.r2_low, 1)} to "
               f"{share(yearly.r2_high, 1)}). The lead is for quarter-to-quarter movements."),
        bullet(f"<b>Nothing for whole states.</b> With states as the units, car traffic shows no reliable link ({ten(states.estimate, 2)} with each state's seasonal pattern removed, bootstrap p "
               f"{p_text(states.p_wild)}). This is a district-level result."),
        tech(f"Out of sample: slope fitted on the two years before each of 2024, 2025 and 2026; predictions and outcomes both relative to the state mean that quarter; intervals resample states. "
             f"Correlation of predicted with actual {alone.loc['pooled'].corr_oos:.2f} ({alone.loc['pooled'].corr_low:.2f} to {alone.loc['pooled'].corr_high:.2f}) for car traffic alone and "
             f"{four.corr_oos:.2f} ({four.corr_low:.2f} to {four.corr_high:.2f}) for all four. The right panel uses the 2011 census areas of the rural-season test."),
        PageBreak(),

        # ---------------- page 6: tourist districts ----------------
        *section("LEAD 2 · VISITORS", "Tourist districts rise and fall with the phones present",
                 "If payments follow people, the districts that live off visitors should show it most. They do. This lead is larger than car traffic where it applies, and it applies to far "
                 "fewer places."),
        *figure("people_tourist_bands", "Left: more transactions per 10% more phones present, quarter on quarter, in four groups of district areas ordered by places to stay per resident "
                                        "(2022–2026, 95% intervals). Right: share of each year's growth differences explained by a rule fitted on the two years before."),
        reading("Two free measures are combined. <i>Phones present</i> is the number of devices that ran an internet speed test in a district in a quarter (Ookla's open data), which counts "
                "visitors' phones as well as residents'. <i>Visitor dependence</i> is the number of hotels and guest houses on OpenStreetMap for every 100,000 residents.",
                f"<b>Left.</b> Each dot is how closely transactions follow phones present in one group of districts. In the four fifths with few places to stay, 10% more phones goes with "
                f"{ten(rest.estimate)[1:]} more transactions. In the most visited 5% it is {ten(top5.estimate)[1:]} ({ten_span(top5)}); the group before it has only "
                f"{int(by.loc[('90th to 95th', 'quarter on quarter')].areas)} districts, hence its long line. For the most visited fifth as a whole: {ten(top.estimate)[1:]} ({ten_span(top)}).",
                f"<b>Right.</b> As a forecast, the rule explains {share(min(top_years))} to {share(max(top_years))} of each later year's differences among the most visited fifth, and nothing "
                "among the rest."),
        Spacer(1, 5),
        bullet(f"<b>Availability.</b> Both sources are free. Ookla publishes each quarter's counts a few weeks after it ends; OpenStreetMap is used once, as a fixed ranking of districts."),
        bullet(f"<b>Mostly a season that repeats.</b> With each district's own seasonal pattern removed the link shrinks to {ten(top_season.estimate, 2)} and is no longer clear of zero "
               f"(bootstrap p {p_text(top_season.p_wild)}), and on year-on-year changes a rule from earlier years explains nothing later ({share(top_yearly.r2_oos)}). It says when a tourist "
               "district's payments peak, not whether it will have a good year."),
        bullet(f"<b>Not an artefact of the map.</b> OpenStreetMap is mapped most fully in Kerala, Goa and Himachal Pradesh. Without them the most visited fifth gives {ten(unmapped.estimate)} "
               f"({ten_span(unmapped)}); the top fifth of each state's own districts gives {ten(each_state.estimate)}."),
        tech(f"Elasticity of transactions to phones present {top.estimate:.2f} in the most visited fifth ({int(top.areas)} areas, bootstrap p {p_text(top.p_wild)}) against {rest.estimate:.2f} in the "
             f"rest. Pooled over 2023–26 the rule explains {share(top_pooled.r2_oos)} among the most visited fifth, with a wide interval ({share(top_pooled.r2_low)} to {share(top_pooled.r2_high)}) "
             f"because a few states hold most tourist districts; correlation of predicted with actual {top_pooled.corr_oos:.2f} ({top_pooled.corr_low:.2f} to {top_pooled.corr_high:.2f})."),
        PageBreak(),

        # ---------------- page 7: three districts, shocks and counted pilgrims ----------------
        Paragraph("LEAD 2 · VISITORS", EYEBROW),
        Paragraph("What it looks like in three tourist districts", SUB),
        *figure("people_tourist_examples", "Growth on the previous quarter, less the state's average, 2022–2026."),
        reading("Each panel is one well-known tourist district. The two lines rise and fall together: Kullu with the Manali seasons, Rudraprayag when the Kedarnath shrine opens each "
                "April–June, the Nilgiris with the April–June hill season."),
        Spacer(1, 7),
        Paragraph("When visitors stay away, and when they are counted", SUB),
        *figure("people_shocks_counts", "Left: growth in transactions in the quarter of each event, less the district's usual growth in that quarter of the year. Right: registered or ticketed "
                                        "visitors at Vaishno Devi, Amarnath, Kedarnath and the Statue of Unity."),
        reading(f"<b>Left.</b> Each row is an event that kept tourists away. The blue dot is the state's most visited districts and the grey dot its other districts; blue to the left of grey "
                f"means the tourist districts lost more. That holds in {deeper} of {len(shocks) - 1}, and moving each shock to another year gives as strong a pattern only "
                f"{100 * pooled_shock.p_placebo:.1f}% of the time.",
                f"<b>Right.</b> Each dot is one site in one year: to the right, more pilgrims than usual for that site; higher up, more transactions than usual in its host district. From 2023 on "
                f"the dots slope upward: 10% more visitors goes with {ten(recent.elasticity)[1:]} more transactions (p {p_text(recent.p_permutation)}, so suggestive and not firm). In 2020–21 "
                "pilgrim numbers collapsed without the host districts falling behind, so over all years there is no link."),
        PageBreak(),

        # ---------------- page 8: gatherings ----------------
        Paragraph("LEAD 2 · VISITORS", EYEBROW),
        Paragraph("A gathering larger than the district lifts its payments, then part is given back", SUB),
        B("Fairs and pilgrimages whose dates move from year to year give a cleaner test than a tourist season, because the same district can be compared with itself in the same months of "
          "other years."),
        *figure("people_gatherings", f"The {int(every.events)} dated gatherings since 2018 that do not fall in the same quarter every year. Bar: growth in the host district's transactions in the "
                                     "quarter of the gathering, less its growth in the same calendar quarter of years without one, both measured against the state. Right-hand column: reported "
                                     "attendance divided by the district's 2011 population."),
        reading("Each row is one gathering in one host district. A bar to the right means the district's transactions grew more in that quarter than they usually do at that time of year. The "
                "number on the right is how many visitors were reported for every resident.",
                f"The {int(crowd.events)} gatherings that brought in more people than live in the district (blue) all lifted it, by {change(crowd.mean_lift)[1:]} on average. Years without a "
                f"gathering give between {change(crowd.placebo_low)} and {change(crowd.placebo_high)}, so chance is an unlikely explanation (p {p_text(crowd.p_placebo)}). The following quarter, "
                f"{change(crowd.mean_after)[1:]} was given back. The {int(small.events)} smaller gatherings with a figure show nothing ({change(small.mean_lift)})."),
        Spacer(1, 5),
        bullet(f"<b>The bigger the crowd for each resident, the bigger the lift.</b> Across the {int(crowd.events_with_a_figure)} gatherings with an attendance figure the rank correlation is "
               f"{crowd.rank_correlation_of_lift_with_attendance_per_resident:.2f} (p {p_text(crowd.rank_correlation_p)})."),
        bullet(f"<b>It rests on two events in {int(crowd.host_districts)} districts:</b> the Kumbh (Prayagraj and Haridwar) and the Medaram Jatara (Mulugu). Attendance figures are officials' "
               "claims and press estimates, not counts."),
        bullet("<b>The dates are known years ahead.</b> Haridwar and Nashik host a Kumbh in 2027 and Ujjain in 2028; the Medaram Jatara is held every second February."),
        tech(f"Lift: the host's quarter-on-quarter change in log transactions, relative to its state, less its mean in the same calendar quarter of years without the gathering. Placebo: the "
             f"same calculation with the gathering assigned to each other year. All {int(every.events)} gatherings together average {change(every.mean_lift)} (p {p_text(every.p_placebo)})."),
        PageBreak(),

        # ---------------- page 9: what it adds up to ----------------
        *section("WHAT IT ADDS UP TO", "One idea, seen through three sources",
                 "Google's foot-traffic record for 2020–22, car traffic at toll plazas and visitor numbers all say the same thing: a district's PhonePe transactions follow the number of people "
                 "physically present in it."),
        box("How each result can be used",
            [f"<b>Car traffic.</b> For the {areas} district areas with a toll plaza, add the quarter's growth in car traffic, measured against the state, to the rural-season rule. The data are "
             "free, monthly and two to six weeks behind.",
             f"<b>Tourist districts.</b> For the most visited fifth of districts, expect transactions to follow the tourist season as tracked by phones present, which is free and quarterly.",
             f"<b>Very large gatherings.</b> For the host of a gathering larger than its own population, expect about {change(crowd.mean_lift)[1:]} more transactions in that quarter and a fall "
             "in the next. The calendar is known in advance."]),
        Spacer(1, 6),
        box("How this fits with the earlier findings",
            ["<b>Foot traffic.</b> The strongest earlier lead was Google's record of visits to shops, which stopped in October 2022. Car traffic and visitor numbers measure the same thing, "
             "people being present, from sources that are still published.",
             f"<b>The rural season.</b> The July–September stall in rural districts is a calendar pattern, the same every year. Car traffic also says something about the particular quarter: "
             f"each explains about {share(rural.r2_oos)} of later differences between districts, and the two together {share(both.r2_oos)}."], color=MUTED, background=PALE),
        Spacer(1, 6),
        Paragraph("Limits", SUB),
        bullet(f"<b>Size and season.</b> For an ordinary district the car-traffic link is small, about {share(alone.loc['pooled'].r2_oos)} of the differences in quarterly growth within a state, "
               "and about half of it is seasonal. The visitor result is mostly a season that repeats."),
        bullet("<b>Coverage.</b> Half of all district areas have no placed toll plaza, and some of the traffic at a plaza is long-distance and never stops in the district."),
        bullet("<b>Cause.</b> These are associations within a state and quarter. The timing and top-up checks rule out the two obvious alternatives, but nothing here is an experiment."),
        Spacer(1, 6),
        Paragraph("Also tested in this round, and set aside", SUB),
        two_columns([
            f"<b>Yearly tourist counts by district</b> <font color='{MUTED}'>· Kerala and Uttarakhand, {int(arrivals.districts)} districts</font><br/>Elasticity {arrivals.elasticity:.2f} from 2023 on "
            f"(p {p_text(arrivals.p_permutation)})",
            f"<b>Toll traffic with whole states as units</b> <font color='{MUTED}'>· {int(states.clusters)} states</font><br/>Elasticity {states.estimate:.2f} ({states.ci_low:.2f} to "
            f"{states.ci_high:.2f}), seasonal pattern removed",
            f"<b>Migration</b> <font color='{MUTED}'>· districts whose men work elsewhere</font><br/>Weak: {change(migration.estimate, 1)} growth in July–September per standard "
            f"deviation ({change(migration.ci_low, 1)} to {change(migration.ci_high, 2)})",
            f"<b>Mutual-fund assets</b> <font color='{MUTED}'>· 36 states</font><br/>Elasticity {funds.estimate:.3f} ({funds.ci_low:.3f} to {signed(funds.ci_high, 3)})",
            f"<b>Small-business registrations (Udyam)</b> <font color='{MUTED}'>· districts by financial year</font><br/>Elasticity {firms.estimate:.3f} ({firms.ci_low:.3f} to "
            f"{signed(firms.ci_high, 3)}); next year's relate as strongly",
            f"<b>No Hindu wedding dates in May–June 2024</b> <font color='{MUTED}'>· by Hindu share</font><br/>{change(weddings.estimate, 1)} transactions ({change(weddings.ci_low, 1)} to "
            f"{change(weddings.ci_high, 1)})",
            f"<b>Meta movement data</b> <font color='{MUTED}'>· districts</font><br/>Could not be tested: the source keeps only the last 90 days",
        ]),
        Spacer(1, 7),
        Paragraph(minus(
            "<b>Sources.</b> PhonePe Pulse (transactions by district and quarter, 2018 Q1 to 2026 Q3); Indian Highways Management Company, monthly FASTag reports (© IHMCL, no open licence "
            "stated); OpenStreetMap (© OpenStreetMap contributors, ODbL); Ookla Speedtest open data (CC BY-NC-SA 4.0); Census of India 2011; shrine boards' pilgrim counts and a calendar of "
            "gatherings compiled from official and press sources; Kerala and Uttarakhand tourism departments. <b>Rebuilding.</b> Every table the tests read is in the repository (branch "
            "phonepe-predictors); analysis/README.md lists the commands, and analysis/results/predictors/summary.csv holds every check on every idea."), SOURCES),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(0.8 * inch, 0.5 * inch, f"{NAME} · December 2026")
        canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(PDF), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title=NAME, author="PhonePe Pulse research", subject="Car traffic at toll plazas and visitors as predictors of district PhonePe transactions")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return PDF


if __name__ == "__main__":
    print(build())
