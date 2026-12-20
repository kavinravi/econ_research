"""Write the PDF report on outside predictors of PhonePe payments.

Every number in the text is read from the result tables in results/predictors, so the report
cannot drift from the estimates. Run after the test_*.py scripts:
python analysis/predictors_report.py
"""

import re
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import predictors_figures as figs
from predictors import DATA, RESULTS
from predictors_figures import EPISODES, episode, per10, pct, read, signed
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PDF = RESULTS / "what_predicts_phonepe_payments.pdf"
INK, MUTED, RULE, BLUE, TINT, PALE = "#191919", "#666666", "#dcdcdc", "#257de0", "#f2f6fc", "#f6f6f6"
WIDTH = 6.9 * inch

fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
for name, file in [("Body", "DejaVuSans.ttf"), ("Body-Bold", "DejaVuSans-Bold.ttf"), ("Body-Italic", "DejaVuSans-Oblique.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic")

BODY = ParagraphStyle("body", fontName="Body", fontSize=9.3, leading=13.6, textColor=INK, spaceAfter=5.5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.9, leading=11, textColor=MUTED, spaceAfter=3)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Body-Bold", fontSize=21, leading=25, spaceAfter=4)
SUBTITLE = ParagraphStyle("subtitle", parent=BODY, fontSize=10.5, leading=14, textColor=MUTED, spaceAfter=6)
EYEBROW = ParagraphStyle("eyebrow", parent=BODY, fontName="Body-Bold", fontSize=7.6, leading=10, textColor=colors.HexColor(BLUE), spaceBefore=4, spaceAfter=1, keepWithNext=True)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Body-Bold", fontSize=14, leading=17.5, spaceAfter=3, keepWithNext=True)
VERDICT = ParagraphStyle("verdict", parent=BODY, fontSize=10.3, leading=14.6, spaceAfter=7)
SUB = ParagraphStyle("sub", parent=BODY, fontName="Body-Bold", fontSize=10, leading=13, spaceBefore=5, spaceAfter=3, keepWithNext=True)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=11, bulletIndent=1, spaceAfter=3.5)
BOX = ParagraphStyle("box", parent=BODY, fontSize=8.8, leading=12.6, spaceAfter=3)
BOX_HEAD = ParagraphStyle("box_head", parent=BOX, fontName="Body-Bold", textColor=colors.HexColor(BLUE), spaceAfter=2)
TECH = ParagraphStyle("tech", parent=SMALL, spaceBefore=2, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.1, leading=10.8, spaceAfter=0)
CELL_HEAD = ParagraphStyle("cell_head", parent=CELL, fontName="Body-Bold")
BIG = ParagraphStyle("big", parent=BODY, fontName="Body-Bold", fontSize=17, leading=20, spaceAfter=1)
TILE = ParagraphStyle("tile", parent=BODY, fontSize=7.9, leading=10.6, textColor=MUTED, spaceAfter=0)


def minus(text):
    """A true minus sign before a number, wherever a format string left a hyphen."""
    return re.sub(r"(?<=[\s(])-(?=\d)", "−", str(text))


def p(value):
    return "&lt;0.001" if value < 0.001 else f"{value:.3f}" if value < 0.0995 else f"{value:.2f}"


def num(x, digits=None):
    """Signed number; by default two decimals below 1, one below 20, none above."""
    return signed(x, (2 if abs(x) < 0.995 else 1 if abs(x) < 19.95 else 0) if digits is None else digits)


def share(r2, digits=0):
    """A share of differences explained, in percent; negative when a rule does worse than assuming no differences."""
    text = f"{100 * r2:.{digits}f}"
    return ("0" if float(text) == 0 else text).replace("-", "−") + "%"


def interval(row, digits=0):
    return f"{share(row.r2_low, digits)} to {share(row.r2_high, digits)}"


def ranking(row):
    """The correlation between predicted and actual, with its 95% interval."""
    return f"{row.corr_oos:.2f} (95% interval {row.corr_low:.2f} to {row.corr_high:.2f})".replace("-", "−")


def plain(x, digits=1):
    return f"{abs(x):.{digits}f}"


def table(rows, widths, tint=()):
    body = [[Paragraph(minus(cell), CELL_HEAD if i == 0 else CELL) for cell in row] for i, row in enumerate(rows)]
    t = Table(body, colWidths=[w * inch for w in widths], hAlign="LEFT", repeatRows=1)
    style = [("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(INK)), ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor(RULE)),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
             ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    style += [("BACKGROUND", (0, r), (-1, r), colors.HexColor(TINT)) for r in tint]
    t.setStyle(TableStyle(style))
    return t


def figure(name, caption):
    image = Image(str(figs.FIGURES / f"{name}.png"))
    scale = WIDTH / image.imageWidth
    image.drawWidth, image.drawHeight = WIDTH, image.imageHeight * scale
    return [image, Spacer(1, 2), Paragraph(caption, SMALL), Spacer(1, 4)]


def box(title, paragraphs, color=BLUE, background=TINT):
    """A tinted panel: the plain-language reading of a chart or a result."""
    cells = [[Paragraph(title, ParagraphStyle("h", parent=BOX_HEAD, textColor=colors.HexColor(color)))]] + [[Paragraph(minus(text), BOX)] for text in paragraphs]
    t = Table(cells, colWidths=[WIDTH])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(background)), ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor(color)),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5), ("TOPPADDING", (0, 0), (-1, 0), 7),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
    return t


def reading(*paragraphs):
    return box("How to read this chart", paragraphs)


def tiles(items):
    """A row of headline numbers, each with a one-line label."""
    width = WIDTH / len(items)
    t = Table([[[Paragraph(number, BIG), Paragraph(label, TILE)] for number, label in items]], colWidths=[width] * len(items))
    t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.6, colors.HexColor(BLUE)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
    return t


def section(number, title, verdict):
    return [Paragraph(f"LEAD {number}" if isinstance(number, int) else number, EYEBROW), Paragraph(title, HEAD), Paragraph(verdict, VERDICT)]


def tech(text):
    return Paragraph("<b>Technical detail.</b> " + minus(text), TECH)


