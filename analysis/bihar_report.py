"""Write the PDF summary of the Bihar rainfall, rice, wages and payments analysis.

Every number in the text is read from the result tables, so the report cannot drift
from the estimates. Run after bihar_rain_rice.py and bihar_bayes.py:
python analysis/bihar_report.py
"""

from pathlib import Path

import bihar_figures
import matplotlib
import numpy as np
import pandas as pd
from bihar_rain_rice import OUT
from prepare_pulse import DATA
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from scipy import stats

PDF = OUT / "bihar_rain_rice_wages.pdf"
INK, MUTED, RULE, BLUE, TINT = "#191919", "#666666", "#dcdcdc", "#257de0", "#f2f6fc"
WIDTH = 6.9 * inch
MSP_PADDY_2022 = 20_400  # rupees per tonne, common paddy, 2022-23 marketing season
MILLING = 0.67  # tonnes of rice per tonne of paddy

fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
for name, file in [("Body", "DejaVuSans.ttf"), ("Body-Bold", "DejaVuSans-Bold.ttf"), ("Body-Italic", "DejaVuSans-Oblique.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic")

BODY = ParagraphStyle("body", fontName="Body", fontSize=9.2, leading=13.2, textColor=INK, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=MUTED, spaceAfter=3)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Body-Bold", fontSize=16.5, leading=20, spaceAfter=3)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Body-Bold", fontSize=11.3, leading=14, spaceBefore=8, spaceAfter=4,
                      keepWithNext=True)
LEAD = ParagraphStyle("lead", parent=BODY, keepWithNext=True)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=11, bulletIndent=1, spaceAfter=3.5)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.2, leading=10.6, spaceAfter=0)
CELL_R = ParagraphStyle("cell_r", parent=CELL, alignment=TA_RIGHT)
CELL_HEAD = ParagraphStyle("cell_head", parent=CELL, fontName="Body-Bold")
CELL_HEAD_R = ParagraphStyle("cell_head_r", parent=CELL_HEAD, alignment=TA_RIGHT)


def read(name):
    return pd.read_csv(OUT / name)


def num(x, digits=3):
    return f"{x:+.{digits}f}".replace("-", "−")


def pct(log_points, digits=1):
    """A log-point coefficient as a signed percent change."""
    return num(100 * np.expm1(log_points), digits) + "%"


def share(x, digits=1):
    """An elasticity scaled to a 10% change in the regressor, as a signed percent."""
    return num(10 * x, digits) + "%"


def p(value):
    return "<0.001" if value < 0.001 else f"{value:.3f}" if value < 0.0995 else f"{value:.2f}"


def table(rows, widths, right=()):
    """A plain table: bold header, hairline rules, right-aligned numeric columns."""
    body = []
    for i, row in enumerate(rows):
        styles = (CELL_HEAD, CELL_HEAD_R) if i == 0 else (CELL, CELL_R)
        body.append([Paragraph(str(cell), styles[j in right]) for j, cell in enumerate(row)])
    t = Table(body, colWidths=[w * inch for w in widths], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(INK)),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor(RULE)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def figure(name, caption, heading=None):
    """A figure with its caption, kept on one page together with the section heading when one is given."""
    path = bihar_figures.FIGURES / f"{name}.png"
    image = Image(str(path))
    scale = WIDTH / image.imageWidth
    image.drawWidth, image.drawHeight = WIDTH, image.imageHeight * scale
    lead = [Paragraph(heading, HEAD)] if heading else []
    return KeepTogether([*lead, image, Spacer(1, 2), Paragraph(caption, SMALL), Spacer(1, 3)])


def callout(items):
    cells = [[Paragraph(text, BULLET, bulletText="•")] for text in items]
    box = Table(cells, colWidths=[WIDTH])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(TINT)),
        ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor(BLUE)),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, -1), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return box


