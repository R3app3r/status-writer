"""Render summary.html: stats, forecast, hours donut, priority map, owner matrix, deadlines, calendar list, cards.

Called by aggregate.py; no third-party libraries, no external files or scripts.
"""
import datetime as dt
import math
from html import escape

import aggregate as agg

MAX_SLICES = 6   # more than this folds the smallest into "Other"
SERIES = 8       # categorical slots in the CSS below (fixed order, never cycled)
MAX_LOOK_BACK = 14   # days of past shown on the forecast
MAX_LOOK_AHEAD = 120  # deadlines further out stay off the forecast
STATUS_CLASS = {"Overdue": "crit", "Security": "crit", "Due": "warn", "Stale": "warn",
                "Drift": "serious", "Waiting on me": "info", "Waiting on client": "info"}

CSS = """
:root {
  color-scheme: light;
  --surface: #fcfcfb; --card: #ffffff; --border: #e4e3df;
  --text: #0b0b0b; --text-2: #52514e; --muted: #7a7974; --other: #9a9994;
  --s1: #2a78d6; --s2: #eb6834; --s3: #1baf7a; --s4: #eda100;
  --s5: #e87ba4; --s6: #008300; --s7: #6250d6; --s8: #e34948;
  --good: #0ca30c; --warn: #fab219; --serious: #ec835a; --crit: #d03b3b; --info: #2a78d6;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --surface: #1a1a19; --card: #232322; --border: #383835;
    --text: #f0efec; --text-2: #c3c2b7; --muted: #9a998f; --other: #6f6e69;
    --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
    --s5: #d55181; --s6: #008300; --s7: #9085e9; --s8: #e66767; --info: #3987e5;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --surface: #1a1a19; --card: #232322; --border: #383835;
  --text: #f0efec; --text-2: #c3c2b7; --muted: #9a998f; --other: #6f6e69;
  --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
  --s5: #d55181; --s6: #008300; --s7: #9085e9; --s8: #e66767; --info: #3987e5;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--surface); color: var(--text);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; overflow-wrap: anywhere; }
main { max-width: 980px; margin: 0 auto; padding: 20px 16px 48px; }
h1 { font-size: 22px; margin: 0 0 2px; }
h2 { font-size: 15px; text-transform: uppercase; letter-spacing: .04em; color: var(--text-2);
  margin: 28px 0 10px; }
.sub, .muted { color: var(--muted); font-size: 13px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-top: 16px; }
.tile, .card, .panel { background: var(--card); border: 1px solid var(--border); border-radius: 10px; }
.tile { padding: 12px 14px; }
.tile .k { font-size: 12px; color: var(--text-2); }
.tile .v { font-size: 24px; font-weight: 650; margin: 2px 0; font-variant-numeric: tabular-nums; }
.tile .d { font-size: 12px; color: var(--muted); }
ul.att { list-style: none; padding: 0; margin: 0; }
ul.att li { display: flex; gap: 10px; align-items: baseline; padding: 7px 0; border-bottom: 1px solid var(--border); }
.chip { flex: none; font-size: 11px; font-weight: 650; padding: 1px 7px; border-radius: 999px;
  border: 1px solid currentColor; white-space: nowrap; }
.chip.crit { color: var(--crit); } .chip.warn { color: var(--text-2); border-color: var(--warn); }
.chip.serious { color: var(--serious); } .chip.info { color: var(--info); }
.chip.crit::before { content: "! "; } .chip.warn::before { content: "\\25B2 "; color: var(--warn); }
.chart { display: flex; flex-wrap: wrap; gap: 24px; align-items: center; padding: 16px; }
.chart svg { width: 200px; height: 200px; flex: none; }
.chart svg circle.slice { transition: opacity .15s; }
.chart svg:hover circle.slice { opacity: .55; }
.chart svg circle.slice:hover { opacity: 1; }
table { border-collapse: collapse; font-size: 14px; flex: 1 1 260px; }
th, td { text-align: left; padding: 5px 10px 5px 0; border-bottom: 1px solid var(--border); }
th { font-size: 12px; color: var(--text-2); font-weight: 600; }
td.n { text-align: right; font-variant-numeric: tabular-nums; }
.sw { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
.sw.est { background-image: repeating-linear-gradient(45deg, transparent 0 2px, var(--card) 2px 4px); }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.card { padding: 14px; }
.card h3 { font-size: 16px; margin: 0; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.pill { font-size: 11px; font-weight: 600; padding: 1px 8px; border-radius: 999px; background: var(--border); color: var(--text-2); }
.pill.blocked { background: var(--crit); color: #fff; }
.meta { font-size: 12px; color: var(--muted); margin: 4px 0 8px; }
.card ul { margin: 6px 0; padding-left: 18px; }
.card li { margin: 3px 0; }
.who { font-size: 11px; font-weight: 650; color: var(--info); margin-right: 4px; }
.flag { font-size: 12px; margin-top: 6px; color: var(--serious); }
.note { font-size: 13px; color: var(--text-2); margin-top: 8px; }
details { margin-top: 20px; } summary { cursor: pointer; color: var(--text-2); }
code { font-size: 12px; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
.two h2 { margin-top: 0; }
.panel.pad { padding: 16px; }
.lede { font-size: 13px; color: var(--text-2); margin: -4px 0 10px; }
[data-tip] { cursor: default; outline-offset: 2px; }
.tip { position: fixed; z-index: 9; max-width: 280px; padding: 5px 9px; border-radius: 6px; font-size: 12px;
  background: var(--text); color: var(--surface); pointer-events: none; }
.tip[hidden] { display: none; }
.hatch { background-image: repeating-linear-gradient(45deg, transparent 0 3px, var(--card) 3px 5px); }
.key { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-2); margin-top: 12px; }
.key span { display: inline-flex; align-items: center; gap: 6px; }
.key i { position: static; flex: none; }
/* forecast */
.lane { display: grid; grid-template-columns: 150px 1fr; gap: 10px; align-items: center; min-height: 34px; }
.lane .who-l { font-size: 13px; line-height: 1.2; }
.lane .who-l small { display: block; color: var(--muted); font-size: 11px; }
.track { position: relative; height: 34px; }
.track i { position: absolute; display: block; }
.tick { top: 0; bottom: 0; width: 1px; background: var(--border); }
.now { top: 0; bottom: 0; width: 2px; background: var(--text-2); }
.bar { top: 10px; height: 14px; border-radius: 4px; min-width: 4px; }
.bar.blocked { opacity: .45; }
.whisk { top: 16px; height: 2px; background: var(--text); }
.ses, .dl { top: 17px; width: 11px; height: 11px; margin: -5.5px 0 0 -5.5px; }
.ses { border-radius: 50%; border: 2px solid var(--text-2); background: var(--card); }
.dl { transform: rotate(45deg); background: var(--text); box-shadow: 0 0 0 2px var(--card); }
.axis .track { height: 20px; }
.axis span { position: absolute; top: 2px; transform: translateX(-50%); font-size: 11px; color: var(--muted); white-space: nowrap; }
.axis span.today { color: var(--text); font-weight: 650; }
.warnline { font-size: 13px; color: var(--text-2); margin: 10px 0 0; }
.warnline::before { content: "\\25B2 "; color: var(--warn); }
/* priority map */
.pri { display: grid; grid-template-columns: 26px 1fr; gap: 6px; border-bottom: 1px solid var(--border); }
.pri b { font-size: 12px; color: var(--text-2); align-self: center; }
.plot { position: relative; }
.bub { position: absolute; display: flex; align-items: center; gap: 5px; font-size: 12px; white-space: nowrap;
  transform: translate(calc(var(--r) * -1), -50%); }
.bub.flip { flex-direction: row-reverse; transform: translate(calc(-100% + var(--r)), -50%); }
.bub u { display: block; flex: none; width: calc(var(--r) * 2); height: calc(var(--r) * 2); border-radius: 50%;
  box-shadow: 0 0 0 2px var(--card); }
.bub u.blocked { opacity: .45; outline: 2px dashed var(--text-2); outline-offset: 1px; }
.xaxis { position: relative; height: 18px; margin-left: 32px; font-size: 11px; color: var(--muted); }
.xaxis span { position: absolute; top: 3px; transform: translateX(-50%); }
/* matrix */
.scroll { overflow-x: auto; }
table.mx { width: 100%; }
.mx th, .mx td { white-space: nowrap; overflow-wrap: normal; }
.mx th.c, .mx td.c { text-align: center; min-width: 52px; padding: 3px; }
.mx td.c div { border-radius: 4px; padding: 3px 0; font-variant-numeric: tabular-nums; }
.mx td.c div.zero { color: var(--muted); }
.mx tfoot td { font-weight: 650; border-bottom: 0; }
.nextm { font-size: 12px; color: var(--text-2); }
/* calendar list */
.calbox { display: block; width: 100%; padding: 10px; border: 1px solid var(--border); border-radius: 6px; resize: vertical;
  background: var(--surface); color: var(--text); font: 12px/1.5 ui-monospace, Consolas, monospace;
  white-space: pre; overflow: auto; }
.calbar { display: flex; align-items: center; gap: 10px; margin-top: 10px; }
.calbar button { padding: 6px 16px; border: 0; border-radius: 6px; background: var(--text); color: var(--surface);
  font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
.calbar button:focus-visible { outline: 2px solid var(--info); outline-offset: 2px; }
.card .sw { width: 12px; height: 12px; border-radius: 50%; margin: 0; }
@media (max-width: 560px) {
  .lane { grid-template-columns: 1fr; gap: 0; margin-bottom: 4px; }
  .lane.axis > div:first-child { display: none; }
}
"""

