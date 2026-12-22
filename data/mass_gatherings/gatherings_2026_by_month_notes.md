Notes for gatherings_2026_by_month.csv
Compiled 22 December 2026 from public web pages. 34 rows, 11 of them tier 1.
No payment data of any kind was opened while compiling this list.

HOW I SEARCHED

- Web search for each candidate ("<event> 2026" plus words like "concludes", "lakh devotees",
  "administration"), then opened the most promising result with a page reader and took the dates
  and figures from the opened page. No curl, no archives, no caches, no mirrors.
- Preferred sources, in order: News On AIR (Akashvani) and government tourism or district pages,
  then wire copy (PTI, IANS, UNI) carried by newspapers, then regional newspapers.
- A date or a number is in the CSV only if it was on a page I opened. Where I saw something only
  in search-result text, the note column says so and the figure is not in the attendance column.
- About 40 minutes of work. Several candidates were not reached; they are listed below.

HOW TO READ SOME COLUMNS

- attendance is whatever the source stated: sometimes a closing count, sometimes a running total
  a few days before the end, sometimes a pre-event expectation, sometimes one day only. The
  attendance_basis column says which. Counts at Indian pilgrimages are usually counts of visits
  and can include the same person more than once.
- Where a source gave a range ("8 to 9 lakh") the lower bound is recorded.
- main_month is the month with most of the event's days. Where the biggest single day fell in a
  different month, or two months tie, the note says so.
- tier uses the one-million rule in every case except Gangotri and Yamunotri, which are tier 1
  because each figure exceeds the population of Uttarkashi district (330,086 in the 2011 census,
  https://en.wikipedia.org/wiki/Uttarkashi_district). For the tier 2 rows that have a figure
  (Puri, Anantnag, Kamrup Metropolitan, Tirupati, Varanasi, Mathura Janmashtami) I judged the
  figure to be below the district's population from 2011 census numbers I remember, not from an
  opened page. All of those districts have well over a million people, so the call is not close.
- visitors_from_outside is "yes" only when an opened page says the crowd came from other states,
  across the country or abroad. "unclear" means the opened page was silent, even for pilgrimages
  that are obviously national (Amarnath, Tirumala).

CANDIDATES DROPPED

- Machail Yatra (Kishtwar): start sourced (28 July, after a weather delay, Deputy Commissioner
  quoted by Kashmir Life) but no opened page gave the closing date or a 2026 count.
- Shrikhand Mahadev Yatra: not searched; ran out of time.
- Mysuru Dasara, Durga Puja, Kullu Dussehra: fall in October 2026 (Vijayadashami on 20 October
  according to search-result text), outside the window.
- Tirumala Navaratri Brahmotsavam: October 2026, outside the window (the September one is in).
- Onam: statewide, no single host district. The Nehru Trophy Boat Race (22 August, Alappuzha) is
  included as the one Onam-season gathering I could date. Thrissur Pulikali and the
  Thripunithura procession were not found.
- Urs gatherings: no Urs with 2026 dates in the window was found. A search for the Piran Kaliyar
  Urs (Haridwar district) returned only older years.
- Sammed Shikharji and other Jain gatherings: not searched; ran out of time.
- Pushkaralu (river festival) in 2026: not searched; ran out of time.
- Nashik Simhastha preparatory events: not searched; ran out of time.
- Nag Panchami fairs: no separate fair verified. Nag Panchami was on 17 August (search-result
  text) and coincided with the third Sawan Monday, which the Varanasi and Ujjain rows cover.
- Hemkund Sahib (Chamoli): count found (240,499 to 10 August) but no opening date; mentioned in
  the Badrinath note instead of getting a row.
- Hyderabad Ganesh immersion, Kheer Bhawani fair, Muharram processions, Kharchi Puja, Tarnetar
  fair, Pitru Paksha fair at Gaya (starts at the very end of September): not searched.

SITES THAT REFUSED OR FAILED

Refusals (I stopped using the site):
- thestatesman.com: HTTP 403.
- deccanherald.com: HTTP 403.

Failures that were not refusals (I used other sources instead):
- theprint.in: no response within 30 seconds on two pages.
- latestly.com: HTTP 502 on two pages.
- ddnews.gov.in: connection reset on one page.
- prabhatkhabar.com: HTTP 410 (gone) on two pages.
- dailyexcelsior.com: a "?p=" link led to the home page, not the article.

DOUBTS ABOUT PARTICULAR ROWS

- Kanwar Yatra, Haridwar: the start date (30 July) is derived, not stated: the closing report
  calls 10 August the 12th day, and another page says Sawan began on 30 July. The 4.44 crore is a
  count of departures up to the evening before the last day.
- Rath Yatra, Puri: only the main day is dated. The return procession about nine days later was
  not verified. The figure is the lower end of "8 to 9 lakh".
- Amarnath: one combined figure for both routes; it sits on the Anantnag row and the Ganderbal
  row is blank. If the analysis needs Ganderbal's tier, a route-wise split has to be found.
- Shravani Mela, Deoghar: the tourism listing says 31 July, the Sawan month began 30 July; I used
  30 July. The 55 lakh is a running total four days before the close.
- Shravani Mela, Sultanganj: no opened page gives Sultanganj's own 2026 dates; the row borrows
  the dates of the same fair at Deoghar. Weakest-sourced row in the file.
- Pandharpur: dated to the final day (25 July). The walk itself ran 7 to 25 July across other
  districts. No number.
- Kedarnath and Badrinath: the figures cover the whole season to mid-November, beyond the study
  window; the counts to 10 August are in the notes. main_month = 5 is a convention, because the
  season covers seven months and I found no monthly split.
- Gangotri and Yamunotri: end_date is blank (closing dates not found on an opened page) and the
  figures are part-season counts to 10 August. Both rows are the same district.
- Chithirai festival, Madurai: the 10 lakh is a pre-event expectation that sits exactly on the
  tier line. Most days are in April; the biggest day was 1 May.
- Ganesh festival: no count of people for Mumbai or Pune. Mumbai is entered twice, once for each
  of its two districts. Pune's start date comes from a Mumbai page.
- Baisakhi (Talwandi Sabo) and Ramdevra: dates come from government tourism calendar listings,
  not from reports that the event took place.
- Mahakal Sawari, Ujjain and Bonalu, Hyderabad: dates come from schedules published before the
  events. For Bonalu most days are in July but the main events were in August.
- Kashi Vishwanath: the 4 lakh is one day (first Monday), from a headline with no named source.
- Janmashtami, Mathura: the 5 lakh is a pre-event expectation.
- Rajgir Malmas Mela: the attendance (2.19 crore) is the officials' figure for the previous fair,
  which I take to be 2023; attendance_year says 2023. A 2026 headline of about four crore was
  seen only in search results and the page was gone. May and June tie at 15 days each.
- Ambaji: the 34 lakh is a running total at day 5 of 7, reported second-hand.
- Mudiya Purnima, Govardhan: only the procession day (29 July) is sourced; the fair is longer.
- Purushottam Maas in Braj (Mathura): the 6.5 crore is a police total of visits across several
  sites over a month and very likely counts people more than once. It recurs only about every
  three years. May and June tie at 15 days each.
- Rajgir and the Braj season exist only because 2026 had an extra lunar month (17 May to 15
  June). The same extra month pushed every Hindu-calendar event after it about three weeks later
  than in 2025.