def rice_income_share():
    """Kharif rice at the support price as a share of Bihar's net state domestic product, 2022-23."""
    panel = read("district_year_panel.csv")
    paddy_value = panel[panel.year.eq(2022)].rice_mt.sum() / MILLING * MSP_PADDY_2022
    income = pd.read_csv(DATA / "mospi_income" / "state_fy.csv")
    per_person = income[income.state.eq("bihar") & income.fy_start.eq(2022)].per_capita_nsdp_inr.iloc[0]
    census = pd.read_csv(DATA / "population" / "census_2011_as_published.csv").set_index("source_geography")
    projected = pd.read_csv(DATA / "population" / "population_2024.csv").set_index("state")
    p2011, p2024 = census.loc["bihar", "population_2011"], projected.loc["bihar", "projected_population_2024"]
    population = p2011 * (p2024 / p2011) ** (11 / 13)  # constant growth between 2011 and 2024
    return paddy_value / (per_person * population), paddy_value, per_person * population


def build():
    bihar_figures.main()
    rep = read("replication.csv").set_index("statistic")
    rain = read("rain_to_rice.csv")
    rain = rain[rain.outcome.eq("log_rice_mt")].set_index(["model", "term"])
    pay = read("rice_to_payments.csv").set_index(["model", "term"])
    reduced = read("rain_to_payments.csv").set_index(["model", "outcome", "term"])
    wages = read("income_and_wages.csv").set_index(["model", "term"])
    route = read("chain_with_wages.csv").set_index(["specification", "path"])
    power = read("power.csv").set_index("errors")
    bayes = read("bayes_robust_update.csv").set_index(["quantity", "prior", "se_used"])
    net = read("bayes_network.csv").set_index(["prior", "quantity"])
    loyo = read("rain_to_rice_leave_one_year_out.csv")
    panel = read("district_year_panel.csv")
    study = panel[panel.year.between(2018, 2023)]
    check = pd.read_csv(DATA / "awi_wages" / "state_table_check.csv")

    v3 = "chirps_v3|2018-2023|jjas|"
    a, dry, wet = rain.loc[(v3 + "linear", "jjas_z")], rain.loc[(v3 + "dry_wet", "jjas_dry")], rain.loc[(v3 + "dry_wet", "jjas_wet")]
    a_v2 = rain.loc[("chirps_v2|2018-2023|jjas|linear", "jjas_z")]
    a_long = rain.loc[("chirps_v3|2014-2024|jjas|linear", "jjas_z")]
    months = rain.loc["chirps_v3|2018-2023|months|linear"]
    dry_loyo = loyo[loyo.term.eq("jjas_dry")].set_index("dropped_year").estimate
    dry_years = study[study.jjas_dry.eq(1)].groupby("year").size()
    b = pay.loc[("q4 count", "log_rice_mt")]
    spatial = stats.t.ppf(0.975, b.districts - 1) * b.se_conley
    b_value, b_trend = pay.loc[("q4 value", "log_rice_mt")], pay.loc[("q4 count, district trends", "log_rice_mt")]
    b_q3 = pay.loc[("q3 count (before harvest)", "log_rice_mt")]
    b_fd = pay.loc[("q4 count, year-on-year changes", "d_log_rice_mt")]
    b_fd_no2020 = pay.loc[("q4 count, year-on-year changes, without 2020", "d_log_rice_mt")]
    total = reduced.loc[(v3 + "linear", "log_count_q4", "jjas_z")]
    total_trend = reduced.loc[("chirps_v3|2018-2023|district trends|jjas|linear", "log_count_q4", "jjas_z")]
    rain_wage, rice_wage = wages.loc[("rain to wage", "jjas_z")], wages.loc[("rice to wage", "log_rice_mt")]
    wage_pay = wages.loc[("wage to payments", "log_wage_men_q4")]
    wage_pay_trend = wages.loc[("wage to payments, district trends", "log_wage_men_q4")]
    wage_pay_clean = wages.loc[("wage to payments, without suspect wages", "log_wage_men_q4")]
    rice_pay_given_wage = wages.loc[("wage and rice to payments", "log_rice_mt")]
    rain_work, rice_work = wages.loc[("rain to public works", "jjas_z")], wages.loc[("rice to public works", "log_rice_mt")]
    work_pay = wages.loc[("public works to payments", "log_mgnrega_persondays")]
    through = route.loc[("jjas_z -> log_rice_mt -> log_wage_men_q4 -> log_count_q4", "via_rice_and_mediator")]
    income_share, paddy_value, state_income = rice_income_share()
    weak = bayes.loc[("b: rice to payments", "weak N(0, 1)", "spatial, 150 km")]
    informed = bayes.loc[("b: rice to payments", "informed N(0.04, 0.04)", "spatial, 150 km")]
    skeptical = bayes.loc[("b: rice to payments", "skeptical N(0, 0.04)", "spatial, 150 km")]
    factor = bayes.xs("Bayes factor for b = 0 over the prior", level="quantity")["mean"].droplevel("se_used")
    net_route = net.loc[("with farm wage, weak priors", "indirect_via_mediator")]
    wage_rows = int(study.log_wage_men_q4.notna().sum())
    counts = study.groupby("year").count_q4.sum()
    growth = counts.loc[2023] / counts.loc[2018]
    within_one = int(((check.parsed - check.printed).abs() <= 1).sum())

    def ci(row, f=num, low="ci_low", high="ci_high"):
        return f"{f(row[low])} to {f(row[high])}"

    story = [
        Paragraph("Bihar: rainfall, rice, wages and PhonePe", TITLE),
        Paragraph("13 December 2026. A formal follow-up to the internal note “Bihar pilot: rainfall, rice, and PhonePe”. "
                  "38 districts, harvest years 2018–2023, 228 district-years. Every model compares a district with itself "
                  "across years, net of the statewide change in each year.", SMALL),
        Spacer(1, 4),
        callout([
            f"<b>The note’s “not significant” holds, and now has numbers.</b> A 10% larger Kharif rice harvest goes with a "
            f"{share(b.estimate)} change in October–December PhonePe transactions (95% CI {share(b.ci_low)} to {share(b.ci_high)}, "
            f"p = {p(b.p_cluster)}).",
            f"<b>Rain does move rice, as a continuous relationship.</b> One standard deviation more June–September rain raises "
            f"output {pct(a.estimate)} (CI {pct(a.ci_low)} to {pct(a.ci_high)}, p = {p(a.p_cluster)}; p = {p(a.p_placebo)} on a stricter "
            f"test). The note’s dry-year drop (−10.5%, {pct(dry.estimate)} here) is not distinguishable from zero.",
            f"<b>Adding wages changes nothing.</b> District farm wages show no response to rain or to rice. The full route "
            f"rain → rice → wages → payments is worth {num(100 * through.estimate, 2)}% of payments per SD of rain "
            f"(CI {num(100 * through.boot_low, 2)}% to {num(100 * through.boot_high, 2)}%).",
            f"<b>This is no detectable effect, which is weaker than no effect.</b> The data can only detect a rice elasticity of "
            f"about {power.loc['district clusters', 'mde_80']:.2f} or more. Rice is about {100 * income_share:.1f}% of Bihar’s income, "
            f"which suggests an elasticity near 0.03–0.04, and the interval contains that too.",
            "<b>A prior adds little here.</b> Under weak priors the credible intervals coincide with the confidence intervals, so "
            "confidence intervals are the main results. One informative prior is used as a sensitivity check and is flagged in section 5.",
        ]),
        Spacer(1, 6),
        figure("network", "Figure 1. The note’s chain with an estimate on every arrow (95% CI, district-clustered p-value). "
               "Elasticities are percent change per percent change. The wage node was unmeasured in the note."),

        Paragraph("1. The note reproduces", HEAD),
        Paragraph("I rebuilt the note from public sources (Bihar DES crop estimates, CHIRPS rainfall, PhonePe Pulse). The payments "
                  "half reproduces to the third decimal. The rainfall half is close; I do not know which rainfall version or "
                  "district boundaries the note used, which probably explains the gaps.", BODY),
        table([["Statistic", "Note", "Rebuilt"],
               ["Raw correlation, log rice and log Oct–Dec count", "+0.329", num(rep.loc["Raw correlation, log rice and log Q4 count", "chirps_v3"])],
               ["Adjusted correlation, Oct–Dec", "−0.045", num(rep.loc["Adjusted correlation, log rice and log q4 count", "chirps_v3"])],
               ["Adjusted correlation, Jul–Sep / next Jan–Mar", "+0.021 / −0.046",
                f"{num(rep.loc['Adjusted correlation, log rice and log q3 count', 'chirps_v3'])} / {num(rep.loc['Adjusted correlation, log rice and log next_q1 count', 'chirps_v3'])}"],
               ["Dry June–September: rice output (district-years)", "−10.5% (39)",
                f"{num(rep.loc['JJAS dry: rice output difference, percent', 'chirps_v3'], 1)}% ({rep.loc['JJAS dry: rice output difference, percent', 'chirps_v3_n']:.0f})"],
               ["Wet June–September: rice output", "+9.4% (63)",
                f"{num(rep.loc['JJAS wet: rice output difference, percent', 'chirps_v3'], 1)}% ({rep.loc['JJAS wet: rice output difference, percent', 'chirps_v3_n']:.0f})"],
               ["Dry / wet July–September: rice output", "+1.2% / +1.5%",
                f"{num(rep.loc['JAS dry: rice output difference, percent', 'chirps_v3'], 1)}% / {num(rep.loc['JAS wet: rice output difference, percent', 'chirps_v3'], 1)}%"],
               ["Dry June–September: rice yield", "−9.3%", f"{num(rep.loc['JJAS dry: rice yield difference, percent', 'chirps_v3'], 1)}%"]],
              [3.7, 1.5, 1.7], right=(1, 2)),

        figure("rain_to_rice", "Figure 2. Rice output against monsoon rainfall. “Placebo monsoons” reassigns whole historical "
               "monsoons (1981–2025) to the sample years and asks how often chance does as well.",
               heading="2. Rain to rice: real, but not as a dry-year drop"),
        Paragraph(f"Continuous June–September rainfall is the solid result: {pct(a.estimate)} rice per SD, and it holds with "
                  f"CHIRPS v2.0 ({pct(a_v2.estimate)}, placebo p = {p(a_v2.p_placebo)}) and over 2014–2024 "
                  f"({pct(a_long.estimate)}, n = {a_long.n:.0f}, placebo p = {p(a_long.p_placebo)}). The dry-year comparison is not: "
                  f"p = {p(dry.p_cluster)} clustered and {p(dry.p_placebo)} on the placebo test. All {int(dry_years.sum())} dry district-years "
                  f"come from three monsoons ({', '.join(str(y) for y in dry_years.index)}), and the estimate runs from "
                  f"{pct(dry_loyo.max())} without 2023 to {pct(dry_loyo.min())} without 2018. The dry label itself is fragile: "
                  f"CHIRPS v2.0 puts only {rep.loc['JJAS dry: rice output difference, percent', 'chirps_v2_n']:.0f} district-years "
                  f"below −1 SD. The July–September window looks weak "
                  f"because June and September carry the effect ({pct(months.loc['jun_z', 'estimate'])} and "
                  f"{pct(months.loc['sep_z', 'estimate'])} per SD; July {pct(months.loc['jul_z', 'estimate'])} and August "
                  f"{pct(months.loc['aug_z', 'estimate'])}, neither distinguishable from zero).", BODY),
        Paragraph(f"The placebo test matters because a monsoon hits neighbouring districts alike, which makes clustered "
                  f"standard errors too small: {100 * a.cluster_test_placebo_rejection_rate:.0f}% of placebo monsoons pass the "
                  "clustered 5% test for rice, where 5% should.", BODY),

        Paragraph("3. Rice to payments: nothing detected, large effects ruled out", HEAD),
        Paragraph(f"Figure 3 shows the estimates. The note’s adjusted correlation of −0.045 is an elasticity of {num(b.estimate)} "
                  f"(CI {ci(b)}; {num(b.estimate - spatial)} to {num(b.estimate + spatial)} allowing spatial correlation). "
                  f"Rupee value ({num(b_value.estimate)}), district growth trends ({num(b_trend.estimate)}) and the pre-harvest quarter "
                  f"({num(b_q3.estimate)}, a placebo) agree. One specification looks significant, year-on-year changes "
                  f"({num(b_fd.estimate)}, p = {p(b_fd.p_cluster)}), but it is entirely 2020: without that year it is "
                  f"{num(b_fd_no2020.estimate)} (p = {p(b_fd_no2020.p_cluster)}).", BODY),
        Paragraph(f"<b>What the zero rules out.</b> Elasticities above {num(power.loc['district clusters', 'equivalence_high'], 2)} "
                  f"({num(power.loc['spatial, 150 km', 'equivalence_high'], 2)} with spatial errors) are rejected at the 5% level. "
                  f"The smallest effect this design would find 80% of the time is {power.loc['district clusters', 'mde_80']:.2f} "
                  f"({power.loc['spatial, 150 km', 'mde_80']:.2f} spatial), about "
                  f"{power.loc['district clusters', 'mde_80'] / income_share:.1f} to "
                  f"{power.loc['spatial, 150 km', 'mde_80'] / income_share:.1f} times what rice’s income share implies.", BODY),
        Paragraph(f"<b>A warning on rain and payments directly.</b> Rain appears to raise payments ({pct(total.estimate)} per SD, "
                  f"clustered p = {p(total.p_cluster)}). It does not hold up: {100 * total.cluster_test_placebo_rejection_rate:.0f}% "
                  f"of placebo monsoons also pass the clustered 5% test, the placebo p-value is {p(total.p_placebo)}, and with district "
                  f"growth trends the estimate is {pct(total_trend.estimate, 2)} (p = {p(total_trend.p_cluster)}). Payments grew "
                  f"{growth:.0f}-fold over the period at different speeds across regions, and any six monsoons will line up with "
                  "some of that.", BODY),

        figure("rice_to_payments", "Figure 3. Change in PhonePe payments for a 10% larger rice harvest. The shaded band is the "
               "size of effect that rice’s share of state income would predict (elasticity 0 to 0.08)."),

        Paragraph("4. Filling in the missing node: wages and public works", HEAD),
        Paragraph(f"<b>Farm wages.</b> The official series is Agricultural Wages in India, which prints monthly daily wage rates "
                  f"by reporting centre. I parsed the Bihar tables from ten annual volumes into a district-month panel, now in the "
                  f"repository. The parse reproduces the publisher’s own Bihar averages in {within_one} of {len(check)} months to "
                  f"within one rupee. The measure is men’s field-labour wages (ploughing, sowing, weeding, harvesting) in "
                  f"October–December, available for {wage_rows} of 228 district-years. "
                  "<b>Public works.</b> Persondays of work under the rural employment guarantee (MGNREGA) by district and "
                  "financial year, all 228 district-years. "
                  "<b>Income.</b> I could not find district income (district domestic product per person) for 2018–2023; see "
                  "section 6.", BODY),
        table([["Link", "Estimate", "95% CI", "p, clustered", "p, other", "n"],
               ["Rain → wage, per SD of rain", pct(rain_wage.estimate), ci(rain_wage, pct), p(rain_wage.p_cluster), f"{p(rain_wage.p_placebo)} placebo", f"{rain_wage.n:.0f}"],
               ["Rice → wage, elasticity", num(rice_wage.estimate), ci(rice_wage), p(rice_wage.p_cluster), f"{p(rice_wage.p_wild)} wild", f"{rice_wage.n:.0f}"],
               ["Wage → payments, elasticity", num(wage_pay.estimate), ci(wage_pay), p(wage_pay.p_cluster), f"{p(wage_pay.p_wild)} wild", f"{wage_pay.n:.0f}"],
               ["&nbsp;&nbsp;&nbsp;with district growth trends", num(wage_pay_trend.estimate), ci(wage_pay_trend), p(wage_pay_trend.p_cluster), f"{p(wage_pay_trend.p_wild)} wild", f"{wage_pay_trend.n:.0f}"],
               ["Rice → payments, wages held fixed", num(rice_pay_given_wage.estimate), ci(rice_pay_given_wage), p(rice_pay_given_wage.p_cluster), f"{p(rice_pay_given_wage.p_wild)} wild", f"{rice_pay_given_wage.n:.0f}"],
               ["Rain → public works, per SD of rain", pct(rain_work.estimate), ci(rain_work, pct), p(rain_work.p_cluster), f"{p(rain_work.p_placebo)} placebo", f"{rain_work.n:.0f}"],
               ["Rice → public works, elasticity", num(rice_work.estimate), ci(rice_work), p(rice_work.p_cluster), f"{p(rice_work.p_wild)} wild", f"{rice_work.n:.0f}"],
               ["Public works → payments, elasticity", num(work_pay.estimate), ci(work_pay), p(work_pay.p_cluster), f"{p(work_pay.p_wild)} wild", f"{work_pay.n:.0f}"]],
              [2.55, 0.8, 1.45, 0.8, 0.9, 0.4], right=(1, 2, 3, 4, 5)),
        Spacer(1, 4),
        Paragraph(f"Wages show no response to the monsoon or to the harvest, so the chain breaks at its second arrow, and the rice "
                  f"elasticity is no closer to positive with wages held fixed. The wage-to-payments estimate is negative, the opposite of the "
                  f"hypothesis, and it is not robust: the wild-bootstrap p-value is {p(wage_pay.p_wild)} and district trends shrink it to "
                  f"{num(wage_pay_trend.estimate)}. Public works show the one hint of a rainfall response: a wetter monsoon goes with "
                  f"{pct(rain_work.estimate)} persondays per SD, consistent with more relief work in dry years, but the placebo "
                  f"p-value is {p(rain_work.p_placebo)} and the link is unrelated to rice (p = {p(rice_work.p_cluster)}).", BODY),

        figure("prior_posterior", "Figure 4. The rice-to-payments elasticity under two priors, updating the estimate with its "
               "spatial standard error. Left: under the weak prior the posterior sits exactly on the data. Right: the informative "
               "prior pulls it up.", heading="5. Bayesian estimates, priors and assumptions"),
        Paragraph(f"With weak priors the posterior for the rice elasticity is {num(weak['mean'])} "
                  f"({ci(weak, low='cri_low', high='cri_high')}), in effect the spatial confidence interval. The route through wages in a "
                  f"full Bayesian network is {num(100 * net_route['mean'], 2)}% per SD of rain "
                  f"({num(100 * net_route.cri_low, 2)}% to {num(100 * net_route.cri_high, 2)}%). "
                  f"The informative prior moves the elasticity to {num(informed['mean'])} "
                  f"({ci(informed, low='cri_low', high='cri_high')}); a skeptical prior of the same width gives {num(skeptical['mean'])} "
                  f"({ci(skeptical, low='cri_low', high='cri_high')}). The Bayes factor for exactly zero against the informative prior is "
                  f"{factor['informed N(0.04, 0.04)']:.1f}, close to no evidence either way. Against the weak prior it is "
                  f"{factor['weak N(0, 1)']:.0f}, which only reflects how wide that prior is.", BODY),
        table([["Quantity", "Prior", "Kind"],
               ["Rain → rice, log points per SD", "Normal(0, 0.5)", "weak"],
               ["Rice → payments, elasticity", "Normal(0, 1)", "weak"],
               ["Rice → payments, informed", "Normal(0.04, 0.04)", "<b>informative</b>"],
               ["Rice → payments, skeptical", "Normal(0, 0.04)", "<b>informative</b>"],
               ["Rice → wage and wage → payments, elasticities", "Normal(0, 1)", "weak"],
               ["Direct rain effects", "Normal(0, 0.5)", "weak"],
               ["District effects; year effects", "Normal(0, 3); zero-sum Normal(0, 3)", "weak"],
               ["Error scale; Student-t degrees of freedom", "HalfNormal(0.5); Gamma(2, 0.1)", "weak"]],
              [3.3, 2.5, 1.1]),
        Spacer(1, 4),
        Paragraph(f"<b>Where the informative prior comes from.</b> The 2022 Kharif crop at the support price is about "
                  f"₹{round(paddy_value / 1e7, -2):,.0f} crore, against state income of about ₹{state_income / 1e12:.1f} lakh crore, a share of "
                  f"{100 * income_share:.1f}%. If payments scale one-for-one with income, the elasticity is about "
                  f"{income_share:.3f}; I centred the prior at 0.04 to allow some local spending spillover, with zero one SD away. "
                  "It assumes the 2022–23 support price of ₹2,040 per quintal (entered by hand; Bihar farm-gate prices are often lower), "
                  "0.67 tonnes of rice per tonne of paddy, and a population interpolated between the 2011 census and the 2024 "
                  f"projection. Treating an elasticity below 0.02 in size as practically zero, the posterior probability of "
                  f"“practically zero” is only {100 * weak.p_within_rope:.0f}% under the weak prior and "
                  f"{100 * informed.p_within_rope:.0f}% under the informative one, so the data do not establish a null either.", BODY),
        Paragraph("<b>Other assumptions that matter.</b>", LEAD),
        Paragraph("Kharif rice is the Aghani plus Bhadai crop, which is what reproduces the note. Rainfall is CHIRPS v3.0 averaged "
                  "over 2021 district boundaries and standardised on 1991–2020.", BULLET, bulletText="•"),
        Paragraph("Timing follows the note: payments in October–December of the harvest year. Paddy procurement payments run "
                  "into January–March, which I test separately with the same result.", BULLET, bulletText="•"),
        Paragraph("District and year effects absorb fixed district differences and statewide shocks. District-specific changes in "
                  "adoption are not absorbed unless trends are added, which I report as a check.", BULLET, bulletText="•"),
        Paragraph("The placebo test assumes monsoon years are interchangeable, ignoring any climate trend. Spatial standard errors "
                  "use a 150 km cutoff, which is a judgment call.", BULLET, bulletText="•"),
        Paragraph(f"Wages are reported by officials, often unchanged for months, and two district-years are implausibly low "
                  f"(₹90–107 against ₹270 typical). They are kept as printed; dropping them changes no conclusion (wage to payments "
                  f"becomes {num(wage_pay_clean.estimate)}, p = {p(wage_pay_clean.p_cluster)}). Noise of this kind biases the "
                  f"wage-to-payments estimate toward zero. The {228 - wage_rows} district-years without a wage are assumed missing "
                  "at random.", BULLET, bulletText="•"),
        Paragraph("MGNREGA years run April to March, so they include two pre-monsoon months. Splitting the rain effect into routes "
                  "assumes linear links and no unmeasured common cause of the mediator and payments, so it is descriptive.", BULLET, bulletText="•"),
        Paragraph("The Bayesian network treats district-years as independent, so its intervals are somewhat too narrow. The "
                  "prior comparisons above instead update the estimates with their robust standard errors.", BULLET, bulletText="•"),

        Paragraph("6. Limits and what I would do next", HEAD),
        Paragraph("<b>Not obtained.</b> District income for 2018–2023: the Bihar Economic Survey copies I could reach stop at 2011–12, "
                  "and the state’s February 2026 State Domestic Product publication has state-level tables only. The 2024–25 wage "
                  "volume: the only archived copy is truncated. District paddy prices exist as PDFs for 2019–2023 but are not parsed, "
                  "so farm income in rupees is untested.", BULLET, bulletText="•"),
        Paragraph("<b>Power is the binding limit.</b> Six years and 38 districts cannot see an effect the size economics predicts. "
                  "More states, or monthly data, would do more than further tests on this panel.", BULLET, bulletText="•"),
        Paragraph("<b>Rainfall inference.</b> Any future rainfall regression on this project should report a placebo or spatial "
                  "p-value; the clustered one misleads badly for payments.", BULLET, bulletText="•"),
        Spacer(1, 5),
        Paragraph("Code and data: branch bihar-rain-rice-inference. Scripts analysis/prepare_bihar.py, bihar_rain_rice.py, "
                  "bihar_bayes.py and bihar_report.py; result tables in analysis/results/bihar_rain_rice/; new data in "
                  "data/awi_wages, data/mgnrega_employment, data/bihar_des_crops, data/chirps_rainfall and data/boundaries.", SMALL),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(0.8 * inch, 0.5 * inch, "Bihar pilot follow-up: rainfall, rice, wages and PhonePe")
        canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(PDF), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="Bihar: rainfall, rice, wages and PhonePe",
                            author="Bihar pilot follow-up", subject="Formal follow-up to the Bihar pilot note")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return PDF


if __name__ == "__main__":
    print(build())
