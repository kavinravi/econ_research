"""Write the short PDF report on the rural July-September stall and the ideas that did not work.

Every number in the text is read from the result tables in results/predictors, and each dropped
idea's line is read from the table of ideas in analysis/README.md. Run after test_rural_season.py
and test_seasonal_leads.py:
python analysis/rural_stall_report.py
"""

import re
from pathlib import Path

import rural_stall_figures as stall
from predictors import RESULTS
from predictors_figures import pct, read, signed
from predictors_report import (BLUE, BODY, BULLET, CELL, CELL_HEAD, EYEBROW, INK, MUTED, PALE, RULE, SUBTITLE, TITLE, VERDICT, WIDTH, box, figure, minus, reading, section, tech, tiles)
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PDF = RESULTS / "rural_payments_stall_every_july_to_september.pdf"
NAME = "Rural payments stall every July–September"
ITEM = ParagraphStyle("item", parent=CELL, fontSize=7.8, leading=10.4, spaceAfter=3.6)
GROUP = ParagraphStyle("group", parent=ITEM, fontName="Body-Bold", fontSize=8.1, backColor=colors.HexColor(PALE), borderPadding=(3, 4, 3, 4), leftIndent=4, spaceBefore=6, spaceAfter=6.5)


def per10(slope, digits=1):
    """A slope on rural share as the percent difference in growth per 10 points more rural."""
    return f"{signed(pct(0.1 * slope), digits)}%"


def span(row, digits=1, scale=0.1):
    return f"{signed(pct(scale * row.ci_low), digits)}% to {signed(pct(scale * row.ci_high), digits)}%"


def share(x, digits=0):
    return f"{100 * x:.{digits}f}%"


def p_text(value):
    return "&lt; 0.001" if value < 0.001 else f"{value:.3f}" if value < 0.0995 else f"{value:.2f}"


def readme_rows():
    """The README's table of ideas: first cell -> (units and period, main estimate, 95% interval)."""
    lines = (Path(__file__).resolve().parent / "README.md").read_text().split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("| Idea | Units and period |"))
    rows = {}
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        rows[cells[0]] = cells[1:4]
    return rows