JS = """
const tip = document.createElement('div');
tip.className = 'tip'; tip.hidden = true; document.body.append(tip);
function show(e) {
  const m = e.target.closest && e.target.closest('[data-tip]');
  if (!m) { tip.hidden = true; return; }
  tip.textContent = m.dataset.tip; tip.hidden = false;
  const r = m.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 8)) + 'px';
  tip.style.top = (r.top - h - 8 < 8 ? r.bottom + 8 : r.top - h - 8) + 'px';
}
addEventListener('pointerover', show); addEventListener('focusin', show);
addEventListener('scroll', () => { tip.hidden = true; }, true);
const copy = document.getElementById('cal-copy');
if (copy) copy.addEventListener('click', async () => {
  const box = document.getElementById('cal-text'), msg = document.getElementById('cal-msg');
  let ok = false;
  try { await navigator.clipboard.writeText(box.value); ok = true; }
  catch { box.select(); ok = document.execCommand('copy'); }
  msg.textContent = ok ? 'Copied' : 'Press Ctrl+C to copy';
  if (ok) setTimeout(() => { msg.textContent = ''; }, 2500);
});
"""


def day(d):
    return f"{d:%b} {d.day}"


def span(p):
    """(low, high) hours; a single figure when the status file gives no range."""
    return agg.parse_hours_range(p.meta.get("hours_left")) or (p.hours, p.hours)


