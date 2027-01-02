"""HTML parts of the page (design v2). Pure functions: engine values in, HTML text out.

No number is computed here beyond layout (pixel positions, shares of a total). Every
figure shown comes from ``risk_kinematics`` through ``presentation`` or the app.
"""

import base64
import math
from html import escape
from pathlib import Path
from typing import cast

import pandas as pd
from risk_kinematics import StrategicStatus, Tolerance

from clinical_risk_dashboard import presentation, stress

_STATIC = Path(__file__).resolve().parent / "static"

_TONE = {  # status colour -> CSS tone letter
    presentation.RED: "r",
    presentation.AMBER: "w",
    presentation.TEAL: "t",
}


WORDMARK = _STATIC / "wordmark.svg"  # the same file in every mmonfar tool


def stylesheet() -> str:
    """The shared page design, then this tool's own rules, with the local font embedded (no CDN, no network)."""
    font = (_STATIC / "fonts" / "PlusJakartaSans-Variable.woff2").read_bytes()
    css = "".join((_STATIC / f).read_text(encoding="utf-8") for f in ("tool-page.css", "style.css"))
    label = (_STATIC / "fonts" / "SpaceGrotesk-Variable.woff2").read_bytes()
    css = css.replace("{{LABEL_FONT_B64}}", base64.b64encode(label).decode("ascii"))
    return css.replace("{{FONT_B64}}", base64.b64encode(font).decode("ascii"))


def tone(colour: str) -> str:
    return _TONE.get(colour, "n")


def sigma_text(z: float) -> str:
    return "n/a" if not math.isfinite(z) else f"{z:.2f}"


def status_sigma(status: StrategicStatus) -> str:
    """The unit's sigma with its sign, "n/a" when there is no data to judge."""
    if status.tolerance is Tolerance.NO_DATA:
        return "n/a"
    return f"{sigma_text(status.z_score)} σ"


def nav_units_title_html() -> str:
    return '<div class="mm-pane-label">Units now</div>'


def header_html(scope: str) -> str:
    return (
        '<div class="rw rw-head">'
        f'<h1 class="rw-h1">{escape(scope)}</h1>'
        '<div class="rw-quiet"><span>Synthetic data.</span> <span>Not a medical device.</span></div></div>'
    )


_ICONS = {  # 24 px line icons, drawn in the text colour
    "r": '<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4.5M12 17.4v.1"/>',
    "w": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.5l3.5 2"/>',
    "t": '<circle cx="12" cy="12" r="9"/><path d="M8 12.3l2.8 2.8L16 9.5"/>',
    "n": '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.7.3-1 .8-1 1.6M12 16.9v.1"/>',
    "reports": '<path d="M6 3h8l4 4v14H6z"/><path d="M9 11h6M9 15h6"/>',
    "distance": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-6"/>',
    "up": '<path d="M4 17l6-6 4 4 6-8"/><path d="M15 7h5v5"/>',
    "down": '<path d="M4 7l6 6 4-4 6 8"/><path d="M15 17h5v-5"/>',
    "flat": '<path d="M4 12h16"/><path d="M16 8l4 4-4 4"/>',
    "cause": '<path d="M5 20V10M12 20V4M19 20v-7"/>',
}


def icon(name: str) -> str:
    return f'<svg class="rw-i" viewBox="0 0 24 24" aria-hidden="true">{_ICONS[name]}</svg>'


def _fact(name: str, value: str, label: str) -> str:
    return (
        f'<div class="rw-fact">{icon(name)}<span>{escape(label)}</span>'
        f'<span class="v">{escape(value)}</span></div>'
    )


def answer_html(
    *,
    n_reports: int,
    period_days: int,
    status: StrategicStatus,
    sigma: float,
    view: presentation.StatusView,
    reason: str,
    momentum: presentation.MomentumLines,
    hot_unit: str,
    hot_category: str,
) -> str:
    """The one message of the page: what to do, why in one line, then four facts."""
    t = tone(view.colour)
    chip = {"r": "Alert", "w": "Watch", "t": "Stable"}.get(t, "")
    label = view.label.capitalize()
    way = next((k for w, k in (("rising", "up"), ("falling", "down")) if w in momentum.trend), "flat")
    trend_name, trend_word = momentum.trend.split(": ")  # "7-day trend: rising"
    facts = []
    if status.tolerance is not Tolerance.NO_DATA:
        facts = [
            _fact("distance", status_sigma(status), f"Now (limit {sigma:g}\u00a0σ)"),
            _fact(way, trend_word, f"{trend_name} ({momentum.day.lower()})"),
        ]
    facts.append(_fact("reports", f"{n_reports:,}", f"Reports in {period_days} days"))
    if hot_unit != "N/A":
        facts.append(_fact("cause", hot_category, f"Main cause ({hot_unit})"))
    return (
        f'<div class="rw-card rw-act {t}">'
        f'<div class="rw-chip {t}">{icon(t)}{escape(f"{chip}: {label.lower()}" if chip else label)}</div>'
        f'<div class="rw-dir">{escape(view.directive)}</div>'
        f'<div class="rw-ctx">{escape(reason.replace(" σ", chr(160) + "σ"))}</div>'
        f'{"".join(facts)}</div>'
    )


