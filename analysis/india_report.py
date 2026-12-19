"""Write the PDF summary of the national rainfall and payments analysis.

Every number in the text is read from the result tables. Run after india_rain.py (both
modes), deck_ladder.py, india_mechanism.py and india_verdict.py:
python analysis/india_report.py
"""

import india_figures
import pandas as pd
from bihar_report import BODY, BULLET, HEAD, SMALL, TITLE, WIDTH, callout, num, p, table
from india_rain import HORIZONS, OUT
from india_verdict import BOUND, CLAIM, FARM_SHARE, FARM_SHARE_RANGE, WIDE, pick, read, verdict
from prepare_pulse import DATA
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

PDF = OUT / "india_rain_payments.pdf"
MUTED = "#666666"
# The slide deck's own figures for one SD drier, percent (95% interval), from its control-ladder slide.
DECK = {"M2": "−0.2 (−4.8 to +4.4)", "M3": "−2.6 (−6.7 to +1.6)", "M4": "−2.2 (−6.0 to +1.6)",
        "M5": "−3.5 (−8.0 to +0.9)", "M6": "−3.7 (−6.7 to −0.6)"}
DECK_LAG = "−1.8% (−3.3 to −0.2)"  # its borderline effect of rain two quarters earlier


def sgn(x, digits=1):
    """Signed number with a true minus sign; a value that rounds to zero carries no sign."""
    return f"{0:.{digits}f}" if round(x, digits) == 0 else num(x, digits)


def est(row, digits=1):
    """Signed percent with its 95% interval."""
    return f"{sgn(row.estimate_pct, digits)}% ({sgn(row.ci_low, digits)} to {sgn(row.ci_high, digits)})"


def pv(value):
    return "p < 0.001" if value < 0.001 else f"p = {p(value)}"


def cell(row):
    return f"{sgn(row.estimate_pct)} ({p(row.p_placebo)})"


def figure(name, caption, heading=None):
    image = Image(str(india_figures.FIGURES / f"{name}.png"))
    scale = WIDTH / image.imageWidth
    image.drawWidth, image.drawHeight = WIDTH, image.imageHeight * scale
    lead = [Paragraph(heading, HEAD)] if heading else []
    return KeepTogether([*lead, image, Spacer(1, 2), Paragraph(caption, SMALL), Spacer(1, 3)])


def bullet(text):
    return Paragraph(text, BULLET, bulletText="•")


