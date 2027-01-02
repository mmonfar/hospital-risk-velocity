# Hospital Risk Velocity

[![Watch the 43-second teaser video](docs/media/teaser_poster.png)](docs/media/teaser.mp4)

A 43-second teaser: how a daily harm score, a 7-day average and a limit line work, and how often the default alarm rings in a simulated calm ward.

Video licence: CC BY-NC 4.0. Synthetic data. Not a medical device.

Clinical risk dashboard: turns a log of incident reports into a daily harm score, and shows its velocity and acceleration, a control limit and a rising-trend check.
**Status: Prototype · synthetic data · not a medical device.**

---

## What it does

A total count of incidents can miss a change in severity: the same number of reports can carry more harm. This dashboard scores each incident by harm level, adds the scores up per calendar day, and then asks three questions of that daily series: is the latest day unusually high, is the trend line rising, and is the rise speeding up?

The first screen fits a laptop or a phone without scrolling. It has one message and one chart:

- **Answer**: the status (*Within tolerance*, *Marginal variance*, *Outside tolerance* or *No data*), one action in a few words, and the reason in one line (for example "Raised by the trend: it rose 6 days in a row").
- **Four facts**: distance to the limit, the trend with the latest day beside it (so a cooling latest day is never read as all clear while the trend still rises), number of reports, and main cause.
- **Chart**: the average harm score with its limit and a "Now" marker.

Three more tabs hold the rest: **Causes** (share of harm by category), **Stress test** (what the status does when something unusual happens) and **Method** (how the status is decided). The unit is picked in the left list, or on a phone by pressing its name. **Settings**, at the foot of the left panel, holds the period, the averaging window (3, 7 or 15 days) and the tolerance (1, 2 or 3 sigma).

The data are generated, not loaded: a seeded generator (`clinical_risk_dashboard.sample_data.generate_incidents`) produces 90 days of synthetic incident reports for five units and five categories, with a surge of medication events in one unit over the last 14 days so the dashboard has a signal to find.

## How to run

Python 3.11 or newer.

```bash
git clone https://github.com/mmonfar/hospital-risk-velocity.git
cd hospital-risk-velocity
python -m venv .venv
.venv/bin/pip install -e ".[dev]"        # Windows: .venv\Scripts\pip install -e ".[dev]"
.venv/bin/streamlit run app.py          # run from the repository root
.venv/bin/pytest                          # optional: the test suite (342 tests)
```

Everything installs from PyPI (numpy, pandas, streamlit). The theme and its font are bundled, so the app needs no other folder or external service.

## What it looks like (v2.3.0)
Desktop (1440 px):

![Risk early warning dashboard, desktop view](docs/screenshots/app_v2_1440.png)

Phone (390 px):

![Risk early warning dashboard, phone view](docs/screenshots/app_v2_390.png)

The page opens on the unit with the highest risk. Each card says in words what it shows. The status card gives the reason in one line. The Momentum card shows the latest day and the trend side by side, so the two never contradict each other.

## The method in brief

1. **Harm score.** Each incident has a harm level A to I (NCC MERP categories, A = no error, I = death). Its weight is the square of its ordinal position (A = 1, B = 4, ... I = 81), so severe events dominate a daily sum.
2. **Daily series, calendar-linear.** Weighted scores are summed per day. Days are reindexed to the complete calendar of the selected period, the same for every unit, and a day with no events counts as zero. A unit that has been quiet for weeks is so judged on the last day of the period, not on the day of its last report. The x axis is therefore linear in calendar time, and every mean, limit and rate is per calendar day, not per day with a report.
3. **Velocity and acceleration.** The daily score is smoothed with a trailing moving average over the chosen window `w` (no line before a full window; trailing is a choice by logic, not from a source). Velocity is the difference of the smoothed series over `w` days divided by `w`; acceleration is the same operation on velocity. The first 3 x `w` days have no complete row, so a shorter period reads *No data*.
4. **Control limit and status.** Mean and standard deviation are taken from the daily scores over the selected period. The limit for the `w`-day average is mean + sigma x sd / sqrt(`w`) (our algebra from NIST/SEMATECH e-Handbook 6.3.2.4 and SAS/QC EWMACHART; at 7 days and 2 sigma that is mean + 0.76 daily sd). The latest complete smoothed value gives a z-score on that same scale, so the chart line is over the limit exactly when z is above sigma: above the chosen sigma is *Outside tolerance*, above 0.7 x sigma is *Marginal variance*, otherwise *Within tolerance*.
5. **Rising-trend rule.** If the smoothed trend line rose on each of the last 6 days, a status that would read *Within tolerance* is raised to *Marginal variance*. The trend can raise a status to Marginal only; it never lowers a status and never overrides *Outside tolerance*. The 6-day run is a run-chart convention from general statistical process control practice. It is not yet tied to a published source.
6. **Lost reports.** A day with no report counts as zero, so reports lost in an export would look like a calm unit. A run of two or more empty days that touches the judged window is called lost when its chance is below 1 in 1,000, with each day taken at the unit's own share of empty days for that weekday (a unit closed at weekends is not flagged for them). *Within tolerance* then becomes *No data* and the page names the longest such run. Days before the first report and other runs already judged lost are left out of the unit's history. A warning is never removed.
7. **Momentum card.** The latest complete day's acceleration is labelled *Increasing* above +0.01, *Decreasing* below -0.01 and *Flat* in between. This is a display cut-off. The card states that it describes the latest day and shows the 6-day trend state next to it.

## Parameters

