"""Festival dates and each quarter's share of the days leading up to them, 2017 to 2026.

Input: `data/festival_calendar/raw/transcribed_holidays.csv`, typed by hand from page 4
(Annexure I) of the ten scanned holiday circulars that `fetch_festival_calendar.py` saves
beside it. The circulars print the weekday next to every date, so a mistyped date is caught
here: each date must fall on its printed weekday. Dates are those scheduled the summer before;
a festival set by the moon can be observed a day either side.

Writes `festivals.csv` (one row per festival and year; Easter Sunday is Good Friday plus two
days) and `quarter_exposure.csv`: for each calendar quarter and festival, the share of the
days up to and including the festival that fall in the quarter. The run-up is 30 days for
Id-ul-Fitr (the month of Ramadan) and Diwali, and 14 days for the others. A quarter that
holds the whole run-up has exposure 1; one that holds none has 0.
"""

import pandas as pd
from prepare_pulse import DATA

FOLDER = DATA / "festival_calendar"
FESTIVALS = {  # name in the circular: (column name, community it is tested against, days of run-up)
    "Id-ul-Fitr": ("eid_al_fitr", "muslim", 30),
    "Id-ul-Zuha (Bakrid)": ("eid_al_adha", "muslim", 14),
    "Muharram": ("muharram", "muslim", 14),
    "Milad-un-Nabi": ("milad_un_nabi", "muslim", 14),
    "Good Friday": ("good_friday", "christian", 14),
    "Christmas Day": ("christmas", "christian", 14),
    "Holi": ("holi", "hindu", 14),
    "Dussehra": ("dussehra", "hindu", 14),
    "Diwali (Deepavali)": ("diwali", "hindu", 30),
    "Guru Nanak's Birthday": ("guru_nanak_birthday", "sikh", 14),
}


def main():
    raw = pd.read_csv(FOLDER / "raw" / "transcribed_holidays.csv", parse_dates=["date"])
    assert raw.groupby("year").holiday.nunique().eq(len(FESTIVALS)).all() and set(raw.holiday) == set(FESTIVALS)
    assert raw.date.dt.year.eq(raw.year).all()
    printed = raw.dropna(subset=["weekday_printed"])
    wrong = printed[printed.date.dt.day_name() != printed.weekday_printed]
    assert wrong.empty, wrong
    f = raw.assign(festival=raw.holiday.map(lambda h: FESTIVALS[h][0]), community=raw.holiday.map(lambda h: FESTIVALS[h][1]),
                   run_up_days=raw.holiday.map(lambda h: FESTIVALS[h][2]))
    easter = f[f.festival.eq("good_friday")].assign(festival="easter", date=lambda x: x.date + pd.Timedelta(days=2), holiday="Easter Sunday (Good Friday plus two days)")
    assert easter.date.dt.day_name().eq("Sunday").all()
    f = pd.concat([f, easter]).sort_values(["date", "festival"], ignore_index=True)
    f["quarter"] = f.date.dt.quarter
    f[["year", "festival", "holiday", "community", "date", "quarter", "run_up_days", "source_file", "page"]].to_csv(FOLDER / "festivals.csv", index=False)

    days = pd.concat([pd.DataFrame({"festival": r.festival, "day": pd.date_range(end=r.date, periods=r.run_up_days), "share": 1 / r.run_up_days})
                      for r in f.itertuples()])
    days["year"], days["quarter"] = days.day.dt.year, days.day.dt.quarter
    grid = pd.MultiIndex.from_product([range(2017, 2027), range(1, 5)], names=["year", "quarter"])
    wide = days.groupby(["year", "quarter", "festival"]).share.sum().unstack("festival").reindex(grid).fillna(0).round(4)
    wide = wide[wide.index.get_level_values("year") >= 2017]
    wide.reset_index().to_csv(FOLDER / "quarter_exposure.csv", index=False)
    print(f.groupby("festival").quarter.agg(lambda q: sorted(set(q))).to_string())
    print(wide[["eid_al_fitr", "eid_al_adha", "easter", "diwali"]].loc[2018:].to_string())


if __name__ == "__main__":
    main()