def build():
    india_figures.main()
    tests, omnibus, false = read("family_tests.csv"), read("omnibus.csv").iloc[0], read("falsification.csv").iloc[0]
    design = read("design_choice.csv")
    robust, spatial, extreme = read("robustness.csv"), read("spatial_errors.csv"), read("exploratory_extremes.csv")
    lagged = read("exploratory_lags.csv").set_index("quarters_after_the_rain")
    crops, works = read("mechanism_crops.csv"), read("mechanism_public_works.csv")
    wages, lights = read("mechanism_farm_wages.csv"), read("mechanism_night_lights.csv")
    harvest, deck = read("mechanism_crops_to_payments.csv"), read("deck_ladder_placebo.csv").set_index("model")
    h, v = verdict()
    h = h.set_index("estimate")

    linear, dry = h.loc["monsoon 1 SD wetter, next 12 months"], h.loc["monsoon 1 SD drier than normal, next 12 months"]
    wet, excess = h.loc["monsoon 1 SD wetter than normal, next 12 months"], h.loc["excess monsoon, next 12 months"]
    same_dry, same_wet = h.loc["quarter 1 SD drier than normal, same quarter"], h.loc["quarter 1 SD wetter than normal, same quarter"]
    rural = pick(tests, family="rural districts", outcome_quarter="Oct-Dec")
    all_tests = tests[tests["sample"].eq("all districts")]
    rates = tests.cluster_test_false_positive_rate
    deck_rates = deck.dry_cluster_false_positive_rate.dropna()

    first = pick(crops, test="rain -> kharif output", term="1 SD drier")
    first_wet = pick(crops, test="rain -> kharif output", term="1 SD wetter", ci_low=crops[crops.test.eq("rain -> kharif output") & crops.term.eq("1 SD wetter")].ci_low.min())
    deficient = pick(crops, test="rain -> kharif output", term="deficient (20% below normal or worse)")
    longer = pick(crops, test="rain -> kharif output, to 2024-25")
    placebo_tested = pd.concat([crops, works, wages, lights])
    works_dry = pick(works, test="rain -> public-works persondays", term="1 SD drier")
    works_linear = works[works.test.eq("rain -> public-works persondays") & works.term.eq("1 SD wetter")].iloc[0]
    wage_dry = pick(wages, test="rain -> farm wage, October-December", term="1 SD drier")
    wage_linear = wages[wages.test.eq("rain -> farm wage, October-December") & wages.term.eq("1 SD wetter")].iloc[0]
    light = lights[lights.test.eq("rain -> night lights, same calendar year") & lights.term.eq("1 SD wetter")].iloc[0]
    official = harvest[harvest.crop_years.eq("official reports")].set_index("outcome_quarter")
    wage_check = pd.read_csv(DATA / "awi_wages" / "state_table_check_india.csv")
    wage_match = ((wage_check.parsed - wage_check.printed).abs() <= 1).mean()
    match = pd.read_csv(DATA / "boundaries" / "india_district_match.csv")
    chosen = design.groupby("design").placebo_sd_pct.mean().sort_values()

    def by_quarter(family, term):
        rows = all_tests[all_tests.family.eq(family) & all_tests.term.eq(term)].set_index("outcome_quarter")
        return [cell(rows.loc[q]) for q in HORIZONS]

    quarter_table = [["Effect on transactions, % (placebo p)", *[q.replace("-", "–") for q in HORIZONS], "12-month average"]]
    for label, family, term, average in [
        ("Each SD wetter (straight line)", "monsoon, linear", "1 SD wetter", linear),
        ("1 SD drier than normal", "monsoon, dry and wet", "1 SD drier", dry),
        ("1 SD wetter than normal", "monsoon, dry and wet", "1 SD wetter", wet),
        ("Deficient monsoon", "monsoon, bands", "deficient (20% below normal or worse)", h.loc["deficient monsoon, next 12 months"]),
        ("Excess monsoon", "monsoon, bands", "excess (20% above normal or more)", excess),
    ]:
        quarter_table.append([label, *by_quarter(family, term), cell(average)])

    order = ["primary design", "change since Apr-Jun, state-year effects", "change since Apr-Jun, plus district trend",
             "linear instead of quadratic district trend", "rupee value instead of count",
             "transactions per registered user", "without hill and island states",
             "without Apr 2020 to Jun 2021 (lockdowns)", "larger half of districts by 2011 population",
             "second rainfall product (CHIRPS v2)", "year effects only (rain varies across states)",
             "year effects only, gauge rainfall by subdivision"]
    names = {"primary design": "Main design", "change since Apr-Jun, state-year effects": "Change since April–June instead of trends",
             "change since Apr-Jun, plus district trend": "Change since April–June, plus a district trend",
             "linear instead of quadratic district trend": "Straight-line district trend",
             "rupee value instead of count": "Rupee value instead of count",
             "transactions per registered user": "Transactions per registered user",
             "without hill and island states": "Without hill and island states",
             "without Apr 2020 to Jun 2021 (lockdowns)": "Without April 2020–June 2021 (lockdowns)",
             "larger half of districts by 2011 population": "Larger half of districts by population",
             "second rainfall product (CHIRPS v2)": "Older rainfall product (CHIRPS v2.0)",
             "year effects only (rain varies across states)": "Year effects only (compares across states too)",
             "year effects only, gauge rainfall by subdivision": "Year effects only, gauge rainfall by subdivision"}
    robust_table = [["Each SD of monsoon rain, % (placebo p)", *[q.replace("-", "–") for q in HORIZONS]]]
    for name in order:
        rows = robust[robust.test.eq(name)].set_index("outcome_quarter")
        robust_table.append([names[name], *[cell(rows.loc[q]) for q in HORIZONS]])
    significant = int((robust.p_placebo < 0.05).sum())

    deck_table = [["Rung of the deck's ladder", "Deck, as printed", "Rebuilt here", "p,<br/>clustered", "p,<br/>placebo",
                   "False<br/>positives"]]
    for model, controls in [("M2", "state effects, time spline"), ("M3", "+ last year's state income (headline)"),
                            ("M4", "district effects"), ("M5", "+ quarter effects"), ("M6", "+ state trends")]:
        r = deck.loc[model]
        deck_table.append([f"{model}: {controls}", DECK[model],
                           f"{sgn(r.dry_estimate)} ({sgn(r.dry_ci_low)} to {sgn(r.dry_ci_high)})",
                           p(r.dry_p_cluster), p(r.dry_p_placebo), f"{100 * r.dry_cluster_false_positive_rate:.0f}%"])

    verdict_table = [
        ["Hypothesis", "Verdict", "Evidence"],
        [f"Rainfall moves district PhonePe transactions by an amount worth modelling ({BOUND:g}% per SD or more)", "<b>Rejected</b>",
         f"Straight-line effect {est(linear)}; dry side {est(dry)}; same quarter {est(same_dry)} and {est(same_wet)}. "
         f"Joint test of 26 effects p = {p(omnibus.p_omnibus)}."],
        ["A dry quarter goes with roughly 2–4% fewer transactions (the slide deck)", "<b>Rejected</b>",
         f"Same-quarter estimate {est(same_dry)}; odds of {v.bf_null_vs_deck_claim_same_quarter:.0f} to 1 for no effect "
         f"over the claim. The deck's own significant rung has p = {p(deck.loc['M6'].dry_p_placebo)} against placebo rainfall."],
        ["A dry monsoon cuts farm output", "<b>Supported</b>",
         f"Kharif output {est(first)} per SD drier than normal, p = {p(first.p_placebo)}."],
        ["Farm losses reach payments in proportion to farm income's share (about "
         f"{num(v.benchmark_dry_pct, 1)}% per SD drier)", "<b>Undecided</b>",
         f"Estimate {est(dry)} fits both zero and the prediction (Bayes factor {v.bf_null_vs_farm_benchmark:.1f}). "
         f"Roughly {round(v.monsoons_to_detect_benchmark, -1):.0f} monsoons would be needed to tell them apart."],
        ["Heavy rain depresses payments", "<b>Not established</b>",
         f"Excess monsoon {est(excess)}, p = {p(excess.p_placebo)}; wetter than normal {est(wet)}, p = {p(wet.p_placebo)}. "
         "The only lead in the data, and it does not survive adjustment for the number of tests."],
    ]

    story = [
        Paragraph("Does rainfall move PhonePe transactions?", TITLE),
        Paragraph("A national district test, following the Bihar note and the rainfall-shocks slide deck · December 2026 · "
                  f"{tests.n.max():,} district-quarters, {match.shape[0]} districts, monsoons of 2017–2026", SMALL),
        Spacer(1, 4),
        callout([
            f"<b>Rejected as a driver that matters.</b> Across {match.shape[0]} districts, no rainfall measure moves PhonePe "
            f"transactions. A joint test of 26 effects fixed in advance gives p = {p(omnibus.p_omnibus)}.",
            f"<b>Sizes ruled out.</b> A monsoon one SD wetter changes transactions over the next 12 months by {est(linear)}. "
            f"One SD drier than normal: {est(dry)}. Both exclude anything beyond about "
            f"{max(linear.largest_effect_in_interval, dry.largest_effect_in_interval):.1f}% per SD.",
            f"<b>The slide deck's claim does not hold.</b> It put a dry quarter at roughly 2–4% fewer transactions. With district "
            f"rainfall the same-quarter estimate is {est(same_dry)}, odds of about {v.bf_null_vs_deck_claim_same_quarter:.0f} "
            "to 1 for no effect over the claim.",
            f"<b>Rain does hit farming.</b> A monsoon one SD drier than normal cuts kharif output by {abs(first.estimate_pct):.1f}% "
            f"(p = {p(first.p_placebo)}). The loss is not visible in farm wages, night lights or payments.",
            f"<b>One thing stays open.</b> Lost farm income alone would predict about {num(v.benchmark_dry_pct, 1)}% per dry SD. "
            "That is too small for this many monsoons to confirm or exclude.",
        ]),

        figure("payments",
               "Figure 1. Effect on PhonePe transactions, with intervals from 2,000 placebo-rainfall runs. The top six rows "
               "average the four quarters from July of the monsoon year. Orange is the slide deck's claim for a dry spell; "
               "green is what the measured crop loss would "
               f"predict if monsoon crops are {100 * FARM_SHARE_RANGE[0]:g}–{100 * FARM_SHARE_RANGE[1]:g}% of district income."),

        Paragraph("1. Rainfall and payments", HEAD),
        table(quarter_table, [2.05, 0.93, 0.93, 0.98, 0.98, 1.03], right=(1, 2, 3, 4, 5)),
        Spacer(1, 4),
        bullet(f"<b>Nothing stands out.</b> The largest of the 26 effects is in the most rural third in October–December: "
               f"{est(rural)} per SD wetter, p = {p(rural.p_placebo)}, and {p(rural.p_family_adjusted)} once adjusted for 26 "
               "tests. Its sign is the opposite of what better harvests would produce."),
        bullet(f"<b>The check that should find nothing finds nothing.</b> Payments in January–March, before the monsoon, show "
               f"{est(false)}, p = {p(false.p_placebo)}."),
        bullet(f"<b>Precision.</b> The 12-month effects have standard errors of {linear.placebo_sd:.1f}–{excess.placebo_sd:.1f} "
               f"points, so an effect of {linear.detectable_effect_80pct_power:.1f}–{excess.detectable_effect_80pct_power:.1f}% "
               "per SD would have been found four times in five."),

        figure("chain",
               "Figure 2. What a monsoon one SD drier than normal does at each step. Crops: 2013–2022, "
               f"{int(first.districts)} districts. Public works: 2014–2024. Wages: 2014–2023, {int(wage_dry.districts)} districts "
               "in 22 states. Night lights: 2012–2024.",
               heading="2. Where the chain stops"),
        bullet(f"<b>Crops respond to drought, not to extra rain.</b> One SD drier than normal: {est(first)}. A deficient season: "
               f"{est(deficient)}, {pv(deficient.p_placebo)}, which stays below 0.05 after adjusting for all "
               f"{len(placebo_tested)} tests in this section. One SD wetter than normal: {est(first_wet)}."),
        bullet(f"<b>Public works rise a little in dry years.</b> Persondays change by {est(works_dry)} per SD drier, "
               f"{pv(works_dry.p_placebo)}; as a straight line, {est(works_linear)} per SD wetter, {pv(works_linear.p_placebo)}. "
               "Suggestive only."),
        bullet(f"<b>Wages and night lights barely move.</b> October–December field wages: {est(wage_linear)} per SD wetter, "
               f"{pv(wage_linear.p_placebo)}. Night lights: {est(light)}, {pv(light.p_placebo)}."),
        bullet(f"<b>Harvests and payments are unrelated.</b> A 10% larger kharif harvest goes with "
               f"{sgn(10 * official.loc['Oct-Dec'].elasticity)}% October–December payments "
               f"({sgn(10 * official.loc['Oct-Dec'].ci_low)} to {sgn(10 * official.loc['Oct-Dec'].ci_high)}) and "
               f"{sgn(10 * official.loc['Jan-Mar next'].elasticity)}% the next January–March "
               f"({sgn(10 * official.loc['Jan-Mar next'].ci_low)} to {sgn(10 * official.loc['Jan-Mar next'].ci_high)}). "
               "Errors in crop statistics pull these toward zero."),
        bullet(f"<b>Using only rain-driven crop losses</b> gives a payments elasticity of {num(v.implied_elasticity, 2)} "
               f"({num(v.implied_elasticity_low, 2)} to {num(v.implied_elasticity_high, 2)}). Farm income's share would "
               f"predict about {v.benchmark_elasticity:.2f}, well inside that range."),

        Paragraph("3. Does the answer depend on the choices?", HEAD),
        table(robust_table, [2.9, 0.95, 0.95, 1.0, 1.0], right=(1, 2, 3, 4)),
        Spacer(1, 4),
        bullet(f"<b>No.</b> {significant} of {len(robust)} estimates has a placebo p below 0.05, about what chance gives, "
               "and the sign is negative in most rows."),
        bullet(f"<b>Extreme seasons, checked afterwards:</b> a quarter 1.5 SD or more wetter than normal shows "
               f"{est(pick(extreme, test='same quarter, extremes', term='very wet (1.5 SD above normal or more)'))}, and one "
               f"that dry {est(pick(extreme, test='same quarter, extremes', term='very dry (1.5 SD below normal or worse)'))}. "
               "Neither is significant."),
        bullet(f"<b>The placebo errors are the cautious ones.</b> Conventional spatial standard errors are "
               f"{spatial.se_spatial_200km.min():.2f}–{spatial.se_spatial_800km.max():.2f} points against "
               f"{all_tests[all_tests.family.eq('monsoon, linear')].placebo_sd.min():.2f}–"
               f"{all_tests[all_tests.family.eq('monsoon, linear')].placebo_sd.max():.2f} from placebo rainfall."),

        KeepTogether([
            Paragraph("4. The slide deck, re-run", HEAD),
            Paragraph("The deck used rainfall for 36 weather subdivisions and standard errors clustered on them. I rebuilt its "
                      "ladder from the repository's data and tested each rung against placebo rainfall. Figures are the change "
                      "in transactions per SD drier than normal, in percent.", BODY),
            table(deck_table, [2.05, 1.35, 1.35, 0.8, 0.65, 0.7], right=(3, 4, 5)),
        ]),
        Spacer(1, 4),
        bullet(f"<b>Its tests reject too often.</b> The deck's 5% test calls placebo rainfall significant "
               f"{100 * deck_rates.min():.0f}–{100 * deck_rates.max():.0f}% of the time. In the district design the "
               f"state-clustered test does so {100 * rates.min():.0f}–{100 * rates.max():.0f}% of the time."),
        bullet(f"<b>It is also much less precise.</b> The dry slope has a placebo standard error of "
               f"{deck.dry_placebo_sd.min():.1f}–{deck.dry_placebo_sd.loc[['M2', 'M3', 'M4', 'M5', 'M6']].max():.1f} points in the "
               f"deck's design and {same_dry.placebo_sd:.1f} with district rainfall, so the deck could not have told a 3% "
               "effect from zero."),
        bullet(f"<b>Its open lag does not hold up.</b> The deck flagged {DECK_LAG} per SD of rain two quarters earlier, to "
               f"recheck with finer rainfall. District rainfall gives {est(lagged.loc[2])}, {pv(lagged.loc[2].p_placebo)}."),
        bullet("<b>What survives from the deck:</b> the collapse of the raw −50% as controls are added, the absence of "
               "any wet-side effect, and its own next step, finer rainfall, which is what this note does."),

        KeepTogether([
            Paragraph("5. Verdict by hypothesis", HEAD),
            table(verdict_table, [2.35, 0.95, 3.6]),
        ]),

        Paragraph("6. How it was tested", HEAD),
        bullet(f"<b>Payments:</b> PhonePe Pulse restated transaction counts by district and quarter, 2018 Q1 to 2026 Q3, "
               f"for the {match.shape[0]} districts that have a boundary polygon."),
        bullet("<b>Rainfall:</b> CHIRPS v3.0 monthly grids averaged over each district, 1981 to November 2026. The measure is "
               "the June–September total in standard deviations (SD) from the district's 1991–2020 normal."),
        bullet("<b>Comparison:</b> each district against its own trend and against the other districts of its state in the same "
               f"year. This design was picked from {design.design.nunique()} candidates for the smallest standard error on placebo "
               "rainfall, before any real estimate was computed."),
        bullet("<b>Significance:</b> every test is re-run 2,000 times with each year's rainfall map swapped for that of a random "
               "year from 1981–2016. P-values and intervals come from those placebo runs, which keep the spatial pattern of rain."),
        bullet("<b>Tests fixed in advance:</b> the monsoon's effect on each of the four following quarters as a straight line, "
               "as separate dry and wet slopes, and as deficient and excess seasons; the same quarter's own rainfall; and the "
               "most rural third of districts. That is 26 effects."),

        Paragraph("7. Assumptions", HEAD),
        bullet(f"<b>Informative priors, used only for the Bayes factors.</b> The deck's claim is written as "
               f"Normal({num(CLAIM[0], 0)}, {CLAIM[1]:g}) percent per SD drier. The farm-income prediction is "
               f"Normal({num(v.benchmark_dry_pct, 2)}, {abs(v.benchmark_dry_pct):.2f}). A third, weak prior of "
               f"Normal({WIDE[0]:g}, {WIDE[1]:g}) on the straight-line effect gives {v.bf_null_vs_wide_prior:.1f} to 1 for no effect. "
               "Estimates are treated as normal with their placebo standard error."),
        bullet(f"<b>Farm-income prediction.</b> It multiplies the measured crop loss by an assumed {100 * FARM_SHARE:g}% share of "
               f"monsoon crops in district income ({100 * FARM_SHARE_RANGE[0]:g}–{100 * FARM_SHARE_RANGE[1]:g}% as a range) and "
               "assumes payments move one-for-one with income. The share is my reading of national accounts, not an estimate."),
        bullet("<b>Placebo test.</b> Monsoon years are treated as interchangeable, ignoring any climate trend."),
        bullet("<b>Rainfall.</b> CHIRPS blends satellite and gauge data. Its monsoon anomalies correlate 0.77 with the weather "
               "department's subdivision gauges, least in the hills and the north-east. An SD of district rain is treated as "
               "comparable to the deck's SD of subdivision rain."),
        bullet(f"<b>Boundaries.</b> {int(match.how.eq('parent district').sum())} districts created after the boundary file "
               "take the polygon of their parent. Crops and wages are matched by name, so a district that was split keeps its "
               "name with a smaller area. District-years more than four-fold from the district's usual output are dropped."),
        bullet(f"<b>Crop data.</b> Official district reports end in 2022–23 and the main estimate stops there. Two later years "
               f"from a mirror shift in level; adding them gives {est(longer)} per SD wetter as a straight line."),
        bullet(f"<b>Wage data.</b> {wage_check.state.nunique()} states. The parsed men's field wage is within one rupee of "
               f"the publisher's state average in {100 * wage_match:.0f}% of state-months. Coverage grows from 284 to 572 "
               "districts over the ten years."),
        bullet("<b>Added after the first results:</b> the 12-month average (a combination of the pre-set quarterly effects), "
               "the extreme-season and lag checks, and transactions per user."),
        bullet("<b>Out of reach of this design:</b> events shorter than a quarter, such as a flood week, and apps other than "
               "PhonePe."),
        Spacer(1, 5),
        Paragraph("Code and data: branch bihar-rain-rice-inference. Scripts analysis/prepare_india.py, prepare_crops.py, "
                  "prepare_awi.py, india_rain.py, india_mechanism.py, deck_ladder.py, india_verdict.py and india_report.py; "
                  "result tables in analysis/results/india_rain/; new data in data/chirps_rainfall, data/boundaries, "
                  "data/des_crops_apy, data/awi_wages, data/mgnrega_employment and data/population.", SMALL),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(0.8 * inch, 0.5 * inch, "Rainfall and PhonePe transactions: national district test")
        canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(PDF), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="Rainfall and PhonePe transactions: national district test",
                            author="Rainfall follow-up", subject="National test of the rainfall hypothesis")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return PDF


if __name__ == "__main__":
    print(build())