def fmt_span(p):
    if p.hours_est:
        return "est."
    lo, hi = span(p)
    return f"{agg.fmt_hours(lo)}-{agg.fmt_hours(hi)}" if hi > lo else agg.fmt_hours(lo)


def tipped(text):
    """Attributes for a mark with a hover/focus tooltip and a screen-reader name."""
    text = escape(text)
    return f'tabindex="0" data-tip="{text}" aria-label="{text}"'


def color_slots(projects):
    """Project -> CSS var. Fixed by alphabetical position, so colours don't jump between runs."""
    names = sorted(p.name for p in projects)
    return {n: f"var(--s{i + 1})" if i < SERIES else "var(--other)" for i, n in enumerate(names)}


def slices(projects):
    """(label, hours, colour, estimated) for open projects with hours > 0; folds the tail."""
    colors = color_slots(projects)
    rows = sorted(((p.name, p.hours, colors[p.name], p.hours_est) for p in projects
                   if p.status != "done" and p.hours > 0), key=lambda r: (-r[1], r[0]))
    if len(rows) > MAX_SLICES:
        tail = rows[MAX_SLICES - 1:]
        rows = rows[:MAX_SLICES - 1] + [(f"Other ({len(tail)})", sum(r[1] for r in tail),
                                         "var(--other)", any(r[3] for r in tail))]
    return rows