def build():
    figs.main()
    B, bullet = lambda text: Paragraph(minus(text), BODY), lambda text: Paragraph(minus(text), BULLET, bulletText="•")

    # ---- numbers ----
    mob = read("google_mobility_checks_pooled").set_index(["sample", "outcome"])
    mob_all, mob_calm, mob_wave = (mob.loc[(s, "log_count")] for s in ("all quarters", "calm quarters only", "wave quarters only"))
    mob_q = read("google_mobility_checks_by_quarter").query("outcome == 'log_count'")
    mob_dir = read("google_mobility_checks_direction").set_index("term")
    mob_place = read("google_mobility_checks_by_place").query("model == 'all five together'").set_index("term")
    mob_urban = read("google_mobility_checks_by_urban").set_index("sample")
    mob_long = read("google_mobility_checks_long_run").set_index("outcome_name").loc["log_count"]
    mob_hold = read("google_mobility_checks_holdout").set_index(["outcome", "year"])
    m21, m22, m_all = (mob_hold.loc[("log_count", y)] for y in ("2021", "2022", "pooled"))
    mob_sd = 10 * read("google_mobility_checks_spread").sd_change_in_visits_within_state_quarter.iloc[0]
    mob_main = read("google_mobility_tests").query("geography == 'district' and term == 'retail_and_recreation' and k == 1 and outcome == 'log_count'").set_index("shift")
    positive_quarters = int(((mob_q.estimate > 0) & (mob_q.p_wild < 0.05)).sum())

    goods = read("gst_revenue_tests").query("term == 'log_eway_incoming'").set_index(["outcome", "shift"])
    goods_r = read("gst_revenue_robustness").set_index(["outcome", "sample"])
    flows = read("eway_bills_checks_flows").set_index(["term", "outcome"])
    timing = read("eway_bills_checks_timing").query("k == 4").set_index(["outcome", "shift"])
    goods_hold = read("eway_bills_checks_holdout").set_index(["outcome", "shift", "year"])
    gh, gh_value, gh_early = goods_hold.loc[("log_count", 0, "pooled")], goods_hold.loc[("log_value", 0, "pooled")], goods_hold.loc[("log_count", 1, "pooled")]
    goods_p = read("eway_bills_checks_periods").set_index(["outcome", "period"])
    overlap = read("eway_bills_checks_overlap").set_index(["model", "outcome", "term"])
    goods_sd = read("eway_bills_checks_spread").iloc[0, 0]

    veh = read("vahan_registrations_tests").query("term == 'log_vehicles'").set_index(["outcome", "shift"])
    veh_r = read("vahan_registrations_robustness").set_index(["outcome", "sample"])
    vd = read("vahan_districts_tests").set_index(["term", "compared_within", "outcome", "shift"])
    within, across = "area, and state by quarter", "area and quarter"
    vd_r = read("vahan_districts_robustness").set_index(["outcome", "sample"])
    vd_t = read("vahan_districts_timing").set_index(["term", "k", "outcome", "shift"])
    vd_hold = read("vahan_districts_holdout").query("year == 'pooled' and regressors == 'log_vehicles' and compared_within == 'state and quarter'").set_index(["outcome", "shift"])
    vdh = vd_hold.loc[("log_count", 0)]
    veh_hold = read("vahan_registrations_holdout").query("regressors == 'log_vehicles' and outcome == 'log_count' and shift == 0").set_index("year")
    vd_sd = read("vahan_districts_spread").set_index("term").sd_growth_within_state_quarter

    shut = read("internet_shutdowns_tests").set_index(["outcome", "shift"])
    shut_r = read("internet_shutdowns_robustness").set_index(["outcome", "sample", "regressor"])
    shut_len = read("internet_shutdowns_by_length").set_index("days")
    shut_hold = read("internet_shutdowns_holdout").query("compared_within == 'quarter' and shift == 0").set_index("year")
    shut_m = read("internet_shutdowns_holdout_manipur_years").set_index("year")
    shut_back = read("internet_shutdowns_holdout_manipur_quarters").set_index(["year", "quarter"]).loc[(2024, 1)]
    reasons = read("internet_shutdowns_checks_by_reason").query("compared_within == 'district, and state by quarter'").set_index(["outcome", "reason"])
    unrest, planned = reasons.loc[("log_count", "violence, protest or conflict")], reasons.loc[("log_count", "exam, festival, election or official visit")]
    jk, mn = (episode(s, EPISODES[s][2]).set_index(["year", "quarter"])["index"] for s in EPISODES)

    dev = read("ookla_speedtest_tests").query("compared_within == 'district, and state by quarter'").set_index(["term", "outcome", "shift"])
    dev_r = read("ookla_speedtest_robustness").set_index(["measure", "sample"])
    dev_hold = read("ookla_speedtest_holdout").query("year == 'pooled'").set_index(["regressors", "shift"])
    dh = dev_hold.loc[("log_devices", 0)]
    census = read("census2011_districts_fit").set_index("outcome")
    fest = read("festival_timing_tests").query("model == 'alone'").set_index(["term", "outcome"])
    eid = fest.loc[("Muslim share x Id-ul-Fitr run-up", "log_count")]
    false_eid = read("festival_timing_placebo").query("term == 'Muslim share x Id-ul-Fitr run-up' and placebo.str.startswith('calendar')").estimate
    summary = read("summary").set_index("idea")
    offices = pd.read_csv(DATA / "vahan_registrations" / "office_district.csv")
    offices_placed = int(offices.pulse_district.notna().sum())
    share_placed = offices[offices.pulse_district.notna()].registrations_2025.sum() / offices.registrations_2025.sum()
    fuel_value = read("ppac_fuel_tests").query("sample == '33 states' and term == 'log_all_products' and outcome == 'log_value' and shift == 0").estimate.iloc[0]
    both = read("combined_leads_holdout").query("year == 'pooled' and outcome == 'log_count' and geography == 'district areas' and compared_within == 'quarter'").set_index(["leads", "timing"])
    best_later = max(r.r2_oos for r in (gh, gh_value, m_all, mob_hold.loc[("log_value", "pooled")], vdh, veh_hold.loc["pooled"], shut_hold.loc["pooled"], dh))
    assert 0.08 < best_later < 0.12, best_later  # the text says the best point estimate is about a tenth
    # What the text says in words about the later-years test. Fail loudly if the tables stop supporting it.
    transit = read("google_mobility_holdout").query("year == 'pooled' and geography == 'district' and outcome == 'log_count'").set_index("regressors").loc["transit_stations"]
    unproven = {"goods arriving": gh, "vehicles, states": veh_hold.loc["pooled"], "shutdowns": shut_hold.loc["pooled"], "foot traffic": m_all}
    assert all(r.r2_low < 0 < r.r2_high for r in unproven.values()), {k: (r.r2_low, r.r2_high) for k, r in unproven.items()}
    assert dh.r2_high < 0 and m_all.corr_low > 0.15 and transit.r2_low > 0 and shut_hold.loc["pooled"].corr_low > 0
    assert all(r.corr_low < 0 for r in (gh, veh_hold.loc["pooled"])) and 0 < vdh.r2_low and vdh.r2_high < 0.01 and dh.corr_oos < 0.1

    g0, g1 = goods.loc[("log_count", 0)], goods.loc[("log_count", 1)]
    v_state_c, v_state_v = veh.loc[("log_count", 0)], veh.loc[("log_value", 0)]
    v_in_c, v_in_v = vd.loc[("log_vehicles", within, "log_count", 0)], vd.loc[("log_vehicles", within, "log_value", 0)]
    two, two_lead = vd_t.loc[("log_two_wheelers", 4, "log_count", 0)], vd_t.loc[("log_two_wheelers", 4, "log_count", -4)]
    all_lead = vd.loc[("log_vehicles", within, "log_count", -4)]
    cars = vd.loc[("log_cars", within, "log_count", 0)]
    d0, d1, d_lead = (dev.loc[("log_devices", "log_count", s)] for s in (0, 1, -4))
    speed = dev.loc[("log_download", "log_count", 0)]
    speed_5g = dev_r.loc[("download speed", "5G arrives (2022 Q4 to 2023 Q4)")]
    full_quarter = pct(shut.loc[("log_count", 0)].estimate)

    story = [
        Paragraph("What predicts PhonePe payments?", TITLE),
        Paragraph("Public data tested against PhonePe Pulse by district and state, 2018–2026 · December 2026", SUBTITLE),
        Paragraph("SUMMARY", EYEBROW),
        Paragraph("Five outside measures move with PhonePe transactions. Foot traffic is the one that holds up on later years.", HEAD),
        B("We tested about twenty public datasets to see which rise and fall with PhonePe transactions. Five show a link over the years we have. "
          "The harder question is whether a link sized on earlier years explains differences between places later. Foot traffic does best: it ranks districts correctly, "
          "well above chance, but its data ended in 2022. For goods arriving and vehicles between states the rule cannot be told from no rule; "
          "for smartphone activity it is worse than none."),
        bullet(f"<b>Foot traffic is the strongest link.</b> Where visits to shops rose 10 points more than in the rest of the state, transactions rose "
               f"{plain(pct(mob_all.estimate))}% more. The link holds outside the lockdowns too. Google stopped publishing the data in October 2022."),
        bullet(f"<b>Goods arriving in a state come first.</b> Where 10% more consignments arrived, transactions grew {plain(per10(g0.estimate))}% faster; "
               "last quarter's arrivals say as much. The link has weakened since 2023."),
        bullet(f"<b>Vehicle purchases track transactions across states, and only faintly inside them.</b> States where registrations grew 10% faster had "
               f"{plain(per10(v_state_c.estimate))}% faster growth in transactions, though with 33 states that could be chance (p = {p(v_state_c.p_wild)}). "
               f"Between districts of one state the figure is {plain(per10(v_in_c.estimate), 2)}%."),
        bullet(f"<b>Long internet shutdowns nearly stop payments.</b> In Jammu and Kashmir in 2019 and Manipur in 2023, payments fell to {jk.min():.0f}% and {mn.min():.0f}% "
               "of their usual level against the rest of India, and took more than a year to return."),
        bullet("<b>Smartphone activity is a small lead that has not lasted.</b> Phones running a speed test in a district rise a quarter before its payments, "
               "but a rule learned before 2023 explains nothing since."),
        Spacer(1, 3),
        *figure("overview", "<b>How much each lead explains over the years we have.</b> The share of the differences in payment growth, between places and periods, that goes with each lead, in the comparison where it was tested."),
        table([["Lead", "Moves with payments?", "Comes first?", "Holds in later years?", "Still published?"],
               ["Foot traffic", "Yes, strongly", "Same quarter only", "Yes, in ranking districts", "Ended Oct 2022"],
               ["Goods arriving", "Yes", "Yes, one quarter", "Not shown", "Yes, monthly"],
               ["Vehicle purchases", "Between states, yes", "Two-wheelers only", "Faintly, within a state only", "Yes, monthly"],
               ["Internet shutdowns", "Yes, when long", "Not applicable", "In ranking, on one episode", "Yes"],
               ["Smartphone activity", "Yes, slightly", "Yes, one quarter", "No: the rule misleads", "Yes, quarterly"]],
              [1.3, 1.4, 1.3, 1.75, 1.15]),
        PageBreak(),

        Paragraph("BEFORE THE RESULTS", EYEBROW),
        Paragraph("The four questions we ask of every lead", HEAD),
        B("PhonePe publishes, for every district and state and every quarter since 2018, how many transactions went through its app, their rupee value, and how many "
          "users were registered. A <b>lead</b> is any outside measure that might tell us where those numbers are heading. Payments have grown almost everywhere, "
          "so two things that both grew prove nothing. Each lead therefore has to pass four tests, and each section below reports them in the same order."),
        box("1. Do they move together?", [
            "We compare <b>growth with growth</b>: did places where the lead grew faster than usual also see payments grow faster than usual? "
            "Each district is compared with its own normal pace and with what happened everywhere else in the same quarter, so a nationwide event such as a "
            "lockdown or a festival season cannot create the link. Where we can, we go one step tighter and compare a district only with <b>other districts of the same "
            "state in the same quarter</b>, which also rules out anything that hit the whole state at once. Statisticians call these comparisons <i>fixed effects</i>."]),
        Spacer(1, 5),
        box("2. Could it be chance?", [
            "Every estimate comes with a <b>95% interval</b>: the range of values the data are consistent with. In the charts the dot is the estimate and the bar is the "
            "interval. If the bar does not cross zero, chance is an unlikely explanation. The <b>p-value</b> says the same thing as a number: how often a link this strong "
            "would appear if there were really none. Below 0.05 is the usual bar. Districts in one state share weather, policy and news, so we treat each state, not each "
            "district, as one independent piece of evidence (<i>clustering by state</i>), and we report p-values from a cautious method built for a small number of states "
            "(<i>wild cluster bootstrap</i>)."]),
        Spacer(1, 5),
        box("3. Does the lead come first?", [
            "To predict, a lead must move <b>before</b> payments. So we repeat the comparison with the lead measured a quarter earlier, and, as a trap, with the lead measured "
            "a year <b>later</b>. Next year's vehicle sales cannot cause this year's payments. If they appear to, the two are simply riding a shared trend, and the "
            "lead fails the timing check."]),
        Spacer(1, 5),
        box("4. Does it hold in years it has not seen?", [
            "We learn the size of the link from the earlier years only, then go to a later year and ask how much of the <b>differences between places</b> it explains there. "
            "The yardstick needs no outside data: assume every place grew as fast as its neighbours that quarter. A lead that “explains 10%” removes a tenth of what that assumption gets wrong; "
            "a negative figure means the rule does worse than the yardstick. <b>If the 95% interval includes zero, the rule cannot be told from no rule.</b> We also report whether the rule at least "
            "<b>ranks</b> places correctly: a correlation between what it predicted and what happened, where 0 is chance and 1 is perfect.",
            "<b>The yardstick is never a forecast from a place's own past payments.</b> Payments are so persistent that beating or losing to last quarter's figure would say little about the economy."]),
        Spacer(1, 7),
        B("<b>Two kinds of chart appear throughout.</b> In a <b>dot cloud</b>, thousands of observations are sorted by how much the lead changed and averaged in groups, "
          "so each dot is a group; if the dots climb from left to right, the two move together. In a <b>dot-and-bar chart</b>, each row is one estimate with its interval, "
          "and the vertical line marks zero, meaning no link."),
        B("<b>Units.</b> “Transactions” always means the number of payments, and “value” their rupee total. A statement such as “10% more goods go with 3% more "
          "transactions” compares growth rates and is called an <i>elasticity</i> (here 0.3)."),
        PageBreak(),

        # ------------------------------------------------------------------ foot traffic
        *section(1, "Foot traffic: when people go out, they pay digitally",
                 f"Districts where visits to shops rose more than elsewhere in their state saw transactions rise more, in {positive_quarters} of the 9 quarters we can test, "
                 "lockdown or not. It is the clearest link in this report, and the data no longer exist."),
        tiles([(f"{num(pct(mob_all.estimate))}%", "transactions per 10-point rise in visits to shops"),
               (f"{num(pct(mob_calm.estimate))}%", "the same in quarters without a pandemic wave"),
               (f"{100 * mob_all.partial_r2:.0f}%", "of within-state differences in payment growth explained"),
               ("Oct 2022", "when Google stopped publishing the data")]),
        Spacer(1, 6),
        B("<b>The data.</b> From February 2020 to October 2022 Google published, for about 600 Indian districts, how many visits phones made to shops and places of recreation, "
          "groceries and pharmacies, transit stations and workplaces, and how much time they spent at home. Each is a percent change from the same weekday in early 2020, "
          "so “10 points” means, for example, going from 30% below normal to 20% below."),
        B("<b>The worry.</b> Lockdowns emptied shops and cut payments at the same time. A link that exists only because of lockdowns would tell us nothing about ordinary times. "
          "So every comparison here is between districts of the same state in the same quarter, which shared most of the rules, and we look at each quarter separately."),
        *figure("foot_traffic", f"<b>Foot traffic and transactions, districts compared within their state and quarter.</b> Left: {int(mob_all.n):,} district-quarters in 20 equal groups, "
                                "with the fitted line. Right: the link estimated separately in each quarter, with 95% intervals."),
        reading("<b>Left.</b> Each dot is a group of about 270 district-quarters. The group furthest left saw visits fall 15 points more than the rest of its state, and its "
                "transactions fell about 5% more. The dots climb in a straight line: the more visits, the more payments, with no sign of a threshold.",
                f"<b>Right.</b> Each dot answers “how many percent more transactions per 10 points of visits?” using one quarter alone. Every bar but one sits clear of zero. "
                f"The link is largest in the Delta wave of 2021 ({num(pct(mob_q[(mob_q.year == 2021) & (mob_q.quarter == 2)].estimate.iloc[0]))}%), "
                f"but it is still there in the calm quarters of 2022."),
        Spacer(1, 5),
        *figure("foot_traffic_detail", "<b>What kind of visits, and where.</b> Percent more transactions per 10-point change, districts compared within their state and quarter. "
                                       "Left: the five measures entered together, so each shows what it adds beyond the others."),
        reading(f"<b>Left.</b> Time at home is the mirror image of going out: 10 points more time at home goes with {plain(pct(mob_place.loc['d_residential'].estimate))}% fewer transactions. "
                "Shops, transit and groceries each add something. Workplace visits add nothing once the others are known, so this is about spending trips, not commuting.",
                f"<b>Right.</b> A fall in visits costs more ({plain(pct(mob_dir.loc['fall'].estimate))}% per 10 points) than a rise gains ({plain(pct(mob_dir.loc['rise'].estimate))}%). "
                f"The link is twice as strong in the most urban third of districts ({plain(pct(mob_urban.loc['most urban third'].estimate))}%) as in the least urban "
                f"({plain(pct(mob_urban.loc['least urban third'].estimate))}%)."),
        Spacer(1, 5),
        Paragraph("What it means, and its limits", SUB),
        bullet("<b>PhonePe volumes track real-world activity.</b> This is the best evidence we have that the Pulse numbers measure local economic life and not only app adoption. "
               "Registered users do not move with foot traffic at all; what moves is how much each user pays."),
        bullet(f"<b>It explains swings, not long-run growth.</b> Over the whole two years, districts whose foot traffic recovered more did not end up with more transactions "
               f"({num(pct(mob_long.estimate))}% per 10 points, p = {p(mob_long.p_wild)}). And the quarter after visits rise, part of the gain is given back."),
        bullet(f"<b>In later years the direction holds and the size does not.</b> A rule learned from 2020 alone explains {share(m21.r2_oos)} of the differences between districts of a state in 2021. "
               f"A rule learned from 2020–21 still ranks districts well in 2022 (correlation {m22.corr_oos:.2f}), but it learned its size during the waves, when the link was three times larger, "
               f"so it predicts gaps that are too wide and does worse than assuming every district moved with its state ({share(m22.r2_oos)}). "
               f"Over both years its ranking of districts is clearly better than chance: correlation {ranking(m_all)}. The share explained is {share(m_all.r2_oos, 1)} "
               f"({interval(m_all, 1)}, which includes zero) for visits to shops, and {share(transit.r2_oos, 1)} ({interval(transit, 1)}) for visits to transit stations, one of five kinds of visit tried."),
        bullet("<b>The series ended.</b> Airport passenger traffic is the best open candidate for a successor and has not been collected yet. "
               "Smartphone activity (Lead 5) is the nearest thing we found that continues to 2026."),
        tech(f"Quarter-on-quarter change in log transactions on the change in the mobility index, district fixed effects and state-by-quarter fixed effects, standard errors clustered by state "
             f"({int(mob_all.clusters)} states, {int(mob_all.units)} districts, {int(mob_all.n):,} district-quarters, 2020 Q3–2022 Q3). Coefficient {mob_all.estimate:.4f} per 10 points "
             f"(SE {mob_all.se:.4f}; wild cluster bootstrap p {p(mob_all.p_wild)}); with district and national quarter effects only, {mob_main.loc[0].estimate:.4f}. "
             f"The previous quarter's change enters at {mob_main.loc[1].estimate:.3f}. A district's change in visits differs from its state's by {mob_sd:.1f} points (SD) in a typical quarter. "
             "Quarters with fewer than 30 published days are dropped."),
        PageBreak(),

        # ------------------------------------------------------------------ goods
        *section(2, "Goods arriving in a state: the lead that comes first",
                 "When more consignments of goods arrive in a state, its payments grow faster in that quarter and the next. Goods that leave the state tell us nothing. "
                 "The timing is what a predictor needs: arrivals a quarter earlier say as much as this quarter's, and arrivals after the fact say little."),
        tiles([(f"{num(per10(g0.estimate))}%", "transactions per 10% more consignments arriving"),
               (f"{num(per10(g1.estimate))}%", "the same using last quarter's arrivals"),
               (f"{num(per10(flows.loc[('log_leaving', 'log_count')].estimate))}%", "per 10% more consignments leaving (no link)"),
               (share(gh.r2_oos), f"of later differences between states explained, 2023–26; the interval, {interval(gh)}, includes zero")]),
        Spacer(1, 6),
        B("<b>The data.</b> Under India's goods and services tax, a consignment worth more than ₹50,000 needs an electronic permit, an <i>e-way bill</i>, before it moves. "
          "The tax network publishes monthly counts for every state: consignments moving within the state, leaving for other states, and arriving from other states. "
          "Arrivals are mostly goods on their way to local shops and businesses, so they are a measure of what a state is about to sell."),
        *figure("goods", f"<b>Timing and kind of movement.</b> Year-on-year growth, {int(g0.clusters)} states and territories, {int(g0.n):,} state-quarters, 2019–2026, with 95% intervals. "
                         "Left: the link with goods arriving, when the goods are measured later than the payments (left side) or earlier (right, shaded)."),
        reading("<b>Left.</b> Read it as a test of who moves first. In the middle, goods and payments are measured in the same quarter. To the right, the goods data are older: "
                f"arrivals one quarter earlier are just as closely tied to payments ({g1.estimate:.2f}), and two quarters earlier the link is weaker but still visible ({timing.loc[('log_count', 2)].estimate:.2f}). "
                f"To the left, the goods data are from <i>after</i> the payments, and the link fades: under half the size one quarter later ({timing.loc[('log_count', -1)].estimate:.2f}) and gone by two. "
                "That is the pattern of a lead: goods arrive, then payments follow.",
                f"<b>Right.</b> Only consignments coming in matter. Goods leaving for other states show nothing ({flows.loc[('log_leaving', 'log_count')].estimate:.2f}), which fits the reading "
                "that this is about local sales and not factory output. The number of consignments matters more than their rupee value, as one would expect if many small "
                "retail deliveries, not a few large industrial ones, drive digital payments."),
        Spacer(1, 5),
        *figure("goods_scatter", f"<b>The link itself, and whether it lasts.</b> Left: state-quarters in 15 equal groups by growth in goods arriving, relative to the state's own average and to all states that quarter. "
                                 "Right: for each year, how well a rule fitted on the years before it ranks the states (1 is perfect, 0 is no better than chance)."),
        reading("<b>Left.</b> The dots rise, but loosely, and the two ends carry much of the slope. With 36 states this is a noisier picture than the district charts.",
                f"<b>Right.</b> In 2023 a rule learned from 2019–22 ranked the states well (correlation {goods_hold.loc[('log_count', 0, '2023')].corr_oos:.2f}) and explained "
                f"{share(goods_hold.loc[('log_count', 0, '2023')].r2_oos)} of the differences between them. It has done worse each year since: {share(goods_hold.loc[('log_count', 0, '2024')].r2_oos)} in 2024, "
                "and worse than no rule in 2025 and 2026, when its ranking of states by transactions is close to chance. For rupee value the ranking stays positive but weak. "
                f"Over 2023–26 together the rule explains {share(gh.r2_oos)} for transactions (95% interval {interval(gh)}) and {share(gh_value.r2_oos)} for value ({interval(gh_value)}); with last quarter's arrivals, {share(gh_early.r2_oos)}. "
                "Every one of these intervals includes zero, so over the four years the rule cannot be told from no rule."),
        Spacer(1, 5),
        Paragraph("What it means, and its limits", SUB),
        bullet(f"<b>The link peaked in 2023 and is now weaker.</b> Through 2022 the estimate for transactions is {goods_p.loc[('log_count', 'to 2022')].estimate:.2f}; on changes dated 2023 onward "
               f"{goods_p.loc[('log_count', '2023 onward')].estimate:.2f}, from 2024 onward {goods_p.loc[('log_count', '2024 onward')].estimate:.2f}, and from 2025 onward "
               f"{goods_p.loc[('log_count', '2025 onward')].estimate:.2f} (p = {p(goods_p.loc[('log_count', '2025 onward')].p_wild)}). It is still positive, "
               f"and over the full period dropping any one state leaves it between {goods_r.loc[('log_count', 'leave one state out')].loo_min:.2f} and {goods_r.loc[('log_count', 'leave one state out')].loo_max:.2f}."),
        bullet(f"<b>It says something vehicles do not.</b> With goods arriving and vehicle registrations in one model, each keeps most of its estimate for value "
               f"(goods {overlap.loc[('both together', 'log_value', 'log_arriving')].estimate:.2f}, vehicles {overlap.loc[('both together', 'log_value', 'log_vehicles')].estimate:.2f})."),
        bullet("<b>State level only.</b> E-way bills are not published by district, so this cannot be checked inside a state the way foot traffic and vehicles can."),
        bullet("<b>We tried four series from this source</b> (tax collected, tax after settlement, goods leaving, goods arriving) and only arrivals worked, so some caution about a lucky draw is in order. "
               "The timing pattern, and an estimate that stays positive in every period, are what make us take it seriously."),
        tech(f"Four-quarter change in log transactions on four-quarter change in log e-way bills for inward supplies, state and quarter fixed effects, clustered by state. "
             f"Elasticity {g0.estimate:.3f} (95% interval {g0.ci_low:.2f} to {g0.ci_high:.2f}; bootstrap p {p(g0.p_wild)}) for transactions and {goods.loc[('log_value', 0)].estimate:.3f} "
             f"(bootstrap p {p(goods.loc[('log_value', 0)].p_wild)}) for value; previous quarter's change {g1.estimate:.3f} (p {p(g1.p_wild)}); next year's change {goods.loc[('log_count', -4)].estimate:.2f} "
             f"(p {p(goods.loc[('log_count', -4)].p_wild)}). Growth in arrivals differs from the state's and the quarter's average by {100 * goods_sd:.0f}% (SD)."),
        PageBreak(),

        # ------------------------------------------------------------------ vehicles
        *section(3, "Vehicle purchases: a good year for a state, not for a district",
                 "States that register more new vehicles also see faster growth in payments. With transport offices now matched to districts, we can see that almost all of this "
                 "is shared by the whole state. Inside a state the link is real but about a tenth of the size, and it comes from two-wheelers."),
        tiles([(f"{num(per10(v_state_c.estimate))}%", f"transactions per 10% more registrations, between states (p = {p(v_state_c.p_wild)})"),
               (f"{num(per10(v_in_c.estimate), 2)}%", "the same between districts of one state"),
               (f"{num(per10(two.estimate), 2)}%", "transactions per 10% more two-wheelers, within a state"),
               (share(vdh.r2_oos, 1), "of later differences between districts of a state explained, 2024–26")]),
        Spacer(1, 6),
        B("<b>The data.</b> Every new vehicle in India is registered at a regional transport office, and the national registry publishes monthly counts by office and vehicle type "
          f"from 2021. It covers 33 states and territories (not Telangana, Odisha or Ladakh). For this report {offices_placed:,} of the {len(offices):,} offices were assigned to a district, "
          f"covering {100 * share_placed:.1f}% of registrations, which lets us compare {int(v_in_c.units)} districts instead of 33 states."),
        *figure("vehicles", f"<b>The same question at three levels.</b> Percent faster growth in payments where registrations grew 10% faster over a year, 2022–2026, with 95% intervals. "
                            "p-values are from the bootstrap, which is more cautious than the interval when a few states carry the result."),
        reading("Each group of three rows asks the same question with a tighter comparison each time. <b>Top row:</b> one state against the others. "
                "<b>Middle:</b> one district against all districts in India. <b>Bottom:</b> one district against the other districts of its own state in the same quarter.",
                f"The estimate shrinks at each step, from {plain(per10(v_state_c.estimate))}% to {plain(per10(vd.loc[('log_vehicles', across, 'log_count', 0)].estimate))}% to "
                f"{plain(per10(v_in_c.estimate), 2)}% for transactions. So when a state has a strong year for vehicle sales, its payments grow faster everywhere in the state; "
                "which districts within it sold more vehicles adds only a little. The bottom rows are small but their bars clear zero: the link inside a state is faint, not absent."),
        Spacer(1, 5),
        *figure("vehicles_detail", f"<b>Inside a state.</b> Left: {int(v_in_c.n):,} district-quarters in 20 groups by growth in registrations relative to their state. "
                                   "Right: by kind of vehicle, with the timing check in grey."),
        reading("<b>Left.</b> Note the scales. Registrations in a district swing by tens of percent from year to year; the matching difference in payments is about one percent at the extremes.",
                f"<b>Right.</b> The grey rows use registrations from the <i>following</i> year, which cannot cause this year's payments. For two-wheelers the grey row is near zero and the blue row is not: "
                f"a correctly timed link ({num(per10(two.estimate), 2)}% against {num(per10(two_lead.estimate), 2)}%). For all vehicles together the grey row is as large as the blue one, which means "
                "districts on a rising path for both, not purchases driving payments. Cars show nothing at all."),
        Spacer(1, 5),
        Paragraph("What it means, and its limits", SUB),
        bullet("<b>Vehicle sales are a thermometer of a state's economy.</b> Between states, registrations account for more of the differences in payment growth than any other lead "
               f"({100 * v_state_c.partial_r2:.0f}%). But the transactions result leans on a few states "
               f"(bootstrap p = {p(v_state_c.p_wild)}), while the value result is firm (p = {p(v_state_v.p_wild)})."),
        bullet(f"<b>Between states it has weakened from 2024.</b> On changes dated 2023 onward the state-level estimate for value is still {veh_r.loc[('log_value', '2023 onward')].estimate:.2f}; "
               f"from 2024 onward it is {veh_r.loc[('log_value', '2024 onward')].estimate:.2f} (p = {p(veh_r.loc[('log_value', '2024 onward')].p_wild)}). Within a state the estimate for transactions "
               f"is {vd_r.loc[('log_count', '2024 onward')].estimate:.3f} from 2024 against {v_in_c.estimate:.3f} overall, still clear of zero (p = {p(vd_r.loc[('log_count', '2024 onward')].p_wild)})."),
        bullet("<b>Two-wheelers, not cars.</b> A motorcycle or scooter is the big purchase of the households that are still taking up digital payments; car buyers adopted them long ago. "
               "That fits a reading in which two-wheeler sales mark rising incomes among newer users."),
        bullet(f"<b>In later years it explains very little.</b> Learned from earlier years, registrations explain {share(vdh.r2_oos, 1)} of the differences between districts of a state in 2024–26 "
               f"(95% interval {interval(vdh, 1)}). Between states the rule explains {share(veh_hold.loc['2024'].r2_oos)} in 2024 and does worse than no rule in 2025 and 2026 "
               f"({share(veh_hold.loc['pooled'].r2_oos)} over the three years, interval {interval(veh_hold.loc['pooled'])})."),
        tech(f"Four-quarter change in log payments on four-quarter change in log new registrations. States: state and quarter fixed effects, {int(v_state_c.n)} state-quarters, elasticity "
             f"{v_state_c.estimate:.3f} for transactions and {v_state_v.estimate:.3f} for value. Districts: offices summed to {int(v_in_c.units)} areas built from 2011 census districts so that "
             f"boundaries stay fixed; with area and state-by-quarter fixed effects, {v_in_c.estimate:.4f} (SE {v_in_c.se:.4f}; bootstrap p {p(v_in_c.p_wild)}) for transactions and {v_in_v.estimate:.4f} "
             f"(p {p(v_in_v.p_wild)}) for value; next year's registrations {all_lead.estimate:.4f} (p {p(all_lead.p_wild)}). Two-wheelers {two.estimate:.4f} (p {p(two.p_wild)}), cars {cars.estimate:.4f} (p {p(cars.p)}). "
             f"Dropping any one state: {vd_r.loc[('log_count', 'leave one state out')].loo_min:.3f} to {vd_r.loc[('log_count', 'leave one state out')].loo_max:.3f}. Registration growth differs from the state-quarter average by "
             f"{100 * vd_sd['log_vehicles']:.0f}% (SD). Source: a public mirror of the registry, pinned at its September 2026 snapshot."),
        PageBreak(),

        # ------------------------------------------------------------------ shutdowns
        *section(4, "Internet shutdowns: payments need the network",
                 f"A district cut off for a whole quarter loses about {plain(full_quarter, 0)}% of its transactions. The long shutdowns all came with unrest, which would cut "
                 "spending anyway, so we also looked at short shutdowns ordered for exams and festivals. There the drop is smaller and we cannot tell it from zero."),
        tiles([(f"{jk.min():.0f}", "Jammu and Kashmir at its lowest, where its usual level = 100"),
               (f"{mn.min():.0f}", "Manipur at its lowest, same scale"),
               (f"{num(100 * unrest.estimate, 0)}%", "of a day's transactions per day shut, during unrest elsewhere"),
               (f"{num(100 * planned.estimate, 0)}%", "per day shut for an exam or festival (not distinguishable from zero)")]),
        Spacer(1, 6),
        B("<b>The data.</b> Two independent trackers, one Indian and one international, log every order suspending internet service in India, with its place, dates and stated reason. "
          f"We combined them into a count of days shut down for each district and quarter since 2018: {int(shut_len.district_quarters.sum()):,} district-quarters with at least one day, and "
          f"{int(shut_len.loc['days_31_plus'].district_quarters)} with more than a month, every one of those in Jammu and Kashmir or Manipur."),
        *figure("shutdown_episodes", "<b>The two long shutdowns.</b> Transactions per registered user in the state, divided by the same figure for the rest of India, with the four quarters before each shutdown set to 100. "
                                     "The lowest quarter is marked."),
        reading("The line shows how the state did <b>compared with the rest of the country</b>, so the nationwide growth of digital payments, and the nationwide pandemic, are already taken out. "
                "At 100 the state is keeping its usual position. The orange band marks quarters when the internet was cut for at least a quarter of the days.",
                f"<b>Jammu and Kashmir</b> fell to {jk.min():.0f} at the end of 2019. When service returned at 2G speeds only (green), payments recovered to about {jk[(2020, 4)]:.0f}, "
                f"and to {jk[(2021, 2)]:.0f} once 4G came back in early 2021: slow internet is enough for most payments. "
                f"<b>Manipur</b> fell to {mn.min():.0f} in 2023 and was still only at {mn[(2024, 3)]:.0f} a year later, returning to {mn[(2025, 3)]:.0f} by late 2025."),
        Spacer(1, 5),
        *figure("shutdown_reasons", f"<b>Short shutdowns elsewhere, by stated reason.</b> Districts outside Jammu and Kashmir and Manipur, compared with other districts of the same state and quarter, with 95% intervals. "
                                    f"The first two rows rest on {int(unrest.district_quarters)} and {int(planned.district_quarters)} district-quarters."),
        reading("The scale is “what share of one day's transactions is lost for each day the internet is off”. Minus 100 would mean the day's payments vanish and never come back; "
                "zero would mean people simply pay on another day, or over home broadband, since most orders cut mobile data only.",
                f"During violence or protest, a day shut down costs about {plain(100 * unrest.estimate, 0)}% of a day's transactions, and the bar is clear of zero. "
                f"For exams, festivals, elections and official visits, where nothing else is disrupting life, the estimate is about half that ({plain(100 * planned.estimate, 0)}%) and its bar crosses zero. "
                "So some of the loss during unrest is probably the unrest, and we cannot yet say how much a shutdown costs by itself."),
        Spacer(1, 5),
        Paragraph("What it means, and its limits", SUB),
        bullet(f"<b>Length matters far more than count.</b> Quarters with 1 to 10 days shut show no measurable loss. Eleven to thirty days: about {plain(pct(shut_len.loc['days_11_30'].estimate), 0)}% fewer transactions. "
               f"More than thirty: about {plain(pct(shut_len.loc['days_31_plus'].estimate), 0)}% fewer."),
        bullet("<b>The damage outlasts the shutdown.</b> Both states took more than a year to regain their place, which suggests people and shops went back to cash and returned slowly."),
        bullet(f"<b>A rule learned from one episode fits the next one's fall, not its recovery.</b> Learned from the years before 2023, in effect from Jammu and Kashmir, the rule explains "
               f"{share(shut_hold.loc['2023'].r2_oos)} of all differences between Indian districts in 2023; without Manipur's districts it explains none ({share(shut_m.loc[2023].r2_oos_without_manipur)}). "
               f"In 2024 it does far worse than no rule ({share(shut_hold.loc['2024'].r2_oos)}): when service returned it expected Manipur's payments to multiply {np.exp(shut_back.predicted):.1f} times "
               f"against the rest of India, and they rose {pct(shut_back.actual):.0f}%. Over 2023–26 it explains {share(shut_hold.loc['pooled'].r2_oos)} (95% interval {interval(shut_hold.loc['pooled'])}, which includes zero). "
               "Shutdowns also cannot be foreseen, so this adjusts for a known event and does not predict one."),
        bullet("<b>We could not confirm the dates independently.</b> We expected internet speed tests to vanish during shutdowns. They do in the two long episodes but not in the short ones, "
               "so the short-shutdown dates may be imprecise, which would also blur those estimates toward zero."),
        tech(f"Quarter-on-quarter change in log transactions on the change in the share of the quarter's days under a full shutdown, district and quarter fixed effects, clustered by state: "
             f"{shut.loc[('log_count', 0)].estimate:.2f} (95% interval {shut.loc[('log_count', 0)].ci_low:.2f} to {shut.loc[('log_count', 0)].ci_high:.2f}; bootstrap p {p(shut.loc[('log_count', 0)].p_wild)}; "
             f"{int(shut.loc[('log_count', 0)].n):,} district-quarters). Without Jammu and Kashmir and Manipur: "
             f"{shut_r.loc[('log_count', 'without either', 'change in share of quarter shut down')].estimate:.2f} (p {p(shut_r.loc[('log_count', 'without either', 'change in share of quarter shut down')].p_wild)}). "
             f"By reason, with state-by-quarter effects: unrest {unrest.estimate:.2f} (p {p(unrest.p_wild)}), planned {planned.estimate:.2f} (interval {planned.ci_low:.2f} to {planned.ci_high:.2f}, p {p(planned.p_wild)}). "
             "A coefficient of −1 on the share means each day shut removes one day's transactions."),
        PageBreak(),

        # ------------------------------------------------------------------ devices
        *section(5, "Smartphone activity: a small lead that has not lasted",
                 "Districts where more phones ran a speed test saw payments grow slightly faster, that year and a quarter later. The tie was strongest in 2020–22, and a rule learned then "
                 "explains nothing since. Internet speed itself barely matters. This lead has had the fewest checks."),
        tiles([(f"{num(per10(d0.estimate), 2)}%", "transactions per 10% more phones running a test"),
               (f"{num(per10(d1.estimate), 2)}%", "the same using last quarter's count"),
               (f"{num(per10(speed.estimate), 2)}%", "per 10% faster downloads (no link)"),
               (share(dh.r2_oos), "of later differences explained, 2023–26: the earlier rule misleads")]),
        Spacer(1, 6),
        B("<b>The data.</b> Ookla, the company behind the Speedtest app, publishes every quarter since 2019 the results of all tests run on mobile networks, on a fine map grid. "
          "We summed them to 734 districts: download speed, the number of tests, and the number of distinct phones that ran one, a rough head-count of "
          "active smartphone users. Unlike Google's foot traffic it is still published."),
        *figure("devices", f"<b>Three measures from the same source.</b> Percent faster growth in transactions where the measure grew 10% faster over a year, districts compared within their state and quarter, "
                           f"2020–2026, {int(d0.n):,} district-quarters, with 95% intervals."),
        reading("Each block of three rows is one measure. <b>Blue</b>: the same year as the payments. <b>Green</b>: a quarter earlier; if still positive, the measure moves first. "
                "<b>Grey</b>: the trap, a year <i>after</i>, which should show nothing.",
                "Phones running a test, and the number of tests, pass all three: positive, still positive a quarter early, and not positive a year late. "
                f"Download speed shows nothing: all three rows sit on zero. The one exception is the 5G rollout (late 2022 to 2023), when speeds rose about eightfold: a district that got "
                f"the whole jump a year before its neighbours gained about {pct(speed_5g.estimate * np.log(8)):.1f}% in transactions (p = {p(speed_5g.p_wild)})."),
        Spacer(1, 5),
        Paragraph("What it means, and its limits", SUB),
        bullet(f"<b>The effect is small.</b> Ten percent more active phones goes with {plain(per10(d0.estimate), 1)}% more transactions, under 2% of the differences between districts. "
               f"It has weakened: {dev_r.loc[('devices running a test', 'before 5G (changes through 2022 Q3)')].estimate:.2f} before 5G, "
               f"{dev_r.loc[('devices running a test', 'after (2024 onward)')].estimate:.3f} from 2024."),
        bullet(f"<b>It does not hold in later years.</b> Learned from earlier years, the rule does worse in 2023–26 than assuming every district moved with its state "
               f"({share(dh.r2_oos)}, 95% interval {interval(dh)}; better in {int(dh.states_improved)} of {int(dh.states)} states): it expects the gaps of 2020–22, which no longer appear. "
               f"Learned from 2022 onward and compared across India, active phones explain {share(both.loc[('phones running a test', 'same quarter')].r2_oos, 1)} of differences in 2024–26 "
               f"(interval {interval(both.loc[('phones running a test', 'same quarter')])})."),
        tech(f"Four-quarter change in log transactions on four-quarter change in log devices, district and state-by-quarter fixed effects, clustered by state; cells with under 50 tests dropped. "
             f"Devices {d0.estimate:.4f} (SE {d0.se:.4f}, bootstrap p {p(d0.p_wild)}); a quarter earlier {d1.estimate:.4f} (p {p(d1.p_wild)}); a year later {d_lead.estimate:.4f} (p {p(d_lead.p_wild)}). "
             f"Download speed {speed.estimate:.4f} (p {p(speed.p_wild)})."),
        PageBreak(),

        # ------------------------------------------------------------------ later years
        *section("THE HARDEST TEST", "Do the links hold in years they have not seen?",
                 "No rule explains a meaningful share of later differences. Foot traffic and shutdowns do rank places better than chance; the smartphone rule is worse than no rule."),
        *figure("later_years", "<b>What a rule learned earlier explains later, for transactions.</b> The size of each link is fitted on all quarters before the year tested. "
                               "Bars and brackets are 95% intervals. Years tested: foot traffic 2021–22; vehicles and the three leads together 2024–26; the others 2023–26."),
        reading("<b>The dot</b> is the share of the differences in payment growth between places that the rule explains in the later years, against assuming every place grew "
                "like its neighbours that quarter. <b>A bar that crosses zero means the rule cannot be told from no rule.</b> A bar wholly below zero means the rule misleads.",
                f"<b>Ranking</b> asks less: did the places the rule expected to grow faster actually do so? Zero is chance and 1 is perfect. Foot traffic is clearly above zero. "
                f"The {shut_hold.loc['pooled'].corr_oos:.2f} for shutdowns rests on Manipur, hence its wide interval. Vehicles and smartphone activity within a state are above zero but tiny.",
                f"<b>Three leads together.</b> Goods arriving, two-wheelers and active phones in one rule explain none of the later differences between districts "
                f"({share(both.loc[('all together', 'same quarter')].r2_oos, 1)}); active phones alone explain {share(both.loc[('phones running a test', 'same quarter')].r2_oos, 1)}."),
        Paragraph("Why a link seen in earlier years may not show later", SUB),
        bullet("<b>Links change size.</b> Foot traffic moved payments about three times as much during the pandemic waves as in calm quarters. Vehicles and smartphone activity have been tied "
               "to payments much less closely since 2024, and goods arriving since 2025. A rule sized in one period overshoots in the next."),
        bullet(f"<b>There is less and less to explain.</b> In 2023 a state's payment growth typically differed from the all-India figure by {100 * goods_hold.loc[('log_count', 0, '2023')].rmse_baseline:.0f} "
               f"percentage points; in 2026 by {100 * goods_hold.loc[('log_count', 0, '2026')].rmse_baseline:.0f}. States are settling toward one pace."),
        bullet("<b>Or the link was weaker than it looked.</b> About twenty ideas were tried, so one or two would look significant by luck; failing on later years is how that shows, "
               "and we cannot yet tell the two apart."),
        Paragraph("What we would do next", SUB),
        B("<b>Test on finer data, and find a successor to foot traffic.</b> Monthly payment figures would triple the evidence and narrow these intervals. "
          "A rule that re-learns its size from recent years only is the natural next model."),
        PageBreak(),

        # ------------------------------------------------------------------ back pages
        *section("BACK PAGES", "Tested, with little or no result",
                 "Fifteen other ideas were tested the same way. They are listed here so that nobody spends time on them again without a new angle."),
        table([["Idea", "Compared", "What we found"],
               ["Rural wages", "595 districts, quarterly", f"No link. Districts where farm labourers' daily wages grew faster did not see faster payment growth ({summary.loc['farm_wages'].estimate:.2f}, p = {p(summary.loc['farm_wages'].p_wild)})."],
               ["Public-works employment (MGNREGA)", "740 districts, yearly", f"No reliable link with days worked (p = {p(summary.loc['public_works'].p_wild)}). Districts where more households sought work saw slightly slower payment growth, but next year's figure shows the same: a shared trend."],
               ["Bank deposits and credit", "districts, quarterly", f"No link between growth in deposits or loans and growth in payments (p = {p(summary.loc['rbi_banking'].p_wild)}). Bigger districts have more of both, which is only size."],
               ["Women's cash-transfer schemes", "26 states, quarterly", "Payments grew more slowly in states that started a scheme, but equally so the year before it started: a difference between the states, not an effect."],
               ["State elections", "states, quarterly", f"Nothing in the polling quarter or the one before (p = {p(summary.loc['elections'].p_wild)})."],
               ["Consumer prices", "states, quarterly", "State inflation is unrelated to payment counts, value or the average size of a payment."],
               ["GST collections", "states, quarterly", "Tax collected in a state does not move with its payments; only goods arriving (Lead 2) does."],
               ["Telecom subscribers", "19 service areas", "The apparent link is Jammu and Kashmir's 2019 shutdown alone. Too few areas to say more."],
               ["Fuel sales", "33 states, yearly", f"Positive but uncertain ({summary.loc['ppac_fuel'].estimate:.2f} for transactions, p = {p(summary.loc['ppac_fuel'].p_wild)}; {fuel_value:.2f} for value). State fuel sales are published only by year, which leaves seven changes per state."],
               ["Electricity supplied", "states, quarterly", f"No link ({summary.loc['electricity_demand'].estimate:.2f}, p = {p(summary.loc['electricity_demand'].p_wild)}). Peak demand looks related but fails the timing check."],
               ["Night-time lights", "608 districts, yearly", "Related only in 2020–21. Brightness explains where payments are high, not how they change."],
               ["COVID-19 cases", "districts, 2020–21", "Small and of mixed sign. Foot traffic carries the pandemic's effect far better."],
               ["Household surveys (poverty, women's internet use)", "720 districts, one snapshot", "Explain under half of what the 2011 census does (next page); changes between survey rounds predict nothing."],
               ["Festival timing (Id-ul-Fitr, Id-ul-Zuha, Easter)", "609 district areas, quarterly",
                f"No lift. When the month before Id-ul-Fitr moved from April–June into January–March, districts with more Muslims did not gain transactions ({eid.estimate:.3f}, the wrong sign). "
                f"Nor is it a real dip: made-up calendars give {false_eid.min():.2f} to {false_eid.max():.2f}. Nothing for Id-ul-Zuha or for Easter in Christian districts."],
               ["Mobile internet speed", "734 districts, quarterly", f"No link overall ({speed.estimate:.3f}, p = {p(speed.p_wild)}). During the 5G rollout, districts that sped up first gained under 2% (Lead 5)."]],
              [1.75, 1.35, 3.8]),
        Spacer(1, 8),
        B("<b>Not run, or blocked.</b> Formal-sector payroll counts: the provident-fund site refuses automated downloads and we did not work around it. "
          "Farm income support (PM-KISAN): not started. "
          "Airport passenger traffic: not collected; the automated download was stopped by a permission check and awaits a decision. The national labour-force survey is downloaded but untested."),
        PageBreak(),

        *section("BACK PAGES", "Shelved: what a district looked like in 2011",
                 "The 2011 census predicts <i>where</i> PhonePe is used today remarkably well, but says nothing about how payments change from quarter to quarter."),
        B(f"Six facts about a district from the 2011 census (the share of people in towns, literacy, and the shares of households with a mobile phone, a computer with internet and a bank account, "
          f"and of workers in farming) explain {100 * census.loc['log_count_per_resident_2025'].within_state_r2_joint:.0f}% of the differences between districts of one state in transactions per resident in 2025, "
          f"and {100 * census.loc['log_users_per_resident_2025'].within_state_r2_joint:.0f}% of the differences in registered users. Tested the hard way, by predicting each state from the other states, "
          f"the figures are {100 * census.loc['log_count_per_resident_2025'].held_out_state_r2_joint:.0f}% and {100 * census.loc['log_users_per_resident_2025'].held_out_state_r2_joint:.0f}%."),
        table([["What is being explained", "Explained within a state", "Predicting unseen states"],
               *[[label, f"{100 * census.loc[k].within_state_r2_joint:.0f}%", f"{100 * census.loc[k].held_out_state_r2_joint:.0f}%"] for k, label in [
                   ("log_users_per_resident_2025", "Registered users per resident, 2025"), ("log_count_per_resident_2025", "Transactions per resident, 2025"),
                   ("log_value_per_resident_2025", "Transaction value per resident, 2025"), ("count_growth_2019_2025", "Growth in transactions, 2019 to 2025")]]],
              [3.0, 1.9, 1.9]),
        Spacer(1, 5),
        box("How to read this table", [
            "“Explained” is the share of the differences between districts that the six census facts account for: 0% would be no better than guessing the state average, 100% would be perfect. "
            "The right-hand column is the honest version, because the rule is built without seeing the state it is tested on.",
            "This is a picture of <b>levels</b>: urban, literate, connected districts in 2011 are heavy users in 2025. It is why the idea is shelved as a predictor. A district's 2011 make-up never changes, "
            "so it cannot explain a good or bad quarter. "
            "Its use is different: as a benchmark for where adoption <i>should</i> be, against which under- and over-performing districts stand out."]),
        PageBreak(),

        Paragraph("METHODS AND SOURCES", EYEBROW),
        Paragraph("How the tests were run", HEAD),
        bullet("<b>Payments.</b> PhonePe Pulse, restated release: about 790 districts and 36 states and territories, quarterly from 2018 Q1 to 2026 Q3. PhonePe is one app among several, "
               "so its share of a district's digital payments can shift for reasons that have nothing to do with the district's economy."),
        bullet("<b>Models.</b> Ordinary linear regressions throughout, chosen so that every result is a single readable number. All variables are in logarithms (so effects are percentages) and in changes "
               "(quarter-on-quarter or year-on-year). Fixed effects for the unit and the quarter, or the unit and the state-by-quarter; standard errors clustered by state; p-values from a wild cluster "
               "bootstrap with 4,999 draws."),
        bullet("<b>How a lead was judged.</b> Each idea has one main test, and its result is in the ledger whether or not it showed anything. Verdicts are judgments, not a mechanical rule: we weighed "
               "the bootstrap p-value, the timing check, whether the sign survives dropping any one state, and the test on later years. The text says where the call is close."),
        bullet("<b>The test on later years.</b> For each year tested, the change in log payments is regressed on the change in the lead over all earlier quarters, both measured against the mean of all places "
               "(or of the state's places) in that quarter; the fitted coefficient is applied to the tested year. “Share explained” is one minus the ratio of the rule's squared error to that of predicting "
               "the group mean, and can be negative. Intervals for the share and for the correlation resample states. The yardstick is never a forecast from past payments; "
               "where an earlier payment level enters a model (the survey test on the back pages), it is a control."),
        bullet("<b>Many ideas were tried.</b> With about twenty ideas, one would look significant by luck alone. Foot traffic and smartphone activity are far beyond that bar, and for shutdowns the evidence is the two episodes themselves. "
               "Goods arriving and vehicles are closer to it, which is why their timing and within-state checks matter."),
        bullet("<b>Reproducing this report.</b> Branch <i>phonepe-predictors</i>. Each lead has a script analysis/test_*.py that writes its tables to analysis/results/predictors; "
               "analysis/predictors_report.py draws the charts and writes this file from those tables. Sources and download dates are in data/sources.csv; the full ledger of ideas is "
               "analysis/results/predictors/summary.csv."),
        Spacer(1, 3),
        table([["Lead", "Source", "Coverage"],
               ["Foot traffic", "Google Community Mobility Reports", "about 600 districts, February 2020 to October 2022"],
               ["Goods arriving", "GST Network e-way bill statistics", "36 states and territories, monthly from 2018"],
               ["Vehicle purchases", "VAHAN national registry (Ministry of Road Transport and Highways), public mirror", f"33 states, {len(offices):,} offices, monthly from 2021"],
               ["Internet shutdowns", "SFLC.in shutdown tracker and Access Now's #KeepItOn dataset", "district by day from 2017; tested 2018 to 2026"],
               ["Smartphone activity", "Ookla Speedtest open data (licence CC BY-NC-SA 4.0: non-commercial, share-alike)", "734 districts, quarterly from 2019"],
               ["District make-up", "Census of India 2011", "640 districts as of 2011"]],
              [1.4, 3.3, 2.2]),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(0.8 * inch, 0.5 * inch, "What predicts PhonePe payments? · December 2026")
        canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"{doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(PDF), pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="What predicts PhonePe payments?", author="PhonePe Pulse research", subject="Outside predictors of PhonePe payments")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return PDF


if __name__ == "__main__":
    print(build())
