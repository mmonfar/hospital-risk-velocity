# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

- README: in a unit with very few reports the dashboard can wrongly say that days are missing; the measured rates are under Limitations.

## [2.4.1] - 2027-01-02

- Fixed: with a period of 30 or 60 days, a run of lost days that started before the period was not noticed, so the unit could read as calm. Lost days are now looked for in the whole log, also for a unit with no report at all in the period, which was not named on the whole-hospital card. `classify` takes it as the new optional argument `history`.
- README: a period needs 3 x window days, not about 2.
- Changed: the logo square has its brand size, and the left panel has the same style as the cardiac planner.
- Changed: on a phone the page shows one thing at a time. The answer fits the screen without scrolling and the chart has its own tab. On a laptop they stay side by side.
- Changed: nothing moves when you change tab, and the answer card has the same style as the cardiac planner.
- Changed: the page design now comes from one file shared by all the tools (`static/tool-page.css`). The **Settings** button is always at the foot of the left panel. On a phone one **Menu** button sits at the right of the logo, and the unit name is also the unit picker.
- Fixed: the logo is a drawing, so it looks the same in every browser.

## [2.4.0] - 2027-01-02

- Added: a Stress test tab. Eight events in made-up units, and how often the status changes, for a small and a busy unit. It shows what the page misses: after one death, 59% of small units and 78% of busy ones still look calm, because the status follows an average. Run it again with `python -m clinical_risk_dashboard.stress`. Nothing in the calculation changed.

## [2.3.2] - 2027-01-02

- Fixed: after an update the hosted demo kept old code in memory; the start file now loads changed code again.

## [2.3.1] - 2027-01-02

- Changed: the alert line says "Go and look now" instead of "Intervene now": an alarm asks for a look, it does not prove a cause.

## [2.3.0] - 2027-01-02

- Changed: whole days of lost reports no longer read as a calm unit. When a run of empty days that touches the judged window is too long to be chance for that unit on those weekdays, *Within tolerance* becomes *No data* and the page names the days. *Marginal* and *Outside* are kept, with the days named. Works for units with about 2 reports a day or more; see the limits in the README. If you call `classify` yourself, `daily` must now hold `Date` and `raw_level`, and the result has a new field, `missing`.
- Changed: with *No data*, the unit list shows "n/a", and the distance and trend are left out.
- Changed: the whole-hospital view names any single unit whose reports look lost.
- Changed: the page is one screen with one message, four facts with icons and one chart; causes and method moved to tabs, and the period, window and tolerance to Settings. Nothing in the calculation changed.
- Changed: colours, corners and label type now follow the mmonfar brand (ochre for watch, clay for alert, cream ground).
- Fixed: on a phone the top number of the chart scale lost its first digit ("00" for "100").
- Boxes on the page have an even border.
- Tests: the marginal line, the six-day trend, the sigma limit and the longest log are pinned.

## [2.2.0] - 2026-12-31

The engine now carries the same version number as the page. If you used the engine on your own incident log, run it again: earlier versions could lose reports without a message.

- Fixed: the trend chart was empty since the change to a trailing average (17 November). The first days have no trend value, and that blanked the line and the scale. They are now left out.
- Fixed: reports could be lost without a word. A harm level typed "i" or "I " scored nothing, so a death left the ward Within tolerance; small letters and spaces are now read, and any other level stops with an error. Reports with a clock time were dropped from the daily totals (18 of 432 points left in the test); the time is now ignored. Blank dates, dates given as text, missing scores and a sigma of 0 or less now stop with a clear message. The page shows made-up data only and is unchanged.
- Fixed: a unit was judged on the day of its own last report, shown as "now". A unit with a burst of reports followed by 25 days of silence still read Outside tolerance. The engine takes the start and end of the period (`calculate_risk_kinetics(..., start, end)`), and the page passes them for every unit.
- Docs: a rise that lasts becomes part of the normal range and stops showing; measured in `docs/evidence/lasting_rise.py`, stated in the README and in the "How the status is decided" card.
- Licensing: code is AGPL-3.0-or-later only; the commercial-licence offer is withdrawn for now.
- Docs: `docs/WEIGHTS.md` adds counts by harm category, tested after the results above: smoothed counts match or beat the score on single kinds of change. Corrects the page's earlier statement that this was not tested.
- Docs: `docs/WEIGHTS.md` shows squared and arithmetic weights side by side, with pros and cons, simulated false-alarm numbers and two monitors run together. Default weights unchanged. README: two statements corrected. Larger-run check added (20 times the runs, new seed): orderings held; false-alarm figure of the smoothed charts less exact than first shown.
- Engine: the trend line is a trailing moving average (no line before a full window). The limit is mean + sigma x daily sd / sqrt(window) and the status z uses the same scale, so the line is over the limit exactly when the status says Outside. A status needs 3 x window days. See docs/FINDINGS.md in the clinical-platform dashboard.