def _nice_max(value: float) -> float:
    if not math.isfinite(value) or value <= 0:
        return 10.0
    step = 10 ** math.floor(math.log10(value))
    for m in (1, 2, 2.5, 5, 10):
        if m * step >= value:
            return m * step
    return 10 * step


def _date_ticks(dates: pd.Series, count: int) -> list[tuple[int, str]]:
    """First day, month starts in between, last day; thinned so labels never touch."""
    n = len(dates)
    marks = [(0, _short(dates.iloc[0]))]
    for i in range(1, n - 1):
        if dates.iloc[i].day == 1:
            marks.append((i, _short(dates.iloc[i])))
    marks.append((n - 1, _short(dates.iloc[-1])))
    min_gap = max(1, n // (count + 1))
    kept = [marks[0]]
    for m in marks[1:-1]:
        if m[0] - kept[-1][0] >= min_gap and (n - 1) - m[0] >= min_gap:
            kept.append(m)
    kept.append(marks[-1])
    return kept


def _short(ts: pd.Timestamp) -> str:
    return f"{ts.day} {ts:%b}"


def trend_svg(
    daily: pd.DataFrame,
    ucl: float,
    z: float,
    sigma: float,
    scope: str,
    *,
    w: int,
    h: int,
    fs: int,
    pad: tuple[int, int, int, int],
) -> str:
    """The hero chart: one trend line, dashed limit, amber watch zone above it, Now dot.

    Vector parts carry classes (zone, limit, trend) so the risk video can reuse them.
    """
    smooth = [float(v) for v in daily["smooth"]]
    n = len(smooth)
    # The first days have no value until the window is full: they are left out of the line and the scale.
    drawn = [(i, v) for i, v in enumerate(smooth) if math.isfinite(v)]
    if len(drawn) < 2:
        return '<div class="rw-st">Not enough days to draw a trend.</div>'
    left, right, top, bottom = pad
    pw, ph = w - left - right, h - top - bottom
    ymax = _nice_max(max(max(v for _, v in drawn) * 1.15, ucl * 1.5))

    def x(i: int) -> float:
        return left + pw * i / (n - 1)

    def y(v: float) -> float:
        return top + ph * (1 - min(max(v, 0.0), ymax) / ymax)

    label = f"{scope} trend of harm-weighted incident score against the {sigma:g} sigma limit"
    o = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{escape(label)}">']
    for v in (0, ymax / 2, ymax):
        o.append(
            f'<line x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
            'stroke="#ECEEED" stroke-width="1"/>'
            f'<text x="{left - 10}" y="{y(v) + 4:.1f}" text-anchor="end" font-size="{fs}" '
            f'fill="#5F6E75">{v:g}</text>'
        )
    ticks = _date_ticks(cast(pd.Series, daily["Date"]), 3 if w < 500 else 4)
    for idx, text in ticks:
        anchor = "end" if idx == n - 1 else ("start" if idx == 0 else "middle")
        o.append(
            f'<text x="{x(idx):.1f}" y="{h - 6}" text-anchor="{anchor}" font-size="{fs}" '
            f'fill="#5F6E75">{escape(text)}</text>'
        )
    ly = y(ucl)
    o.append(
        f'<rect class="zone" x="{left}" y="{top}" width="{pw}" height="{ly - top:.1f}" '
        'fill="#8F6215" opacity=".07"/>'
        f'<line class="limit" x1="{left}" x2="{w - right}" y1="{ly:.1f}" y2="{ly:.1f}" '
        'stroke="#17242B" stroke-opacity=".6" stroke-width="1.5" stroke-dasharray="6 5"/>'
        f'<text x="{left + 8}" y="{ly - 8:.1f}" font-size="{fs + 1}" font-weight="700" '
        f'fill="#17242B" fill-opacity=".8">Limit {ucl:.0f} ({sigma:g}σ)</text>'
    )
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in drawn)
    o.append(
        f'<polyline class="trend" points="{pts}" fill="none" stroke="#008080" '
        'stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    ex, ey = x(drawn[-1][0]), y(drawn[-1][1])
    o.append(
        f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="10" fill="#008080" opacity=".16"/>'
        f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="5.5" fill="#008080" stroke="#fff" '
        'stroke-width="2"/>'
    )
    if math.isfinite(z):
        o.append(
            f'<text x="{ex - 16:.1f}" y="{top + fs + 6:.1f}" text-anchor="end" '
            f'font-size="{fs + 1}" font-weight="700" fill="#008080">Now: {z:.2f} σ</text>'
        )
    o.append("</svg>")
    return "".join(o)


def now_html(
    *,
    answer: str,
    daily: pd.DataFrame,
    ucl: float,
    status: StrategicStatus,
    sigma: float,
    scope: str,
    window: int,
) -> str:
    """The first screen: the answer on the left, the one chart on the right (laptop)."""
    z = math.nan if status.tolerance is Tolerance.NO_DATA else status.z_score
    desktop = trend_svg(daily, ucl, z, sigma, scope, w=560, h=378, fs=14, pad=(40, 10, 12, 28))
    return (
        f'<div class="rw rw-now">{answer}'
        f'<div class="rw-card rw-hero beside"><div class="rw-t">Harm score, {window}-day average</div>'
        f'<div class="rw-chart">{desktop}</div></div></div>'
    )


def trend_html(
    *,
    daily: pd.DataFrame,
    ucl: float,
    status: StrategicStatus,
    sigma: float,
    scope: str,
    window: int,
) -> str:
    """The same chart alone in its own tab, drawn for a phone."""
    z = math.nan if status.tolerance is Tolerance.NO_DATA else status.z_score
    phone = trend_svg(daily, ucl, z, sigma, scope, w=340, h=300, fs=14, pad=(40, 10, 12, 28))
    return (
        f'<div class="rw"><div class="rw-card rw-hero alone"><div class="rw-t">Harm score, {window}-day average</div>'
        f'<div class="rw-chart">{phone}</div></div></div>'
    )


def causes_html(*, shares: list[tuple[str, float]], scope: str, period_text: str) -> str:
    if shares:
        top_name, top_share = shares[0]
        title = f"{top_name} is {top_share * 100:.0f}% of the harm score"
        top = shares[0][1] or 1.0
        bars = "".join(
            f'<div class="rw-drv"><span class="n">{escape(name)}</span>'
            f'<span class="rw-bar"><i style="width:{share / top * 100:.0f}%;'
            f'background:{"#008080" if j == 0 else "#BBDBD8"}"></i></span>'
            f'<span class="v">{share * 100:.0f}%</span></div>'
            for j, (name, share) in enumerate(shares)
        )
    else:
        title, bars = "No incidents in this period", ""
    return (
        '<div class="rw"><div class="rw-card">'
        f'<div class="rw-t">{escape(title)}</div>'
        f'<div class="rw-st">Share of harm score by category, {escape(scope)}, '
        f"{escape(period_text)}</div>"
        f'<div class="rw-drvs">{bars}</div></div></div>'
    )


def method_html(rule: list[tuple[str, str, str]]) -> str:
    """The rule as one short row per status, each with its icon."""
    rows = "".join(
        f'<div class="rw-rule"><span class="rw-chip {t}">{icon(t)}{escape(name)}</span>'
        f"<span>{escape(text)}</span></div>"
        for t, name, text in rule
    )
    return (
        '<div class="rw"><div class="rw-card"><div class="rw-t">How the status is decided</div>'
        f'<div class="rw-st">{escape(presentation.STATUS_RULE_BODY)}</div>{rows}</div></div>'
    )


def stress_html(stored: dict) -> str:
    """Unusual events: in how many made-up units the status changes, a small and a busy unit."""
    if not stored:
        return ""

    def row(event: str) -> str:
        bars = "".join(
            f'<div class="{unit}"><span class="rw-bar"><i style="width:{share:.0%}"></i></span>'
            f"<b>{share:.0%}</b></div>"
            for unit in stress.PER_DAY
            for share in [stress.noticed(stored, unit, event)]
        )
        return f'<div class="rw-ev"><span>{escape(stress.EVENTS[event][0])}</span><div>{bars}</div></div>'

    seen = "".join(row(e) for e in stress.EVENTS if e not in stress.CALM)
    false = "".join(row(e) for e in stress.CALM)
    calm = 1 - stress.noticed(stored, "small", "death")
    return (
        '<div class="rw"><div class="rw-card rw-stress">'
        f'<div class="rw-t">After one death, {calm:.0%} of small units still look calm</div>'
        '<div class="rw-st">This page watches averages. Look at every severe report yourself.</div>'
        '<div class="rw-evk"><span><i class="small"></i>Small unit, 1 report a day</span>'
        '<span><i class="busy"></i>Busy unit, 5 a day</span></div>'
        f'<div class="rw-evs"><div><div class="rw-evh">It should change the status</div>{seen}</div>'
        f'<div><div class="rw-evh">It should stay calm</div>{false}'
        f'<div class="rw-st rw-evn">Share of {stored["runs"]:,} made-up units where the status changed. '
        "7 day average, 2 sigma.</div></div></div></div></div>"
    )


def footer_html() -> str:
    return (
        '<div class="rw"><div class="rw-foot"><span>AGPL-3.0 code, CC BY-NC 4.0 content.</span></div>'
        '<div class="rw-notice">Research and demonstration software. Not a medical device and '
        "not intended for clinical decision-making, diagnosis or treatment. Provided "
        '"as is", without warranty of any kind; the author accepts no liability for any use. '
        "Uses synthetic data only. Personal project, not affiliated with any employer.</div>"
        "</div>"
    )