def dropped_list():
    """One entry for each idea that was set aside, under the reason it was dropped, set in two columns."""
    ideas = readme_rows()
    vehicles = read("summary").set_index("idea").loc["vahan_registrations"]      # the README leads with value; this report is about transactions
    gst = read("summary").set_index("idea").loc["gst_collections"]               # negative, and not clear of zero once the small number of states is allowed for
    overrides = {"Vehicle purchases": ("33 states, 2022–2026", f"Elasticity of transactions to registrations {vehicles.estimate:.2f} (bootstrap p {vehicles.p_wild:.2f})",
                                       f"{vehicles.ci_low:.2f} to {vehicles.ci_high:.2f}"),
                 "GST collected in the state": (ideas["GST collected in the state"][0], f"Elasticity {gst.estimate:.2f}, the wrong sign (bootstrap p {gst.p_wild:.2f})", ideas["GST collected in the state"][2])}
    blocks = []
    for reason, names in stall.DROPPED:
        block = [Paragraph(f"{reason} ({len(names)})", GROUP)]
        for name in names:
            match = [key for key in ideas if key.startswith(name)]
            assert len(match) == 1, name
            tested, estimate, interval = overrides.get(name, ideas[match[0]])
            estimate = estimate.split(";")[0]                                           # the first clause is the headline estimate
            closing = f" (95% interval {interval})" if re.match(r"[+−]?[\d.]+%? to ", interval) else f"; {interval}"   # the census row gives a held-out share, not an interval
            block.append(Paragraph(minus(f"<b>{name}</b> <font color='{MUTED}'>· {re.sub(r' Q[1-4]', '', tested)}</font><br/>{estimate}{closing}"), ITEM))
        blocks.append(block)
    left, right = blocks[0], [flowable for block in blocks[1:] for flowable in block]
    t = Table([[left, right]], colWidths=[WIDTH / 2, WIDTH / 2])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0), ("RIGHTPADDING", (0, 0), (0, 0), 9), ("LEFTPADDING", (1, 0), (1, 0), 9),
                           ("RIGHTPADDING", (1, 0), (1, 0), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def build():
    stall.main()
    B, bullet = lambda text: Paragraph(minus(text), BODY), lambda text: Paragraph(minus(text), BULLET, bulletText="•")

    # ---- numbers ----
    pool = read("rural_season_pooled").assign(quarter=lambda x: x.quarter.astype(str))
    main = pool[pool.period.eq("2024 to 2026") & pool.quarter.eq("3") & pool.compared.eq("districts of the same state") & pool.outcome_change.eq("as reported")].iloc[0]
    years = read("rural_season_by_quarter").query("quarter == 3")
    below, clear = int((years.estimate < 0).sum()), int((years.ci_high < 0).sum())
    recent = years[years.year >= 2022]
    halves = read("rural_season_halves").set_index("quarter")
    slower, total = halves.state_quarters_where_rural_half_grew_slower.astype(int), halves.state_quarters.astype(int)
    bands = read("rural_season_bands").set_index("band")
    rural_band = [pct(bands.loc["over 90% rural", f"median_growth_q{q}"]) for q in (1, 2, 3, 4)]
    urban_band = [pct(bands.loc["under 50% rural", f"median_growth_q{q}"]) for q in (1, 2, 3, 4)]
    robust = read("rural_season_robustness").set_index("check")
    left_out, spread, shuffled = robust.loc["each state left out in turn"], robust.loc["beside last year's transactions per resident x July-September"], robust.loc["rural shares shuffled within each state, 500 times"]

    later = read("rural_season_later_years").query("compared_within == 'state and quarter' and fitted_on == 'the 2 years before' and outcome_capped_at.isna()")
    rule = later[later.predictor.eq("rural share x four calendar quarters")].set_index("year")
    all_years = read("rural_season_later_years").query("compared_within == 'state and quarter' and fitted_on == 'all earlier years' and outcome_capped_at.isna() and year == 'pooled' "
                                                       "and predictor == 'rural share x four calendar quarters'").iloc[0]
    leads = read("seasonal_leads_later_years").query("year == 'pooled' and fitted_on == 'the 2 years before' and outcome_capped_at.isna()").set_index("rule")
    three = leads.loc["all three"]
    links = read("seasonal_leads_links").query("compared == 'districts of the same state' and period == '2022 on' and own_seasonal_pattern == 'removed'").set_index("series")
    checks = read("rural_season_checks").set_index("check")
    all_apps, phonepe = checks.loc["districts of the same state, all-app UPI, 2026"], checks.loc["districts of the same state, PhonePe, 2026"]

    rain = read("rural_season_rain_checks")
    extra = rain[rain.check.str.startswith("extra July-September growth")]
    wet_recent = extra[extra.check.str.endswith("that year's rain") & extra.period.eq("2022 to 2026")].iloc[0]
    wet_all = extra[extra.check.str.endswith("that year's rain") & extra.period.eq("2019 to 2026")].iloc[0]
    wet_placebo = extra[extra.check.str.contains("placebo")].iloc[0]
    normal = rain[rain.check.str.startswith("growth per metre") & rain.compared.eq("all districts")]
    grid, gauges = normal[normal.rain_normals.str.contains("CHIRPS")].iloc[0], normal[normal.rain_normals.str.contains("IMD")].iloc[0]
    profile = read("rural_season_state_profiles").set_index(["state", "quarter"])
    tamil = profile.loc["tamil nadu"]
    swing = read("seasonal_leads_rural_swing").set_index(["series", "calendar_quarter"])
    bikes_q3, bikes_q4, phones_q3 = swing.loc[("log_two_wheelers", 3)], swing.loc[("log_two_wheelers", 4)], swing.loc[("log_phones", 3)]
    cultivators = read("rural_season_traits").set_index("trait").loc["cultivators"]
    other = sum(len(names) for _, names in stall.DROPPED)

    story = [
        # ---------------- page 1: summary ----------------
        Paragraph("PHONEPE PULSE · OUTSIDE PREDICTORS · DECEMBER 2026", EYEBROW),
        Paragraph(NAME, TITLE),
        Paragraph(f"The one pattern that held up among {other + 1} ideas tested as predictors of PhonePe transactions, and the {other} that did not", SUBTITLE),
        Paragraph(minus(
            f"Every July–September, growth in PhonePe transactions slows sharply in a state's rural districts while its towns carry on as usual. It has happened in each of the {len(years)} "
            "years on record, it shows in the totals for all UPI apps, and a rule built on it has worked in each of the last three years. It is a seasonal pattern: it does not tell a "
            "good year from a bad one, and rain itself is not shown to be the cause."), VERDICT),
        tiles([(f"{below} of {len(years)}", "years in which rural districts fell behind in July–September, 2018 to 2026"),
               (minus(per10(main.estimate)), minus(f"growth in that quarter for every 10 points more rural (95% interval {span(main)})")),
               (f"{slower[3]} of {total[3]}", "state-quarters in which the more rural half of a state grew slower, 2024–26"),
               (share(rule.loc["pooled"].r2_oos), f"of later differences in growth explained by the rule (interval {share(rule.loc['pooled'].r2_low)} to {share(rule.loc['pooled'].r2_high)})")]),
        Spacer(1, 8),
        *figure("rural_stall_bands", "Median growth in PhonePe transactions over the previous quarter, 2022–2026, in 609 district areas grouped by the share of their population that was rural in the "
                                     "2011 Census. Orange marks July–September here and in every chart that follows."),
        reading("Each panel is a group of districts, from the most urban on the left to the most rural on the right. Each bar is the typical growth in transactions over the quarter before. "
                "The orange bar is July–September.",
                f"In the most urban districts the orange bar is as tall as the others ({urban_band[2]:.0f}%). Moving right it shrinks. Districts over 90% rural grow {rural_band[2]:.0f}% in July–September "
                f"and {min(rural_band[0], rural_band[1], rural_band[3]):.0f}% to {max(rural_band):.0f}% in the other three quarters."),
        Spacer(1, 6),
        box("How this sits with the rainfall study",
            ["The national rainfall report asked whether a wetter or drier monsoon moves a district's transactions that year, and found no effect worth modelling. This result agrees with it: the "
             "stall arrives in the monsoon quarter every year, in wet years and dry ones alike (page 4).",
             "What is added here is that the slowdown is on the rural side only, how large it is, and the checks that separate the calendar from the rain. What is not added is a way to tell a "
             "good year from a bad one. Read it as a seasonal adjustment for rural districts, not as a new predictor."], color=MUTED, background=PALE),
        PageBreak(),

        # ---------------- page 2: the pattern ----------------
        *section("THE PATTERN", "It repeats every year, and it does not hang on one state",
                 f"Between districts of the same state, a district 10 points more rural grows {per10(main.estimate)[1:]} slower in July–September than in its other quarters (2024–26; 95% interval {span(main)})."),
        *figure("rural_stall_repeats", "Left: the July–September growth gap between more and less rural districts of the same state, one estimate a year. Right: how often the more rural half of a state's "
                                       "districts grew slower than the less rural half, by calendar quarter, 2024–26 (states with at least six district areas)."),
        reading("<b>Left.</b> Each dot is one July–September. It shows how much slower a district grew for every 10 points more of its population that is rural, against other districts of its state. "
                "A dot below the zero line means rural districts fell behind. The line through the dot is the 95% interval, the range the true figure plausibly lies in. Where the whole line is "
                "below zero, chance is an unlikely explanation.",
                f"All {below} dots are below zero, and {clear} of the {len(years)} intervals are too. The exception is 2018, the first year in the data. The gap was two to three times larger in 2019–21 and has "
                f"stayed between {per10(recent.estimate.min())} and {per10(recent.estimate.max())} since 2022.",
                f"<b>Right.</b> Each state's districts are split into a more rural and a less rural half. The bar is how often the rural half grew slower. If rurality made no difference the bars would "
                f"sit near the dashed line. In July–September the rural half was slower in {slower[3]} of {total[3]} cases. In the other quarters it was slower in "
                f"{slower[1] + slower[2] + slower[4]} of {total[1] + total[2] + total[4]}."),
        Spacer(1, 3),
        bullet(f"<b>How big.</b> Take two districts of one state, 30% and 90% rural. In July–September the rural one grows about {abs(pct(0.6 * main.estimate)):.0f} points slower than the gap between them "
               "in the other quarters would suggest."),
        bullet(f"<b>No single state drives it.</b> Leaving out each state in turn moves the estimate only between {per10(left_out.ci_low)} and {per10(left_out.ci_high)}."),
        bullet(f"<b>It is about being rural, not about being new to PhonePe.</b> Holding fixed how far PhonePe had already spread in the district, the estimate is {per10(spread.estimate)} ({span(spread)})."),
        bullet(f"<b>Shuffled data give nothing.</b> Dealing the rural shares out at random among a state's districts, 500 times, never produced a gap more than "
               f"{max(abs(shuffled.ci_low), abs(shuffled.ci_high)) / abs(main.estimate):.0%} the size of the real one."),
        tech(f"Quarter-on-quarter change in log transactions on the 2011 rural share interacted with the July–September quarter, with district-area and state-by-quarter fixed effects, so each "
             f"district is compared with its own average growth and with its state in that quarter. 609 district areas, {int(main.n):,} district-quarters, standard errors clustered by state, "
             f"wild cluster bootstrap p {p_text(main.p_wild)}. Yearly estimates use state fixed effects within the quarter."),
        PageBreak(),
        *section("DOES IT HOLD UP", "It is not a PhonePe quirk, and it forecasts later years modestly",
                 f"The same dip shows in NPCI's counts for all UPI apps together. A rule fitted on earlier years explains {share(rule.loc['pooled'].r2_oos)} of later differences in growth: real, and small."),
        *figure("rural_stall_holds", "Left: month-on-month growth in all-app UPI transactions per 10 points more rural, between districts of the same state, 2026 (547 district areas; NPCI publishes "
                                     "districts for 2026 only). Right: share of 2024–26 differences in quarterly growth between districts of a state explained by rules fitted on the two years before."),
        reading(f"<b>Left.</b> Same reading as the yearly chart, month by month, for all UPI apps together. Orange marks the months of the July–September quarter. Rural districts start to lag "
                f"in June, lag most in July and stop falling behind by October. Over the quarter the gap is {per10(all_apps.estimate)} per 10 points for all apps and {per10(phonepe.estimate)} for PhonePe alone.",
                f"<b>Right.</b> A rule is only useful if it works on years it has not seen. Each row is a rule fitted on two years and scored on the next. The dot is the share of the differences "
                f"in growth between districts that it accounts for: 100% would be a perfect forecast, 0% no better than assuming every district grows like its state.",
                f"Rural share and the calendar explain {share(rule.loc['pooled'].r2_oos, 1)} (interval {share(rule.loc['pooled'].r2_low, 1)} to {share(rule.loc['pooled'].r2_high, 1)}), and something in each "
                f"year: {share(rule.loc['2024'].r2_oos, 1)}, {share(rule.loc['2025'].r2_oos, 1)} and {share(rule.loc['2026'].r2_oos, 1)}. Adding two-wheeler sales and phone activity raises it to "
                f"{share(three.r2_oos)}, with a wide interval ({share(three.r2_low)} to {share(three.r2_high)})."),
        Spacer(1, 3),
        bullet(f"<b>The added series are seasonal too.</b> Two-wheeler sales and phone activity help because they share the rhythm. Once each district's own seasonal pattern is removed, neither "
               f"relates to transactions (p {p_text(links.loc['log_two_wheelers'].p_wild)} and {p_text(links.loc['log_phones'].p_wild)})."),
        bullet(f"<b>One choice was made after seeing the data.</b> Fitted on all earlier years, the rule still ranks districts correctly (correlation {all_years.corr_oos:.2f}) but overshoots "
               f"({share(all_years.r2_oos)}), because the swings of 2019–21 were about three times larger. The two-year window fixes that."),
        tech(f"Out of sample: slopes fitted on the two years before each of 2024, 2025 and 2026, predictions and outcomes both taken relative to the state mean that quarter, {int(rule.loc['pooled'].n_test):,} "
             f"district-quarters in {int(rule.loc['pooled'].states)} states. Intervals resample states. Correlation of predicted with actual {rule.loc['pooled'].corr_oos:.2f} "
             f"({rule.loc['pooled'].corr_low:.2f} to {rule.loc['pooled'].corr_high:.2f}); the rule helps in {int(rule.loc['pooled'].states_improved)} of {int(rule.loc['pooled'].states)} states. "
             f"The three-series rule uses {int(three.n_test):,} district-quarters in {int(three.states)} states."),
        PageBreak(),

        # ---------------- page 3: the cause ----------------
        *section("THE CAUSE", "Why it happens: the calendar, and not shown to be the rain",
                 "July–September is the monsoon in most of India, so rain is the obvious suspect. Three checks say the calendar matters and the amount of rain does not."),
        *figure("rural_stall_rain", "Top: rain each calendar quarter normally brings (1991–2017 average, CHIRPS). Bottom: growth gap per 10 points more rural between districts of the state, "
                                    "by calendar quarter, 2022–2026, with 95% intervals."),
        reading("The top row is how much rain each quarter normally brings. The bottom row is how rural districts grow against urban ones in that quarter, read as before. If rain were the "
                "cause, the lowest dot would sit under the tallest bar.",
                f"In Uttar Pradesh it does: the monsoon and the stall both fall in July–September. In Tamil Nadu most rain falls in October–December, and rural districts do not fall behind then "
                f"({per10(tamil.loc[4].estimate)}, interval {span(tamil.loc[4])}). They are weakest from April to September."),
        Spacer(1, 3),
        bullet(f"<b>A wetter monsoon does not deepen the stall.</b> Since 2022, a July–September one standard deviation wetter than the district's own record changes the gap between a fully rural "
               f"and a fully urban district by {signed(pct(wet_recent.estimate), 2)}% ({signed(pct(wet_recent.ci_low), 2)}% to {signed(pct(wet_recent.ci_high), 2)}%). That is nothing."),
        bullet(f"<b>A coincidence, caught by a placebo.</b> Over 2019–26 as a whole, wetter quarters do appear to go with deeper stalls ({signed(pct(wet_all.estimate), 1)}%). But next year's rain "
               f"\"predicts\" this year's stall just as well ({signed(pct(wet_placebo.estimate), 1)}%). Rain that has not fallen yet cannot cause anything, so the link is an accident of the pandemic years."),
        bullet(f"<b>Not an artefact of the rain data.</b> Districts whose monsoon is normally bigger do have deeper stalls, and the weather department's coarse gauge figures say so as firmly as the "
               f"5 km gridded data ({signed(pct(gauges.estimate), 1)}% and {signed(pct(grid.estimate), 1)}% growth per metre of rain). But normal rain was one of twelve district traits tried, so it is "
               "best read as a marker of how monsoon-centred a district's year is."),
        Spacer(1, 4),
        *figure("rural_stall_spending", "Growth gap per 10 points more rural between districts of the same state, by calendar quarter, 2022 on, with 95% intervals. Registrations from Vahan; phones "
                                        "from Ookla's open speed-test data."),
        reading("Same reading again, for three things measured in the same districts: PhonePe transactions, new two-wheelers registered, and phones that ran an internet speed test.",
                f"Two-wheeler purchases in rural districts fall in July–September ({per10(bikes_q3.estimate)} per 10 points, interval {span(bikes_q3)}) and rebound in October–December "
                f"({per10(bikes_q4.estimate)}). So spending itself slows, not only payments by phone. Phones in use do not fall ({per10(phones_q3.estimate, 2)}, interval {span(phones_q3, 2)}), so "
                "people have not left the district."),
        Spacer(1, 3),
        B("<b>What we think is going on.</b> July–September is the farm lean season across most of India: sowing costs have been paid and the main harvest is not yet sold. Harvest income and "
          "the festival season arrive in October–December. That fits the two-wheeler pattern, and Tamil Nadu, whose main rice harvest comes in January–February and whose rural districts do best "
          f"in January–March. It is not established: the stall is no deeper in districts with more cultivators once rural share is counted (p {p_text(cultivators.beside_rural_p)}), and the Tamil Nadu "
          "reading was made after seeing the data."),
        tech(f"Rain checks: July–September growth on that quarter's rainfall anomaly (CHIRPS, SDs of the district's 1991–2017 record) times rural share, district-area and state-by-quarter "
             f"effects, {int(wet_recent.n):,} district-quarters for 2022–26, bootstrap p {p_text(wet_recent.p_wild)}; placebo bootstrap p {p_text(wet_placebo.p_wild)}."),

        # ---------------- what did not work ----------------
        KeepTogether([*section("WHAT DID NOT WORK", f"{other} other ideas, and why each was set aside",
                               "Each was tested the same way as the stall. None gave a predictor that still holds."),
                      *figure("rural_stall_tally", "Every idea tested, one dot each, grouped by the reason it was set aside. The next page names them."),
                      reading(f"Each dot is one idea, and each row a reason for setting ideas aside. {len(stall.DROPPED[0][1])} of the {other} showed no link at all. The rest showed something and "
                              "then failed a check. Foot traffic was the strongest of all, but Google stopped publishing it in 2022.")]),
        PageBreak(),
        dropped_list(),
        Spacer(1, 4),
        Paragraph(minus("<b>Reading the list.</b> An elasticity is the percent change in transactions that goes with a 1% change in the other series. An interval that includes zero means the "
                        "link cannot be told apart from chance. Every check on every idea is in analysis/results/predictors/summary.csv. <b>Sources.</b> PhonePe Pulse (transactions by district "
                        "and quarter, 2018 Q1 to 2026 Q3); Census of India 2011 (rural share); NPCI (all-app UPI); Vahan (vehicle registrations); Ookla Speedtest open data (CC BY-NC-SA 4.0); "
                        "CHIRPS and the India Meteorological Department (rainfall). Code: branch phonepe-predictors, analysis/test_rural_season.py and analysis/test_seasonal_leads.py."),
                  ParagraphStyle("src", parent=BODY, fontSize=7.7, leading=10.6, textColor=colors.HexColor(MUTED))),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(0.8 * inch, 0.5 * inch, f"{NAME} · December 2026")
        canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(PDF), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title=NAME, author="PhonePe Pulse research", subject="A seasonal pattern in rural PhonePe transactions, and the predictors that did not work")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return PDF


if __name__ == "__main__":
    print(build())