## [2.1.0] - 2026-10-31
- New page design: left unit list with risk (sigma), header selectors (unit, period, window, tolerance), four KPI cards, trend chart with limit and "Now" marker, action card with a "Why" line, drivers, and a "How the status is decided" card.
- Momentum card fixed: it now shows "Latest day" and "trend" as two lines, so it no longer says "decreasing" beside a chart that climbed.
- Status card gives the reason (for example "Raised by the trend: it rose 6 days in a row").
- Page rebuilt on `view.py` and `static/style.css` (no Plotly); `charts.py` and the bundled brand folder removed. The `src/` package layout of 2.0.0 is kept.
- Test suite is now 228 tests (dashboard and engine), merged with the 2.0.0 engine tests.
- Requirements: Streamlit 1.64 or newer, pandas, numpy. Plotly no longer needed.
- Font (Plus Jakarta Sans, SIL OFL) bundled; no network call at run time.
- README: new screenshots (desktop 1440 px and phone 390 px).

## [2.0.0] - 2026-10-06

The first version stays available under the tag `v1-final`; this release supersedes it.

### Why

| First version | Problem | 2.0.0 |
|---|---|---|
| Days with no incidents were dropped from the series | The x axis was not calendar-linear. Gaps were squeezed out, and the mean, control limit, velocity and acceleration were per day with a report, not per calendar day | The series is reindexed to a complete daily calendar and an empty day counts as zero |
| The status looked only at the latest day | A unit whose trend had risen for days could read "Within tolerance" because the latest day happened to be normal | A rising-trend rule (the smoothed trend rose on each of the last 6 days) raises "Within tolerance" to "Marginal variance". It never lowers a status or overrides "Outside tolerance". The 6-day run is a run-chart convention, not yet sourced |
| The "Risk momentum" card used the latest acceleration only | It could read "Decreasing" while the trend line was still rising | The card says it describes the latest day and shows the trend state beside it; a cooling latest day on a rising trend is shown in amber, not teal |
| The data were a bundled file | The data had to be vetted and could not be varied | Data are generated from a fixed seed by `generate_incidents`, so every run is reproducible |

### Added
- Rising-trend check and marker on the chart.
- Test suite: engine (harm scores, kinetics, calendar and trend rule) and app (Streamlit AppTest, status and momentum presentation, 162 status cases across units, windows and tolerance modes).
- Installable package (`pip install -e .`) with the engine `risk_kinematics` and the app `clinical_risk_dashboard`.
- Bundled light theme and two fonts (SIL Open Font License 1.1); no external font service.
- Licence pack (AGPL-3.0-or-later, commercial licence on request, CC BY-NC content), disclaimer, independence and data notice, AI-use line.

### Changed
- Status labels use text first; colour only reinforces them. No emoji in body text.
- Directive wording is neutral and states the evidence ("the trend has risen for 6 days in a row").
- README describes the current tool, its method, parameters and limitations.

### Removed
- Root modules `risk_engine.py`, `ui_styles.py` and the bundled CSV file (replaced by the packaged engine, app and generator).

## [1.0.0]
- First release: harm levels, risk velocity and acceleration, sigma tolerance, Streamlit portal.