def donut(rows, total):
    r, width = 73, 34
    circ = 2 * math.pi * r
    gap = 2 if len(rows) > 1 else 0
    parts, start = [], 0.0
    for label, hours, color, est in rows:
        length = hours / total * circ
        dash = f"{max(length - gap, 0.5):.2f} {circ:.2f}"
        tip = escape(f"{label}: {agg.fmt_hours(hours)} h ({hours / total:.0%}){' - estimated' if est else ''}")
        common = (f'cx="100" cy="100" r="{r}" fill="none" stroke-width="{width}" '
                  f'stroke-dasharray="{dash}" stroke-dashoffset="{-start:.2f}" transform="rotate(-90 100 100)"')
        parts.append(f'<circle class="slice" {common} style="stroke:{color}" data-tip="{tip}"/>')
        if est:
            parts.append(f'<circle {common} style="stroke:url(#hatch)" pointer-events="none"/>')
        start += length
    return (
        '<svg viewBox="0 0 200 200" role="img" aria-label="Hours ahead per project">'
        '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><rect width="2" height="5" style="fill:var(--card)"/></pattern></defs>'
        + "".join(parts) +
        f'<text x="100" y="98" text-anchor="middle" style="fill:var(--text);font-size:26px;font-weight:650">'
        f'{escape(agg.fmt_hours(total))}</text>'
        '<text x="100" y="118" text-anchor="middle" style="fill:var(--muted);font-size:12px">hours ahead</text>'
        '</svg>'
    )


def chart_section(projects):
    rows = slices(projects)
    total = sum(r[1] for r in rows)
    if not total:
        return '<p class="muted">No open hours to chart.</p>'
    by_name = {p.name: p for p in projects}
    legend = "".join(
        f'<tr><td><span class="sw{" est" if est else ""}" style="background-color:{color}"></span>'
        f'{escape(label)}</td><td class="n">{escape(agg.fmt_hours(h))}</td>'
        f'<td class="n muted">{escape(fmt_span(by_name[label])) if label in by_name else ""}</td>'
        f'<td class="n">{h / total:.0%}</td></tr>'
        for label, h, color, est in rows)
    note = ('<p class="muted">Hatched = estimated from effort_estimate (no hours_left in the status file). '
            'Hours use the midpoint of a range.</p>'
            if any(r[3] for r in rows) else '<p class="muted">Hours use the midpoint of a range.</p>')
    return (f'<div class="chart" style="padding:0">{donut(rows, total)}'
            '<table><thead><tr><th>Project</th><th class="n">Hours</th><th class="n">Range</th>'
            f'<th class="n">Share</th></tr></thead><tbody>{legend}</tbody></table></div>{note}')