| Parameter | Value | Where | Status |
|---|---|---|---|
| Harm weights | square of the ordinal position of level A to I (1 to 81) | `risk_kinematics.harm` | Design choice; compared with arithmetic weights in [`docs/WEIGHTS.md`](docs/WEIGHTS.md) |
| Kinetic window | 3, 7 or 15 days (default 7) | page selector | User input |
| Tolerance mode | 1, 2 or 3 sigma (68%, 95%, 99.7%; default 2) | page selector | User input; normal-curve labels, not false-alarm rates |
| Marginal band | above 0.7 x sigma | `risk_kinematics.kinetics` | Convention, not sourced |
| Rising-trend run | 6 consecutive rising days | `TREND_RUN_DAYS` | Used in published run-chart rules (Carey: 6 or more), but [Anhøj 2015](https://doi.org/10.1371/journal.pone.0121349) finds trend tests add false alarms and little else |
| Lost-report run | chance below 1 in 1,000 | `GAP_CHANCE` | Our own choice, no source found; measured in [`docs/evidence/lost_days.py`](docs/evidence/lost_days.py) |
| Momentum cut-off | +/- 0.01 acceleration | `presentation.MOMENTUM_DEADBAND` | Display threshold |
| Synthetic data | seed 7, 90 days, about 5.5 reports a day plus a 14-day surge | `sample_data` | Synthetic |

## Limitations

- Prototype on synthetic data. It has not been validated against real incident data and gives no forecast. Warning performance has been tested in simulation only: in a stable simulated ward at 2 sigma, an *Outside tolerance* alarm comes about every 80 days and any alert about every 32 days ([`docs/WEIGHTS.md`](docs/WEIGHTS.md)).
- The harm weights, the 0.7 x sigma band and the 6-day run are conventions, not calibrated or sourced values.
- A single daily total is sensitive to reporting volume: more reporting (not more harm) raises the score. Reporting culture is not modelled.
- One severe report does not always change the status, because the status follows an average. In made-up units with one death on the last day, 59% of small units (1.1 reports a day) and 78% of busy ones (5 a day) still read *Within tolerance* ([`stress.py`](src/clinical_risk_dashboard/stress.py), 1,000 units each). Look at every severe report yourself. The events of the Stress test tab: one death on the last day; twice the reports for two weeks; two weeks with harm D to G only; a slow rise to twice as many over 60 days; five days with no reports; twice the reports with half of the last week not in yet; a week with four times the reports, the extra ones without harm. Their sizes are our choice.
- Mean and standard deviation come from the selected period itself, so a rise that lasts becomes the new normal and stops showing. In a simulated ward (90 days, 2 reports a day, 2 sigma) where reports tripled and stayed there, the status read *Outside tolerance* in 81% of runs after 14 days, 50% after 30 days and 12% after 60 days; for a doubling 39%, 24% and 9% ([`docs/evidence/lasting_rise.py`](docs/evidence/lasting_rise.py)). "Within tolerance" does not mean that the level is acceptable.
- The latest complete day is the one judged; periods shorter than 3 x window days return *No data*.
- Lost reports are noticed only in units that report often. In 400 simulated units per row with 4 of the last 5 days lost after the report rate had doubled, the status still read *Within tolerance* in none at 3 or more reports a day, in 4% at 2 a day and in 97% at 1 a day. A whole lost week at 1 a day was noticed in 80%. In a unit open on weekdays only, a lost working week at 1 a day was noticed in 25%, and in all of them from 2 a day. With nothing lost, *No data* appeared wrongly in up to 1.5% of units. Single lost reports are never noticed, and in a log shorter than about four weeks two gaps close together can hide each other.
- Near-zero variation gives an unstable z-score.
- **Very few reports can look like lost days.** In a unit with very few reports, the dashboard can say that days are missing when none are. In simulated steady units (90 days, 400 logs each) this happened in 23% of logs with 0.05 reports a day, 2% with 0.2, and 0.5% with 0.5 or 1.0. Check the log before acting on that message.

## Project layout

```
src/risk_kinematics/           engine: harm scores, velocity, acceleration, control limit, status, trend rule
src/clinical_risk_dashboard/   Streamlit page, HTML parts (view.py), words and colours (presentation.py),
                               seeded synthetic data generator, stylesheet and font (static/)
tests/engine/                  engine tests
tests/app/                     page, presentation, view and data tests (synthetic data only)
```

## Licence

Code is licensed under **AGPL-3.0-or-later** (see [`LICENSE`](LICENSE)). Non-code content is under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Details in [`LICENSING.md`](LICENSING.md). The two bundled fonts keep their own SIL Open Font License 1.1 (`src/clinical_risk_dashboard/brand/fonts/OFL.txt`).

## Disclaimer

Research and demonstration software. Not a medical device and not intended for clinical decision-making, diagnosis or treatment. Provided "as is", without warranty of any kind; the author accepts no liability for any use. Uses synthetic data only.

Built with AI assistance (Claude); all code and claims reviewed by the author. See [`LICENSE`](LICENSE) for the full warranty terms.

## Independence and data notice

**Independence and data notice.** This is a personal project, developed independently in my own time and on my own equipment. It is not affiliated with, endorsed by, or representative of my employer or any other organisation. It contains no employer data, systems, code or confidential information. All data in this repository is synthetic or fictitious, and any resemblance to real patients, staff or events is coincidental. Views are my own.

## Author

Built by Martin Monteagudo Farina. More open hospital tools and contact: [mmonfar.com](https://mmonfar.com/)