def forecast_section(projects, today):
    rows = [r for r in agg.forecast_rows(projects) if r[0].hours > 0]
    if not rows:
        return '<p class="muted">No open hours to forecast.</p>'
    colors = color_slots(projects)
    per_day = agg.WEEK_HOURS / 7

    def on_axis(d):
        return 0 <= (d - today).days <= MAX_LOOK_AHEAD

    back = max([3] + [min(p.stale_days, MAX_LOOK_BACK) for p, _, _ in rows])
    ahead = max([(s + span(p)[1]) / per_day for p, s, _ in rows]
                + [(d - today).days for p, _, _ in rows for d, _ in p.deadlines if on_axis(d)]) + 3
    width = back + ahead
    pos = lambda days: (days + back) / width * 100

    first = today - dt.timedelta(days=back)
    mondays = [first + dt.timedelta(days=i) for i in range(int(width) + 1)
               if (first + dt.timedelta(days=i)).weekday() == 0]
    step = 1 if len(mondays) <= 9 else 2 if len(mondays) <= 18 else 4
    mondays = mondays[::step]
    grid = "".join(f'<i class="tick" style="left:{pos((m - today).days):.2f}%"></i>' for m in mondays)
    grid += f'<i class="now" style="left:{pos(0):.2f}%"></i>'

    lanes, risks, table = [], [], []
    for p, start, end in rows:
        lo, hi = span(p)
        s_d, e_d = start / per_day, end / per_day
        finish = today + dt.timedelta(days=math.ceil(e_d))
        word = "starts when unblocked" if p.status == "blocked" else f"from {day(today + dt.timedelta(days=int(s_d)))}"
        hours = f"{agg.fmt_hours(p.hours)} h{' est.' if p.hours_est else ''}"
        cls = " hatch" if p.hours_est else ""
        cls += " blocked" if p.status == "blocked" else ""
        marks = [f'<i class="bar{cls}" style="left:{pos(s_d):.2f}%;width:{pos(e_d) - pos(s_d):.2f}%;'
                 f'background-color:{colors[p.name]}" '
                 + tipped(f"{p.name}: {hours}, {word}, done about {day(finish)}") + "></i>"]
        if hi > lo:
            a, b = pos((start + lo) / per_day), pos((start + hi) / per_day)
            marks.append(f'<i class="whisk" style="left:{a:.2f}%;width:{b - a:.2f}%"></i>')
        session = agg.to_date(p.meta.get("last_session"))
        if session and (today - session).days <= back:
            marks.append(f'<i class="ses" style="left:{pos((session - today).days):.2f}%" '
                         + tipped(f"{p.name}: last session {day(session)}") + "></i>")
        for d, text in p.deadlines:
            if on_axis(d):
                marks.append(f'<i class="dl" style="left:{pos((d - today).days):.2f}%" '
                             + tipped(f"{day(d)}: {text or 'deadline'}") + "></i>")
                if p.status == "active" and finish > d:
                    risks.append(f"{p.name} runs to about {day(finish)} at this pace, past {day(d)}: "
                                 f"{text or 'deadline'}.")
        lanes.append(f'<div class="lane"><div class="who-l">{escape(p.name)}'
                     f'<small>P{p.priority or "?"} · {escape(hours)}'
                     f'{" · blocked" if p.status == "blocked" else ""}</small></div>'
                     f'<div class="track">{grid}{"".join(marks)}</div></div>')
        table.append(f'<tr><td>{escape(p.name)}</td><td class="n">{escape(hours)}</td>'
                     f'<td>{escape(word)}</td><td class="n">{day(finish)}</td></tr>')

    labels = "".join(f'<span style="left:{pos((m - today).days):.2f}%">{day(m)}</span>' for m in mondays
                     if abs((m - today).days) > ahead / 12)
    labels += f'<span class="today" style="left:{pos(0):.2f}%">today</span>'
    key = ('<div class="key">'
           '<span><i class="bar" style="width:22px;height:10px;background:var(--text-2)"></i>planned work</span>'
           '<span><i class="whisk" style="width:22px"></i>low-high range</span>'
           '<span><i class="ses" style="margin:0"></i>last session</span>'
           '<span><i class="dl" style="margin:0"></i>deadline</span>'
           '<span><i class="bar hatch" style="width:22px;height:10px;background-color:var(--text-2)"></i>estimated</span>'
           '<span><i class="bar blocked" style="width:22px;height:10px;background:var(--text-2)"></i>blocked, queued last</span>'
           '</div>')
    warn = "".join(f'<p class="warnline">{escape(r)}</p>' for r in risks)
    return (f'<p class="lede">If all open work ran in one line at {agg.WEEK_HOURS} h/week, workable projects first.</p>'
            f'<div class="panel pad">{"".join(lanes)}'
            f'<div class="lane axis"><div></div><div class="track">{labels}</div></div>{key}{warn}'
            '<details style="margin-top:12px"><summary class="muted">Table view</summary><table style="width:100%">'
            '<thead><tr><th>Project</th><th class="n">Hours</th><th>Start</th><th class="n">Done about</th></tr></thead>'
            f'<tbody>{"".join(table)}</tbody></table></details></div>')


def priority_section(projects):
    colors = color_slots(projects)
    rows = [p for p in projects if p.status != "done" and p.priority and p.hours > 0]
    if not rows:
        return '<p class="muted">No prioritised open work.</p>'
    top = max(p.hours for p in rows) * 1.1
    step = next(s for s in (2, 5, 10, 20, 50, 100, 1000) if top / s <= 5)
    ticks = range(0, int(top) + 1, step)
    lanes = []
    for level in range(min(p.priority for p in rows), max(p.priority for p in rows) + 1):
        here = sorted((p for p in rows if p.priority == level), key=lambda p: (p.hours, p.name))
        height = max(38, len(here) * 30)
        dots = []
        for i, p in enumerate(here):
            x = p.hours / top * 100
            radius = 5 + 2 * min(len(p.actions), 5)
            blocked = " blocked" if p.status == "blocked" else ""
            hatch = " hatch" if p.hours_est else ""
            label = (f"{p.name}: P{level}, {agg.fmt_hours(p.hours)} h"
                     f"{' est.' if p.hours_est else ''}, {len(p.actions)} open actions, {p.status}")
            dots.append(f'<div class="bub{" flip" if x > 58 else ""}" style="--r:{radius}px;left:{x:.2f}%;'
                        f'top:{(i + .5) / len(here) * 100:.1f}%" {tipped(label)}>'
                        f'<u class="{blocked}{hatch}" style="background-color:{colors[p.name]}"></u>'
                        f'{escape(p.name)}</div>')
        lanes.append(f'<div class="pri"><b>P{level}</b><div class="plot" style="height:{height}px">'
                     f'{"".join(dots)}</div></div>')
    axis = "".join(f'<span style="left:{t / top * 100:.2f}%">{t}{" h" if t else ""}</span>' for t in ticks)
    return ('<p class="lede">Top left is important and small. Bigger dot = more open actions.</p>'
            f'<div class="panel pad">{"".join(lanes)}<div class="xaxis">{axis}</div></div>')


def matrix_section(projects):
    open_ = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    if not open_:
        return '<p class="muted">No open projects.</p>'
    columns = (("Me", lambda p: sum(o == "me" for o, _ in p.actions), "--text"),
               ("Client", lambda p: sum(o == "client" for o, _ in p.actions), "--text"),
               ("Claude", lambda p: sum(o == "claude" for o, _ in p.actions), "--text"),
               ("Blockers", lambda p: len(p.blockers), "--crit"),
               ("Security", lambda p: len(p.security), "--crit"))
    peak = max(1, max(get(p) for p in open_ for _, get, _ in columns))

    def cell(n, var):
        if not n:
            return '<td class="c"><div class="zero">-</div></td>'
        strength = 10 + 30 * n / peak
        mark = "! " if var == "--crit" else ""
        return (f'<td class="c"><div style="background:color-mix(in srgb, var({var}) {strength:.0f}%, transparent)">'
                f'{mark}{n}</div></td>')

    head = "".join(f'<th class="c">{name}</th>' for name, _, _ in columns)
    body = "".join(
        f'<tr><td>{escape(p.name)}</td>{"".join(cell(get(p), var) for _, get, var in columns)}'
        f'<td class="nextm">{escape(p.actions[0][0]) if p.actions else "-"}</td></tr>' for p in open_)
    foot = "".join(f'<td class="c">{sum(get(p) for p in open_)}</td>' for _, get, _ in columns)
    return ('<p class="lede">Open actions by owner, plus risk flags. Next = who holds the first action.</p>'
            f'<div class="panel pad scroll"><table class="mx"><thead><tr><th>Project</th>{head}<th>Next</th></tr></thead>'
            f'<tbody>{body}</tbody><tfoot><tr><td>Total</td>{foot}<td></td></tr></tfoot></table></div>')


def tiles(stats, projects):
    by, own = stats["by_status"], stats["owners"]
    open_n = sum(n for s, n in by.items() if s != "done")
    status_line = " · ".join(f"{s} {by[s]}" for s in agg.STATUSES if by[s] and s != "done") or "none"
    if by["done"]:
        status_line += f" (+{by['done']} done)"
    nd = stats["next_deadline"]
    deadline = ("none", "") if not nd else (day(nd[0]), f"{nd[1]} - {nd[2] or 'deadline'}")
    open_ = [p for p in projects if p.status != "done"]
    lo, hi = sum(span(p)[0] for p in open_), sum(span(p)[1] for p in open_)
    est = f'range {agg.fmt_hours(lo)}-{agg.fmt_hours(hi)} · '
    est += f'{stats["hours_est"]} estimated' if stats["hours_est"] else "all from hours_left"
    ready = sum(p.hours for p in open_ if p.status == "active")
    waiting = stats["hours"] - ready
    tile ='<div class="tile"><div class="k">{}</div><div class="v">{}</div><div class="d">{}</div></div>'
    return '<div class="tiles">' + "".join(tile.format(escape(k), escape(v), escape(d)) for k, v, d in (
        ("Hours ahead", f"~{agg.fmt_hours(stats['hours'])}", est),
        ("Workable now", f"~{agg.fmt_hours(ready)} h", f"{agg.fmt_hours(waiting)} h blocked or paused"),
        ("Open projects", str(open_n), status_line),
        ("Open actions", str(sum(own.values())), f"me {own['me']} · client {own['client']} · claude {own['claude']}"),
        ("Next deadline", deadline[0], deadline[1]),
    )) + "</div>"


def attention_section(items):
    if not items:
        return '<p class="muted">Nothing needs attention.</p>'
    return '<ul class="att">' + "".join(
        f'<li><span class="chip {STATUS_CLASS.get(label, "info")}">{escape(label)}</span>'
        f'<span>{escape(text)}</span></li>' for label, text in items) + "</ul>"


def deadlines_section(projects, today):
    rows = sorted((d, p.name, t) for p in projects if p.status != "done" for d, t in p.deadlines)
    if not rows:
        return '<p class="muted">No deadlines in any status file.</p>'
    out = []
    for d, name, text in rows:
        days = (d - today).days
        cls = "crit" if days < 0 else "warn" if days <= agg.DUE_SOON_DAYS else "info"
        out.append(f'<li><span class="chip {cls}">{escape(agg.countdown(days))}</span>'
                   f'<span><b>{d}</b> {escape(name)} - {escape(text or "deadline")}</span></li>')
    return '<ul class="att">' + "".join(out) + "</ul>"


def calendar_section(text):
    if text is None:
        return '<p class="muted">Calendar list unavailable, see the aggregator output.</p>'
    return ('<p class="lede">Paste into Grok. Every entry keeps its serial number between lists, so it can update '
            'events instead of adding them twice.</p>'
            '<div class="panel pad"><textarea id="cal-text" class="calbox" rows="14" readonly spellcheck="false" '
            f'aria-label="Calendar list">{escape(text)}</textarea>'
            '<div class="calbar"><button id="cal-copy" type="button">Copy</button>'
            '<span id="cal-msg" class="muted" role="status"></span></div></div>')


def card(p, color):
    hours =f"~{agg.fmt_hours(p.hours)} h est." if p.hours_est else f"{agg.fmt_hours(p.hours)} h"
    meta = " · ".join(escape(x) for x in (
        f"P{p.priority or '?'}", agg.as_text(p.meta.get("progress")) or "-", hours,
        f"last session {agg.as_text(p.meta.get('last_session')) or '?'}"))
    who = lambda o: "" if o == "claude" else '<span class="who">' + escape(o) + "</span>"
    acts = "".join(f"<li>{who(o)}{escape(t)}</li>" for o, t in p.actions)
    blockers = ("<div class=flag>Blocked: " + escape("; ".join(p.blockers)) + "</div>") if p.blockers else ""
    flags = "".join(f"<div class=flag>{escape(f)}</div>" for f in (
        p.drift and f"Drift: {p.drift}",
        p.stale_days > agg.STALE_DAYS and f"Stale: no session for {p.stale_days}d") if f)
    note = agg.as_text(p.meta.get("notes_for_planner"))
    return (f'<div class="card"><h3><span class="sw" style="background-color:{color}"></span>{escape(p.name)}'
            f'<span class="pill {escape(p.status)}">{escape(p.status)}</span></h3>'
            f'<div class="meta">{meta}</div>'
            + (f"<ul>{acts}</ul>" if acts else "") + blockers + flags
            + (f'<div class="note">{escape(note)}</div>' if note else "") + "</div>")


def build_html(projects, issues, today, calendar=None):
    stats = agg.compute_stats(projects, today)
    open_ = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    done = sorted((p for p in projects if p.status == "done"), key=lambda p: p.name)
    colors = color_slots(projects)
    body = [
        f"<h1>Project status</h1><div class=sub>As of {today} · generated by scripts/aggregate.py</div>",
        tiles(stats, projects),
        "<h2>Needs attention</h2>", attention_section(agg.attention(projects, today)),
        "<h2>Forecast</h2>", forecast_section(projects, today),
        '<div class="two" style="margin-top:28px"><div><h2>Hours ahead</h2><div class="panel pad">',
        chart_section(projects),
        "</div></div><div><h2>Priority against size</h2>", priority_section(projects), "</div></div>",
        "<h2>Who holds what</h2>", matrix_section(projects),
        "<h2>Deadlines</h2>", deadlines_section(projects, today),
        "<h2>Calendar list</h2>", calendar_section(calendar),
        "<h2>Projects</h2>",
        '<div class="cards">' + "".join(card(p, colors[p.name]) for p in open_) + "</div>" if open_
        else '<p class="muted">No open projects.</p>',
    ]
    if done:
        body += ["<h2>Done</h2><ul>"] + [
            f"<li>{escape(p.name)} <span class=muted>({escape(agg.as_text(p.meta.get('last_session')))})</span></li>"
            for p in done] + ["</ul>"]
    if issues:
        body += [f"<details><summary>Validation issues ({len(issues)})</summary><ul>"] + [
            f"<li><code>{escape(n)}</code>: {escape('; '.join(m))}</li>" for n, m in sorted(issues.items())
        ] + ["</ul></details>"]
    return ("<!doctype html>\n<html lang=en><head><meta charset=utf-8>"
            '<meta name=viewport content="width=device-width, initial-scale=1">'
            f"<title>Project status</title><style>{CSS}</style></head>"
            f"<body><main>{''.join(body)}</main><script>{JS}</script></body></html>\n")
