"""Render summary.html as a dark control-panel report: live deadline countdown, stat tiles, attention list,
8-week trends (hours, actions by owner, activity heatmap), forecast, hours ring, priority map, owner matrix,
deadline runway, calendar list and project cards with sparklines.

Called by aggregate.py; no third-party libraries, no external files or scripts. Colours follow the dataviz
method: project hues in fixed slot order (validated on the --panel surface), owners as one-hue ordinal greys,
status colours only with an icon and a word, and every chart has hover readouts plus a table view.
"""
import datetime as dt
import json
import math
from html import escape

import aggregate as agg

MAX_SLICES = 6   # more than this folds the smallest into "Other"
SERIES = 8       # categorical slots in the CSS below (fixed order, never cycled)
MAX_LOOK_BACK = 14   # days of past shown on the forecast
MAX_LOOK_AHEAD = 120  # deadlines further out stay off the forecast
RUNWAY_DAYS = 60     # full width of a deadline runway bar
STATUS_CLASS = {"Overdue": "crit", "Security": "crit", "Due": "warn", "Stale": "warn",
                "Drift": "serious", "Waiting on me": "info", "Waiting on client": "info"}
ALERT_KINDS = ("Overdue", "Security", "Drift", "Stale")
OWNERS = (("me", "Me", "var(--own-me)"), ("client", "Client", "var(--own-client)"),
          ("claude", "Claude", "var(--own-claude)"))
HEAT_STEPS = ((0, "var(--seq0)"), (1, "var(--seq1)"), (3, "var(--seq2)"), (6, "var(--seq3)"), (10, "var(--seq4)"))

CSS = """
:root {
  color-scheme: dark;
  --bg: #050a14; --panel: #0d1526; --panel-2: #111c33; --line: #1b2a45; --line-2: #2a3f66;
  --chrome: #5ad1ff; --chrome-dim: rgba(90, 209, 255, .55); --glow: rgba(90, 209, 255, .14);
  --text: #e6edf7; --text-2: #a9b7cc; --muted: #7d8fab; --other: #56657d;
  --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
  --s5: #d55181; --s6: #0ca30c; --s7: #9085e9; --s8: #e66767;
  --good: #0ca30c; --warn: #fab219; --serious: #ec835a; --crit: #d03b3b; --info: #5ad1ff;
  --own-me: #dfe7f3; --own-client: #9aaccb; --own-claude: #5f7396;
  --seq0: #13203a; --seq1: #184f95; --seq2: #256abf; --seq3: #3987e5; --seq4: #86b6ef;
  --f-ui: "Bahnschrift", "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
  --f-num: "Cascadia Mono", "Cascadia Code", Consolas, ui-monospace, "SFMono-Regular", Menlo, monospace;
}
* { box-sizing: border-box; }
html { background: var(--bg); }
body { margin: 0; color: var(--text); font: 15px/1.5 var(--f-ui); overflow-wrap: anywhere; min-height: 100vh;
  background:
    radial-gradient(1100px 480px at 50% -120px, rgba(57, 135, 229, .20), transparent 70%),
    linear-gradient(rgba(90, 209, 255, .035) 1px, transparent 1px) 0 0 / 32px 32px,
    linear-gradient(90deg, rgba(90, 209, 255, .035) 1px, transparent 1px) 0 0 / 32px 32px,
    var(--bg); }
main { max-width: 1180px; margin: 0 auto; padding: 24px 16px 56px; }
.num, .v, td.n, .mx td.c { font-family: var(--f-num); font-variant-numeric: tabular-nums; }
.muted, .sub { color: var(--muted); font-size: 13px; }
/* header */
.hud { display: grid; grid-template-columns: 1fr auto; gap: 16px; align-items: end; padding-bottom: 14px;
  border-bottom: 1px solid var(--line-2); position: relative; }
.hud::after { content: ""; position: absolute; left: 0; bottom: -1px; width: 180px; height: 2px;
  background: var(--chrome); box-shadow: 0 0 12px var(--chrome); }
.hud .code { font: 600 11px var(--f-num); letter-spacing: .28em; color: var(--chrome); text-transform: uppercase; }
.hud h1 { margin: 4px 0 2px; font-size: 30px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.hud .sys { font: 12px var(--f-num); color: var(--text-2); letter-spacing: .08em; }
.sys b { color: var(--text); font-weight: 600; }
.tminus { text-align: right; }
.tminus .k { font: 600 11px var(--f-num); letter-spacing: .22em; color: var(--muted); text-transform: uppercase; }
.tminus .clock { font: 600 34px/1.1 var(--f-num); color: var(--text); letter-spacing: .04em;
  text-shadow: 0 0 18px var(--glow); }
.tminus .clock.soon { color: var(--warn); }
.tminus .what { font-size: 13px; color: var(--text-2); max-width: 360px; margin-left: auto; }
/* panels */
.panel { position: relative; background: linear-gradient(180deg, rgba(17, 28, 51, .94), rgba(11, 19, 36, .94));
  border: 1px solid var(--line); border-radius: 3px; padding: 16px; }
.panel::before, .panel::after { content: ""; position: absolute; width: 12px; height: 12px; pointer-events: none;
  border: 2px solid var(--chrome); opacity: .65; }
.panel::before { top: -1px; left: -1px; border-right: 0; border-bottom: 0; }
.panel::after { bottom: -1px; right: -1px; border-left: 0; border-top: 0; }
h2 { display: flex; align-items: center; gap: 10px; margin: 34px 0 12px; font: 600 12px var(--f-num);
  letter-spacing: .22em; text-transform: uppercase; color: var(--chrome); }
h2 .idx { color: var(--muted); }
h2::after { content: ""; flex: 1; height: 1px; background: linear-gradient(90deg, var(--line-2), transparent); }
.lede { font-size: 13px; color: var(--text-2); margin: -4px 0 10px; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; margin-top: 34px; }
.grid2 h2 { margin-top: 0; }
/* tiles */
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 18px; }
.tile .k { font: 600 11px var(--f-num); letter-spacing: .16em; text-transform: uppercase; color: var(--muted); }
.tile .v { font-size: 30px; font-weight: 600; line-height: 1.15; margin: 6px 0 2px; }
.tile .v small { font-size: 15px; color: var(--text-2); margin-left: 3px; }
.tile .d { font-size: 12px; color: var(--text-2); min-height: 18px; }
.tile.alert .v { color: var(--crit); }
.meter { display: flex; gap: 2px; height: 6px; margin-top: 10px; background: var(--seq0); border-radius: 2px; overflow: hidden; }
.meter i { display: block; height: 100%; }
.tile svg { display: block; width: 100%; height: 30px; margin-top: 8px; }
/* attention */
ul.att { list-style: none; padding: 0; margin: 0; }
ul.att > li { display: grid; grid-template-columns: 148px 1fr; gap: 12px; align-items: baseline; padding: 9px 0;
  border-bottom: 1px solid var(--line); }
ul.att > li:last-child { border-bottom: 0; }
ul.att ul { margin: 4px 0 0; padding-left: 18px; color: var(--text-2); }
ul.att ul li { margin: 2px 0; }
.chip { justify-self: start; font: 600 11px var(--f-num); letter-spacing: .1em; text-transform: uppercase;
  padding: 2px 8px; border: 1px solid currentColor; border-radius: 2px; white-space: nowrap; }
.chip.crit { color: var(--crit); background: rgba(208, 59, 59, .12); }
.chip.warn { color: var(--warn); background: rgba(250, 178, 25, .08); }
.chip.serious { color: var(--serious); background: rgba(236, 131, 90, .1); }
.chip.info { color: var(--chrome); background: rgba(90, 209, 255, .07); }
.chip.crit::before { content: "! "; } .chip.warn::before { content: "\\25B2 "; }
.chip.serious::before { content: "\\25C6 "; } .chip.info::before { content: "\\25CF "; }
.pname { font-weight: 600; }
/* charts */
svg.ts { display: block; width: 100%; height: auto; overflow: visible; }
svg text { font-family: var(--f-num); font-size: 11px; fill: var(--muted); }
.gridline { stroke: var(--line); stroke-width: 1; }
.cross { stroke: var(--chrome); stroke-width: 1; stroke-dasharray: 3 3; }
.key { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-2); margin-top: 10px; }
.key span { display: inline-flex; align-items: center; gap: 6px; }
.sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; flex: none; }
.sw.est { background-image: repeating-linear-gradient(45deg, transparent 0 2px, var(--panel) 2px 4px); }
.sw.ring { border-radius: 50%; background: none; border: 2px solid var(--text); }
details { margin-top: 12px; } summary { cursor: pointer; color: var(--muted); font-size: 13px; }
summary:hover { color: var(--chrome); }
table { border-collapse: collapse; font-size: 13px; width: 100%; }
th, td { text-align: left; padding: 5px 10px 5px 0; border-bottom: 1px solid var(--line); }
th { font: 600 11px var(--f-num); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
td.n, th.n { text-align: right; }
.scroll { overflow-x: auto; }
[data-tip] { cursor: default; outline-offset: 2px; }
[data-tip]:focus-visible { outline: 2px solid var(--chrome); }
.tip { position: fixed; z-index: 9; max-width: 300px; padding: 7px 10px; font: 12px/1.45 var(--f-num);
  background: rgba(7, 13, 26, .96); color: var(--text); border: 1px solid var(--chrome-dim);
  box-shadow: 0 0 18px rgba(90, 209, 255, .18); pointer-events: none; white-space: pre-line; }
.tip[hidden] { display: none; }
/* forecast */
.lane { display: grid; grid-template-columns: 160px 1fr; gap: 10px; align-items: center; min-height: 36px; }
.lane .who-l { font-size: 13px; line-height: 1.2; }
.lane .who-l small { display: block; color: var(--muted); font: 11px var(--f-num); }
.track { position: relative; height: 34px; }
.track i { position: absolute; display: block; }
.tick { top: 0; bottom: 0; width: 1px; background: var(--line); }
.now { top: -4px; bottom: -4px; width: 2px; background: var(--chrome); box-shadow: 0 0 10px var(--chrome); }
.bar { top: 10px; height: 14px; border-radius: 2px; min-width: 4px; }
.bar.blocked { opacity: .45; }
.hatch { background-image: repeating-linear-gradient(45deg, transparent 0 3px, var(--panel) 3px 5px); }
.whisk { top: 16px; height: 2px; background: var(--text); }
.ses, .dl { top: 17px; width: 11px; height: 11px; margin: -5.5px 0 0 -5.5px; }
.ses { border-radius: 50%; border: 2px solid var(--text-2); background: var(--panel); }
.dl { transform: rotate(45deg); background: var(--text); box-shadow: 0 0 0 2px var(--panel); }
.axis .track { height: 20px; }
.axis span { position: absolute; top: 2px; transform: translateX(-50%); font: 11px var(--f-num); color: var(--muted); white-space: nowrap; }
.axis span.today { color: var(--chrome); font-weight: 600; }
.warnline { font-size: 13px; color: var(--text-2); margin: 10px 0 0; }
.warnline::before { content: "\\25B2 "; color: var(--warn); }
/* ring */
.ringwrap { display: flex; flex-wrap: wrap; gap: 22px; align-items: center; }
.ringwrap svg { width: 210px; height: 210px; flex: none; }
.ringwrap table { flex: 1 1 220px; width: auto; }
svg circle.slice { transition: opacity .15s; }
svg:hover circle.slice { opacity: .5; } svg circle.slice:hover { opacity: 1; }
/* priority map */
.pri { display: grid; grid-template-columns: 28px 1fr; gap: 6px; border-bottom: 1px solid var(--line); }
.pri b { font: 600 12px var(--f-num); color: var(--text-2); align-self: center; }
.plot { position: relative; }
.bub { position: absolute; display: flex; align-items: center; gap: 6px; font-size: 12px; white-space: nowrap;
  transform: translate(calc(var(--r) * -1), -50%); }
.bub.flip { flex-direction: row-reverse; transform: translate(calc(-100% + var(--r)), -50%); }
.bub u { display: block; flex: none; width: calc(var(--r) * 2); height: calc(var(--r) * 2); border-radius: 50%;
  box-shadow: 0 0 0 2px var(--panel); }
.bub u.blocked { opacity: .45; outline: 2px dashed var(--text-2); outline-offset: 1px; }
.xaxis { position: relative; height: 18px; margin-left: 34px; font: 11px var(--f-num); color: var(--muted); }
.xaxis span { position: absolute; top: 3px; transform: translateX(-50%); }
/* matrix */
.mx th, .mx td { white-space: nowrap; overflow-wrap: normal; }
.mx th.c, .mx td.c { text-align: center; min-width: 56px; padding: 3px; }
.mx td.c div { border-radius: 2px; padding: 3px 0; }
.mx td.c div.zero { color: var(--muted); }
.mx tfoot td { font-weight: 600; border-bottom: 0; }
.nextm { font: 12px var(--f-num); color: var(--text-2); }
/* deadline runway */
.runway { list-style: none; padding: 0; margin: 0; }
.runway li { display: grid; grid-template-columns: 92px 102px 1fr minmax(120px, 28%); gap: 12px; align-items: center;
  padding: 8px 0; border-bottom: 1px solid var(--line); }
.runway li:last-child { border-bottom: 0; }
.runway .date { font: 13px var(--f-num); color: var(--text); }
.runway .txt { font-size: 14px; }
.runway .txt small { display: block; color: var(--muted); font-size: 12px; }
.rw { position: relative; height: 8px; background: var(--seq0); border-radius: 2px; }
.rw i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 2px; }
.rw.over i { background: var(--crit); }
/* calendar */
.calbox { display: block; width: 100%; padding: 10px; border: 1px solid var(--line-2); border-radius: 2px; resize: vertical;
  background: #060c18; color: var(--text); font: 12px/1.55 var(--f-num); white-space: pre; overflow: auto; }
.calbar { display: flex; align-items: center; gap: 12px; margin-top: 10px; }
.calbar button { padding: 7px 18px; border: 1px solid var(--chrome); border-radius: 2px; background: rgba(90, 209, 255, .1);
  color: var(--chrome); font: 600 12px var(--f-num); letter-spacing: .14em; text-transform: uppercase; cursor: pointer; }
.calbar button:hover { background: rgba(90, 209, 255, .2); }
.calbar button:focus-visible { outline: 2px solid var(--chrome); outline-offset: 2px; }
/* cards */
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 14px; }
.card h3 { margin: 0; font-size: 18px; font-weight: 600; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.card h3 .sw { width: 12px; height: 12px; border-radius: 50%; box-shadow: 0 0 10px currentColor; }
.tag { font: 600 10px var(--f-num); letter-spacing: .14em; text-transform: uppercase; padding: 2px 7px;
  border: 1px solid var(--line-2); border-radius: 2px; color: var(--text-2); }
.tag.blocked { color: var(--crit); border-color: var(--crit); }
.prog { font-size: 13px; color: var(--text-2); margin: 6px 0 10px; }
.minis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 10px; }
.mini { background: rgba(5, 10, 20, .45); border: 1px solid var(--line); border-radius: 2px; padding: 6px 8px; }
.mini .k { font: 600 9px var(--f-num); letter-spacing: .16em; text-transform: uppercase; color: var(--muted); }
.mini .v { font-size: 17px; font-weight: 600; }
.mini .v small { font-size: 11px; color: var(--text-2); margin-left: 2px; }
.mini svg { display: block; width: 100%; height: 22px; margin-top: 2px; }
.card ul { margin: 6px 0; padding-left: 18px; }
.card li { margin: 4px 0; font-size: 14px; }
.who { font: 600 10px var(--f-num); letter-spacing: .1em; text-transform: uppercase; color: var(--chrome); margin-right: 5px; }
.flag { font-size: 12px; margin-top: 6px; color: var(--serious); }
.flag::before { content: "\\25C6 "; }
.note { font-size: 13px; color: var(--text-2); margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line); }
.issues li { font-size: 13px; color: var(--text-2); margin: 4px 0; }
code { font: 12px var(--f-num); color: var(--chrome); }
footer { margin-top: 40px; font: 11px var(--f-num); letter-spacing: .14em; color: var(--muted); text-transform: uppercase; }
@media (max-width: 640px) {
  .hud { grid-template-columns: 1fr; } .tminus { text-align: left; } .tminus .what { margin-left: 0; }
  .lane { grid-template-columns: 1fr; gap: 0; margin-bottom: 4px; }
  .lane.axis > div:first-child { display: none; }
  ul.att > li { grid-template-columns: 1fr; gap: 4px; }
  .runway li { grid-template-columns: 1fr 1fr; }
  .runway .txt { grid-column: 1 / -1; } .rw { grid-column: 1 / -1; }
}
@media (prefers-reduced-motion: no-preference) {
  .now { animation: blink 2.4s ease-in-out infinite; }
  @keyframes blink { 50% { opacity: .55; } }
}
"""

JS = """
const tip = document.createElement('div');
tip.className = 'tip'; tip.hidden = true; document.body.append(tip);
function place(x, y) {
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.max(8, Math.min(x - w / 2, innerWidth - w - 8)) + 'px';
  tip.style.top = (y - h - 12 < 8 ? y + 16 : y - h - 12) + 'px';
}
function show(e) {
  if (e.target.closest && e.target.closest('svg.ts')) return;
  const m = e.target.closest && e.target.closest('[data-tip]');
  if (!m) { tip.hidden = true; return; }
  tip.textContent = m.dataset.tip; tip.hidden = false;
  const r = m.getBoundingClientRect();
  place(r.left + r.width / 2, r.top);
}
addEventListener('pointerover', show); addEventListener('focusin', show);
addEventListener('scroll', () => { tip.hidden = true; }, true);
// crosshair readout on the time-series charts
document.querySelectorAll('svg.ts').forEach(svg => {
  const d = JSON.parse(svg.dataset.series), line = svg.querySelector('.cross'), n = d.days.length;
  const x0 = +svg.dataset.x0, x1 = +svg.dataset.x1;
  function at(e) {
    const r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
    const x = (e.clientX - r.left) / r.width * vb.width;
    const i = Math.max(0, Math.min(n - 1, Math.round((x - x0) / (x1 - x0) * (n - 1))));
    const cx = x0 + (x1 - x0) * i / Math.max(1, n - 1);
    line.setAttribute('x1', cx); line.setAttribute('x2', cx); line.style.display = '';
    let total = 0;
    const rows = d.series.map(s => { const v = s.values[i]; total += v || 0;
      return s.name + '  ' + (v == null ? '-' : (+v.toFixed(1)) + (d.unit ? ' ' + d.unit : '')); });
    tip.textContent = d.days[i] + '\\n' + rows.reverse().join('\\n') + '\\ntotal  ' + (+total.toFixed(1)) + (d.unit ? ' ' + d.unit : '');
    tip.hidden = false; place(e.clientX, e.clientY);
  }
  svg.addEventListener('pointermove', at);
  svg.addEventListener('pointerleave', () => { line.style.display = 'none'; tip.hidden = true; });
});
// live countdown to the next deadline
const clock = document.getElementById('tminus');
if (clock) {
  const target = new Date(clock.dataset.target + 'T00:00:00');
  const pad = n => String(n).padStart(2, '0');
  const tick = () => {
    let s = Math.round((target - new Date()) / 1000), sign = 'T-';
    if (s < 0) { s = -s; sign = 'T+'; }
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    clock.textContent = sign + pad(d) + ':' + pad(h) + ':' + pad(m) + ':' + pad(s % 60);
    clock.classList.toggle('soon', sign === 'T+' || d < 3);
  };
  tick(); setInterval(tick, 1000);
}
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


def section(idx, title, *content, lede=""):
    head = f'<h2><span class="idx">{idx:02d} //</span>{escape(title)}</h2>'
    return head + (f'<p class="lede">{escape(lede)}</p>' if lede else "") + "".join(content)


# ---------------------------------------------------------------- header + tiles

def header(stats, projects, today, now):
    alerts = sum(1 for label, _ in agg.attention(projects, today) if label in ALERT_KINDS)
    open_n = sum(1 for p in projects if p.status != "done")
    nd = stats["next_deadline"]
    if nd:
        days = (nd[0] - today).days
        clock = (f'<div class="clock" id="tminus" data-target="{nd[0].isoformat()}">'
                 f'T-{max(days, 0):02d}:00:00:00</div>'
                 f'<div class="what">{escape(day(nd[0]))} / {escape(nd[1])}: {escape(nd[2] or "deadline")}</div>')
    else:
        clock = '<div class="clock">--:--:--:--</div><div class="what">No deadlines set</div>'
    return (f'<header class="hud"><div><div class="code">Status grid // day {today.timetuple().tm_yday} of {today.year}</div>'
            '<h1>Project control</h1>'
            f'<div class="sys"><b>{open_n}</b> projects online / <b>{alerts}</b> alert{"s" if alerts != 1 else ""} / '
            f'generated {escape(now)}</div></div>'
            f'<div class="tminus"><div class="k">Next deadline</div>{clock}</div></header>')


def sparkline(values, color, kind="line", height=30, width=200, label=""):
    """Tiny SVG trend: a 2px line (with a last-point marker) or thin bars. None values are skipped."""
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if not pts:
        return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}: no data"></svg>'
    n, top = max(1, len(values) - 1), max(v for _, v in pts) or 1
    x = lambda i: i / n * (width - 4) + 2
    y = lambda v: height - 3 - v / top * (height - 6)
    if kind == "bars":
        w = max(1.0, (width - 4) / len(values) - 1)
        marks = "".join(f'<rect x="{x(i) - w / 2:.1f}" y="{y(v):.1f}" width="{w:.1f}" height="{height - 3 - y(v):.1f}" '
                        f'rx="1" style="fill:{color}"/>' for i, v in pts if v)
        base = f'<line x1="2" x2="{width - 2}" y1="{height - 2.5}" y2="{height - 2.5}" class="gridline"/>'
        return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">{base}{marks}</svg>'
    path = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in pts)
    lx, lv = pts[-1]
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">'
            f'<polyline points="{path}" fill="none" style="stroke:{color}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
            f'<circle cx="{x(lx):.1f}" cy="{y(lv):.1f}" r="3" style="fill:{color};stroke:var(--panel)" stroke-width="2"/></svg>')


def tiles(stats, projects, today, hist):
    open_ = [p for p in projects if p.status != "done"]
    lo, hi = sum(span(p)[0] for p in open_), sum(span(p)[1] for p in open_)
    ready = sum(p.hours for p in open_ if p.status == "active")
    total = stats["hours"] or 1
    own = stats["owners"]
    acts = sum(own.values()) or 1
    att = agg.attention(projects, today)
    alerts = [label for label, _ in att if label in ALERT_KINDS]
    kinds = ", ".join(f"{k.lower()} {alerts.count(k)}" for k in ALERT_KINDS if k in alerts) or "all clear"
    by = stats["by_status"]
    status_line = " / ".join(f"{s} {by[s]}" for s in agg.STATUSES if by[s] and s != "done") or "none"

    def tile(k, v, d, extra="", cls=""):
        return (f'<div class="panel tile{cls}"><div class="k">{escape(k)}</div><div class="v">{v}</div>'
                f'<div class="d">{escape(d)}</div>{extra}</div>')

    est = f"range {agg.fmt_hours(lo)}-{agg.fmt_hours(hi)} / " + (
        f'{stats["hours_est"]} estimated' if stats["hours_est"] else "all from hours_left")
    ready_tip = f"{agg.fmt_hours(ready)} h workable now of {agg.fmt_hours(stats['hours'])} h"
    hours_meter = (f'<div class="meter" {tipped(ready_tip)}>'
                   f'<i style="width:{ready / total * 100:.1f}%;background:var(--chrome)"></i></div>')
    owner_meter = '<div class="meter">' + "".join(
        f'<i style="width:{own[o] / acts * 100:.1f}%;background:{c}" {tipped(f"{name}: {own[o]} open actions")}></i>'
        for o, name, c in OWNERS if own[o]) + "</div>"
    momentum, mom_detail = "-", "no git history"
    spark = ""
    if hist:
        daily = [sum(s.commits.get(d, 0) for s in hist.projects.values()) for d in hist.days]
        writes = sum(1 for s in hist.projects.values() for d in s.updates if (today - d).days < agg.TREND_DAYS)
        momentum = str(sum(daily[-agg.TREND_DAYS:]))
        mom_detail = f"repo commits, last {agg.TREND_DAYS}d / {writes} status writes"
        spark = sparkline(daily, "var(--seq3)", "bars", label=f"Repo commits per day, last {len(daily)} days")
    return '<div class="tiles">' + "".join((
        tile("Hours ahead", f'~{agg.fmt_hours(stats["hours"])}<small>h</small>', est, hours_meter),
        tile("Open actions", str(sum(own.values())),
             f"me {own['me']} / client {own['client']} / claude {own['claude']}", owner_meter),
        tile("Alerts", str(len(alerts)), kinds, cls=" alert" if alerts else ""),
        tile("Momentum", momentum, mom_detail, spark),
        tile("Projects", str(len(open_)), status_line + (f" (+{by['done']} done)" if by["done"] else "")),
    )) + "</div>"


# ---------------------------------------------------------------- attention

def attention_section(projects, today):
    items = agg.attention(projects, today)
    if not items:
        return '<div class="panel"><p class="muted">Nothing needs attention.</p></div>'
    by_name = {p.name: p for p in projects}
    rows = []
    for label, text in items:
        chip = f'<span class="chip {STATUS_CLASS.get(label, "info")}">{escape(label)}</span>'
        name = text.split(" - ", 1)[0]
        if label.startswith("Waiting on") and name in by_name:
            owner = "me" if label.endswith("me") else "client"
            tasks = "".join(f"<li>{escape(t)}</li>" for o, t in by_name[name].actions if o == owner)
            rows.append(f'<li>{chip}<div><span class="pname">{escape(name)}</span><ul>{tasks}</ul></div></li>')
        else:
            rows.append(f"<li>{chip}<span>{escape(text)}</span></li>")
    return f'<div class="panel"><ul class="att">{"".join(rows)}</ul></div>'


# ---------------------------------------------------------------- 8-week trends

def area_chart(hist, series, unit, label, height=230):
    """Stacked area over the history days; series = [(name, colour, values)], bottom layer first.

    Starts the day before the first data point, so weeks before any status file existed are not drawn.
    Drawn at about its rendered width (half a page), so the 11px axis text stays readable."""
    first = next((i for i in range(len(hist.days)) if any(v[i] is not None for _, _, v in series)), 0)
    first = max(0, first - 1)
    days = hist.days[first:]
    series = [(nm, c, vals[first:]) for nm, c, vals in series]
    n = len(days)
    W, x0, x1, top_pad, bottom = 560, 34, 552, 10, height - 24
    totals = [sum((vals[i] or 0) for _, _, vals in series) for i in range(n)]
    peak = max(totals + [1])
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500) if peak / s <= 5)
    ymax = math.ceil(peak / step) * step
    X = lambda i: x0 + (x1 - x0) * i / max(1, n - 1)
    Y = lambda v: bottom - v / ymax * (bottom - top_pad)
    parts = []
    for t in range(0, int(ymax) + 1, step):
        parts.append(f'<line x1="{x0}" x2="{x1}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="gridline"/>'
                     f'<text x="{x0 - 6}" y="{Y(t) + 3:.1f}" text-anchor="end">{t}</text>')
    for i, d in enumerate(days):
        if d.weekday() == 0 and 20 < X(i) < W - 20:
            parts.append(f'<text x="{X(i):.1f}" y="{height - 6}" text-anchor="middle">{escape(day(d))}</text>')
    base = [0.0] * n
    for name, color, vals in series:
        upper = [base[i] + (vals[i] or 0) for i in range(n)]
        pts = " ".join(f"{X(i):.1f},{Y(upper[i]):.1f}" for i in range(n))
        back = " ".join(f"{X(i):.1f},{Y(base[i]):.1f}" for i in reversed(range(n)))
        parts.append(f'<polygon points="{pts} {back}" style="fill:{color};fill-opacity:.82;stroke:var(--panel)" '
                     'stroke-width="1.5" stroke-linejoin="round"/>')
        parts.append(f'<polyline points="{pts}" fill="none" style="stroke:{color}" stroke-width="2" '
                     'stroke-linejoin="round"/>')
        base = upper
    parts.append(f'<line class="cross" x1="0" x2="0" y1="{top_pad}" y2="{bottom}" style="display:none"/>')
    data = {"days": [d.isoformat() for d in days], "unit": unit,
            "series": [{"name": nm, "values": [None if v is None else round(v, 2) for v in vals]}
                       for nm, _, vals in series]}
    svg = (f'<svg class="ts" viewBox="0 0 {W} {height}" data-x0="{x0}" data-x1="{x1}" role="img" '
           f'aria-label="{escape(label)}" data-series="{escape(json.dumps(data))}">{"".join(parts)}</svg>')
    key = '<div class="key">' + "".join(f'<span><i class="sw" style="background:{c}"></i>{escape(nm)}</span>'
                                        for nm, c, _ in reversed(series)) + "</div>"
    weeks = [i for i, d in enumerate(days) if d.weekday() == 0] + [n - 1]
    head = "".join(f'<th class="n">{escape(day(days[i]))}</th>' for i in weeks)
    body = "".join(f'<tr><td>{escape(nm)}</td>' + "".join(
        f'<td class="n">{"-" if vals[i] is None else agg.fmt_hours(round(vals[i], 1))}</td>' for i in weeks) + "</tr>"
        for nm, _, vals in series)
    table = (f'<details><summary>Table view</summary><div class="scroll"><table><thead><tr><th>{escape(unit or "")}</th>'
             f'{head}</tr></thead><tbody>{body}</tbody></table></div></details>')
    return svg + key + table


def trend_sections(hist, projects, colors):
    if not hist:
        return '<div class="panel"><p class="muted">No git history in the status folder, so no trends yet.</p></div>'
    order = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    hours = [(p.name, colors[p.name], hist.projects[p.name].hours) for p in reversed(order)]
    owners = [(name, color, [(c[o] if c is not None else None) for c in
                             [_sum_owners(hist, order, i) for i in range(len(hist.days))]])
              for o, name, color in reversed(OWNERS)]
    est = [p.name for p in order if p.hours_est]
    note = (f'<p class="muted">Hours for {", ".join(est)} are estimated from effort_estimate. A flat line usually means '
            'hours_left was not re-estimated at the last writes.</p>') if est else (
        '<p class="muted">A flat line usually means hours_left was not re-estimated at the last writes.</p>')
    return ('<div class="grid2"><div>' + section(3, "Hours ahead, trend", '<div class="panel">',
                                                  area_chart(hist, hours, "h", "Hours ahead per project over time"),
                                                  note, "</div>", lede="Stacked by project, from past status files in git.")
            + "</div><div>" + section(4, "Open actions by owner, trend", '<div class="panel">',
                                       area_chart(hist, owners, "", "Open actions by owner over time"), "</div>",
                                       lede="Who the open next actions wait on, summed over all projects.")
            + "</div></div>")


def _sum_owners(hist, projects, i):
    total, seen = {"me": 0, "client": 0, "claude": 0}, False
    for p in projects:
        c = hist.projects[p.name].owners[i]
        if c is not None:
            seen = True
            for k in total:
                total[k] += c.get(k, 0)
    return total if seen else None


def heat_color(n):
    return next(c for lim, c in reversed(HEAT_STEPS) if n >= lim)


def heatmap_section(hist, projects, colors):
    if not hist:
        return ""
    order = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    days = hist.days
    n = len(days)
    W, lx, cw, rh = 760, 150, (760 - 150) / n, 22
    H = len(order) * rh + 26
    parts = []
    for r, p in enumerate(order):
        s = hist.projects[p.name]
        y = r * rh
        parts.append(f'<circle cx="8" cy="{y + rh / 2:.1f}" r="4" style="fill:{colors[p.name]}"/>'
                     f'<text x="18" y="{y + rh / 2 + 3.5:.1f}" style="fill:var(--text-2);font-size:9.5px">{escape(p.name)}</text>')
        for i, d in enumerate(days):
            c = s.commits.get(d, 0)
            wrote = d in s.updates
            tip = f"{p.name} / {day(d)}: {c} commit{'s' if c != 1 else ''}" + (" / status written" if wrote else "")
            x = lx + i * cw
            parts.append(f'<rect x="{x + .5:.1f}" y="{y + 2}" width="{cw - 1.5:.1f}" height="{rh - 4}" rx="1.5" '
                         f'style="fill:{heat_color(c)}" {tipped(tip)}/>')
            if wrote:
                parts.append(f'<circle cx="{x + cw / 2 - .5:.1f}" cy="{y + rh / 2:.1f}" r="2.6" '
                             'style="fill:none;stroke:var(--text)" stroke-width="1.4" pointer-events="none"/>')
    for i, d in enumerate(days):
        if d.weekday() == 0:
            parts.append(f'<text x="{lx + i * cw + cw / 2:.1f}" y="{H - 6}" text-anchor="middle" style="font-size:8.5px">{escape(day(d))}</text>')
    svg = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Repo commits and status writes per day, last 8 weeks" '
           f'style="display:block;width:100%;height:auto">{"".join(parts)}</svg>')
    key = ('<div class="key">' + "".join(
        f'<span><i class="sw" style="background:{c}"></i>{lab}</span>'
        for (_, c), lab in zip(HEAT_STEPS, ("0", "1-2", "3-5", "6-9", "10+")))
        + '<span>commits per day</span><span><i class="sw ring"></i>status written</span></div>')
    rows = "".join(
        f'<tr><td>{escape(p.name)}</td><td class="n">{sum(hist.projects[p.name].commits.values())}</td>'
        f'<td class="n">{sum(v for d, v in hist.projects[p.name].commits.items() if (days[-1] - d).days < 14)}</td>'
        f'<td class="n">{len(hist.projects[p.name].updates)}</td>'
        f'<td class="n">{max(hist.projects[p.name].updates).isoformat() if hist.projects[p.name].updates else "-"}</td></tr>'
        for p in order)
    table = ('<details><summary>Table view</summary><table><thead><tr><th>Project</th><th class="n">Commits 8w</th>'
             '<th class="n">Commits 14d</th><th class="n">Status writes 8w</th><th class="n">Last write</th></tr></thead>'
             f'<tbody>{rows}</tbody></table></details>')
    return section(5, "Activity pulse", f'<div class="panel scroll">{svg}{key}{table}</div>',
                   lede="Repo commits per day (status-bot commits left out) and the days a status was written.")


# ---------------------------------------------------------------- forecast, ring, priority, matrix

def forecast_section(projects, today):
    rows = [r for r in agg.forecast_rows(projects) if r[0].hours > 0]
    if not rows:
        return '<div class="panel"><p class="muted">No open hours to forecast.</p></div>'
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
        # an effort_estimate guess has no real end date; don't print one
        finish_text = "unknown (no hours_left)" if p.hours_est else day(finish)
        word ="starts when unblocked" if p.status == "blocked" else f"from {day(today + dt.timedelta(days=int(s_d)))}"
        hours = f"{agg.fmt_hours(p.hours)} h{' est.' if p.hours_est else ''}"
        cls = " hatch" if p.hours_est else ""
        cls += " blocked" if p.status == "blocked" else ""
        marks = [f'<i class="bar{cls}" style="left:{pos(s_d):.2f}%;width:{pos(e_d) - pos(s_d):.2f}%;'
                 f'background-color:{colors[p.name]}" '
                 + tipped(f"{p.name}: {hours}, {word}, done about {finish_text}") + "></i>"]
        if hi > lo:
            a, b = pos((start + lo) / per_day), pos((start + hi) / per_day)
            marks.append(f'<i class="whisk" style="left:{a:.2f}%;width:{b - a:.2f}%"></i>')
        session = agg.to_date(p.meta.get("last_session"))
        if session and (today - session).days <= back:
            marks.append(f'<i class="ses" style="left:{pos((session - today).days):.2f}%" '
                         + tipped(f"{p.name}: last session {day(session)}") + "></i>")
        missed = []
        for d, text in p.deadlines:
            if on_axis(d):
                marks.append(f'<i class="dl" style="left:{pos((d - today).days):.2f}%" '
                             + tipped(f"{day(d)}: {text or 'deadline'}") + "></i>")
                if p.status == "active" and not p.hours_est and finish > d:
                    missed.append(day(d))
        if missed:  # one line per project, not one per deadline
            risks.append(f"{p.name} runs to about {day(finish)} at this pace, past "
                         f"{len(missed)} deadline{'s' if len(missed) > 1 else ''}: {', '.join(missed)}.")
        lanes.append(f'<div class="lane"><div class="who-l">{escape(p.name)}'
                     f'<small>P{p.priority or "?"} / {escape(hours)}'
                     f'{" / blocked" if p.status == "blocked" else ""}</small></div>'
                     f'<div class="track">{grid}{"".join(marks)}</div></div>')
        table.append(f'<tr><td>{escape(p.name)}</td><td class="n">{escape(hours)}</td>'
                     f'<td>{escape(word)}</td><td class="n">{escape(finish_text)}</td></tr>')

    labels = "".join(f'<span style="left:{pos((m - today).days):.2f}%">{day(m)}</span>' for m in mondays
                     if abs((m - today).days) > ahead / 12)
    labels += f'<span class="today" style="left:{pos(0):.2f}%">today</span>'
    key = ('<div class="key">'
           '<span><i class="bar" style="position:static;width:22px;height:10px;background:var(--text-2)"></i>planned work</span>'
           '<span><i class="whisk" style="position:static;width:22px"></i>low-high range</span>'
           '<span><i class="ses" style="position:static;margin:0"></i>last session</span>'
           '<span><i class="dl" style="position:static;margin:0"></i>deadline</span>'
           '<span><i class="bar hatch" style="position:static;width:22px;height:10px;background-color:var(--text-2)"></i>estimated</span>'
           '<span><i class="bar blocked" style="position:static;width:22px;height:10px;background:var(--text-2)"></i>blocked, queued last</span>'
           '</div>')
    warn = "".join(f'<p class="warnline">{escape(r)}</p>' for r in risks)
    return (f'<div class="panel">{"".join(lanes)}'
            f'<div class="lane axis"><div></div><div class="track">{labels}</div></div>{key}{warn}'
            '<details><summary>Table view</summary><table>'
            '<thead><tr><th>Project</th><th class="n">Hours</th><th>Start</th><th class="n">Done about</th></tr></thead>'
            f'<tbody>{"".join(table)}</tbody></table></details></div>')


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


def ring(rows, total):
    r, width = 70, 26
    circ = 2 * math.pi * r
    gap = 2 if len(rows) > 1 else 0
    parts, start = [], 0.0
    ticks = "".join(
        f'<line x1="{105 + 95 * math.cos(a):.1f}" y1="{105 + 95 * math.sin(a):.1f}" '
        f'x2="{105 + (89 if k % 5 else 85) * math.cos(a):.1f}" y2="{105 + (89 if k % 5 else 85) * math.sin(a):.1f}" '
        f'style="stroke:{"var(--chrome)" if k % 5 == 0 else "var(--line-2)"}" stroke-width="1"/>'
        for k in range(60) for a in [k / 60 * 2 * math.pi - math.pi / 2])
    for label, hours, color, est in rows:
        length = hours / total * circ
        dash = f"{max(length - gap, 0.5):.2f} {circ:.2f}"
        tip = escape(f"{label}: {agg.fmt_hours(hours)} h ({hours / total:.0%}){' - estimated' if est else ''}")
        common = (f'cx="105" cy="105" r="{r}" fill="none" stroke-width="{width}" '
                  f'stroke-dasharray="{dash}" stroke-dashoffset="{-start:.2f}" transform="rotate(-90 105 105)"')
        parts.append(f'<circle class="slice" {common} style="stroke:{color}" tabindex="0" data-tip="{tip}" aria-label="{tip}"/>')
        if est:
            parts.append(f'<circle {common} style="stroke:url(#hatch)" pointer-events="none"/>')
        start += length
    return (
        '<svg viewBox="0 0 210 210" role="img" aria-label="Hours ahead per project">'
        '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><rect width="2" height="5" style="fill:var(--panel)"/></pattern></defs>'
        + ticks + f'<circle cx="105" cy="105" r="{r - width / 2 - 6}" fill="none" style="stroke:var(--line-2)" '
        'stroke-dasharray="2 4"/>' + "".join(parts) +
        f'<text x="105" y="104" text-anchor="middle" style="fill:var(--text);font-size:28px;font-weight:600">'
        f'{escape(agg.fmt_hours(total))}</text>'
        '<text x="105" y="124" text-anchor="middle" style="fill:var(--muted);font-size:10px;letter-spacing:2px">HOURS AHEAD</text>'
        '</svg>'
    )


def ring_section(projects):
    rows = slices(projects)
    total = sum(r[1] for r in rows)
    if not total:
        return '<div class="panel"><p class="muted">No open hours to chart.</p></div>'
    by_name = {p.name: p for p in projects}
    legend = "".join(
        f'<tr><td><span class="sw{" est" if est else ""}" style="background-color:{color};margin-right:6px"></span>'
        f'{escape(label)}</td><td class="n">{escape(agg.fmt_hours(h))}</td>'
        f'<td class="n muted">{escape(fmt_span(by_name[label])) if label in by_name else ""}</td>'
        f'<td class="n">{h / total:.0%}</td></tr>'
        for label, h, color, est in rows)
    note = ('Hatched = estimated from effort_estimate (no hours_left). ' if any(r[3] for r in rows) else "") + \
        "Hours use the midpoint of a range."
    return (f'<div class="panel"><div class="ringwrap">{ring(rows, total)}'
            '<table><thead><tr><th>Project</th><th class="n">Hours</th><th class="n">Range</th>'
            f'<th class="n">Share</th></tr></thead><tbody>{legend}</tbody></table></div>'
            f'<p class="muted">{note}</p></div>')


def priority_section(projects):
    colors = color_slots(projects)
    rows = [p for p in projects if p.status != "done" and p.priority and p.hours > 0]
    if not rows:
        return '<div class="panel"><p class="muted">No prioritised open work.</p></div>'
    top = max(p.hours for p in rows) * 1.1
    step = next(s for s in (2, 5, 10, 20, 50, 100, 1000) if top / s <= 5)
    ticks = range(0, int(top) + 1, step)
    lanes = []
    for level in range(min(p.priority for p in rows), max(p.priority for p in rows) + 1):
        here = sorted((p for p in rows if p.priority == level), key=lambda p: (p.hours, p.name))
        height = max(40, len(here) * 32)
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
    return f'<div class="panel">{"".join(lanes)}<div class="xaxis">{axis}</div></div>'


def matrix_section(projects):
    open_ = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    if not open_:
        return '<div class="panel"><p class="muted">No open projects.</p></div>'
    columns = (("Me", lambda p: sum(o == "me" for o, _ in p.actions), "--own-me"),
               ("Client", lambda p: sum(o == "client" for o, _ in p.actions), "--own-me"),
               ("Claude", lambda p: sum(o == "claude" for o, _ in p.actions), "--own-me"),
               ("Blockers", lambda p: len(p.blockers), "--crit"),
               ("Security", lambda p: len(p.security), "--crit"))
    peak = max(1, max(get(p) for p in open_ for _, get, _ in columns))

    def cell(n, var):
        if not n:
            return '<td class="c"><div class="zero">-</div></td>'
        strength = 12 + 30 * n / peak
        mark = "! " if var == "--crit" else ""
        return (f'<td class="c"><div style="background:color-mix(in srgb, var({var}) {strength:.0f}%, transparent)">'
                f'{mark}{n}</div></td>')

    head = "".join(f'<th class="c">{name}</th>' for name, _, _ in columns)
    body = "".join(
        f'<tr><td>{escape(p.name)}</td>{"".join(cell(get(p), var) for _, get, var in columns)}'
        f'<td class="nextm">{escape(p.actions[0][0]) if p.actions else "-"}</td></tr>' for p in open_)
    foot = "".join(f'<td class="c">{sum(get(p) for p in open_)}</td>' for _, get, _ in columns)
    return (f'<div class="panel scroll"><table class="mx"><thead><tr><th>Project</th>{head}<th>Next</th></tr></thead>'
            f'<tbody>{body}</tbody><tfoot><tr><td>Total</td>{foot}<td></td></tr></tfoot></table></div>')


# ---------------------------------------------------------------- deadlines, calendar, cards

def deadlines_section(projects, today):
    colors = color_slots(projects)
    rows = sorted((d, p.name, t) for p in projects if p.status != "done" for d, t in p.deadlines)
    if not rows:
        return '<div class="panel"><p class="muted">No deadlines in any status file.</p></div>'
    out = []
    for d, name, text in rows:
        days = (d - today).days
        cls = "crit" if days < 0 else "warn" if days <= agg.DUE_SOON_DAYS else "info"
        share = min(abs(days), RUNWAY_DAYS) / RUNWAY_DAYS * 100
        bar = (f'<div class="rw{" over" if days < 0 else ""}" {tipped(f"{agg.countdown(days)} ({RUNWAY_DAYS}-day scale)")}>'
               f'<i style="width:{max(share, 1.5):.1f}%;background:{colors[name]}"></i></div>')
        out.append(f'<li><span class="chip {cls}">{escape(agg.countdown(days))}</span><span class="date">{d}</span>'
                   f'<span class="txt">{escape(text or "deadline")}<small>{escape(name)}</small></span>{bar}</li>')
    return f'<div class="panel"><ul class="runway">{"".join(out)}</ul></div>'


def calendar_section(text):
    if text is None:
        return '<div class="panel"><p class="muted">Calendar list unavailable, see the aggregator output.</p></div>'
    return ('<div class="panel"><textarea id="cal-text" class="calbox" rows="14" readonly spellcheck="false" '
            f'aria-label="Calendar list">{escape(text)}</textarea>'
            '<div class="calbar"><button id="cal-copy" type="button">Copy list</button>'
            '<span id="cal-msg" class="muted" role="status"></span></div></div>')


def card(p, color, hist, today):
    who = lambda o: "" if o == "claude" else f'<span class="who">{escape(o)}</span>'
    acts = "".join(f"<li>{who(o)}{escape(t)}</li>" for o, t in p.actions)
    blockers = (f'<div class="flag">Blocked: {escape("; ".join(p.blockers))}</div>') if p.blockers else ""
    flags = "".join(f'<div class="flag">{escape(f)}</div>' for f in (
        p.drift and f"Drift: {p.drift}",
        p.stale_days > agg.STALE_DAYS and f"Stale: no session for {p.stale_days}d") if f)
    note = agg.as_text(p.meta.get("notes_for_planner"))
    hours_v = f'{"~" if p.hours_est else ""}{agg.fmt_hours(p.hours)}<small>h{" est" if p.hours_est else ""}</small>'
    session = agg.to_date(p.meta.get("last_session"))
    s = hist.projects.get(p.name) if hist else None
    hours_spark = sparkline(s.hours, color, label=f"{p.name} hours ahead, 8 weeks") if s else ""
    has_repo = bool(p.meta.get("repo"))
    commit_vals = [s.commits.get(d, 0) for d in hist.days] if s and has_repo else []
    commits_spark = sparkline(commit_vals, "var(--seq3)", "bars", label=f"{p.name} repo commits per day") \
        if commit_vals else ""
    commits_v = str(sum(commit_vals)) if has_repo else '-<small>no repo</small>'
    own = {o: sum(1 for x, _ in p.actions if x == o) for o, _, _ in OWNERS}
    n = sum(own.values()) or 1
    owner_bar = '<div class="meter" style="margin-top:6px">' + "".join(
        f'<i style="width:{own[o] / n * 100:.1f}%;background:{c}" {tipped(f"{name}: {own[o]}")}></i>'
        for o, name, c in OWNERS if own[o]) + "</div>"
    minis = (
        f'<div class="minis"><div class="mini"><div class="k">Hours</div><div class="v num">{hours_v}</div>{hours_spark}</div>'
        f'<div class="mini"><div class="k">Commits 8w</div><div class="v num">{commits_v}</div>{commits_spark}</div>'
        f'<div class="mini"><div class="k">Actions</div><div class="v num">{len(p.actions)}</div>{owner_bar}</div></div>')
    ago = "-" if not session else "today" if session >= today else f"{(today - session).days}d ago"
    return (f'<div class="panel card"><h3><span class="sw" style="background-color:{color};color:{color}"></span>'
            f'{escape(p.name)}<span class="tag">P{p.priority or "?"}</span>'
            f'<span class="tag {escape(p.status)}">{escape(p.status)}</span></h3>'
            f'<div class="prog">{escape(agg.as_text(p.meta.get("progress")) or "-")}'
            f'<br><span class="muted">Last session {escape(ago)}</span></div>'
            + minis + (f"<ul>{acts}</ul>" if acts else "") + blockers + flags
            + (f'<div class="note">{escape(note)}</div>' if note else "") + "</div>")


# ---------------------------------------------------------------- page

def build_html(projects, issues, today, calendar=None, hist=None):
    stats = agg.compute_stats(projects, today)
    open_ = sorted((p for p in projects if p.status != "done"), key=agg.sort_key)
    done = sorted((p for p in projects if p.status == "done"), key=lambda p: p.name)
    colors = color_slots(projects)
    now = f"{today.isoformat()}"
    body = [
        header(stats, projects, today, now),
        tiles(stats, projects, today, hist),
        section(1, "Needs attention", attention_section(projects, today)),
        section(2, "Forecast", forecast_section(projects, today),
                lede=f"If all open work ran in one line at {agg.WEEK_HOURS} h/week, workable projects first."),
        trend_sections(hist, projects, colors),
        heatmap_section(hist, projects, colors),
        '<div class="grid2"><div>', section(6, "Hours ahead", ring_section(projects)), "</div><div>",
        section(7, "Priority against size", priority_section(projects),
                lede="Top left is important and small. Bigger dot = more open actions."), "</div></div>",
        section(8, "Who holds what", matrix_section(projects),
                lede="Open actions by owner, plus risk flags. Next = who holds the first action."),
        section(9, "Deadline runway", deadlines_section(projects, today),
                lede=f"Bar length = time left on a {RUNWAY_DAYS}-day scale."),
        section(10, "Calendar list", calendar_section(calendar),
                lede="Paste into your calendar assistant. Every entry keeps its serial number between lists, so events get updated, "
                     "not added twice."),
        section(11, "Projects", '<div class="cards">' + "".join(card(p, colors[p.name], hist, today) for p in open_) + "</div>"
                if open_ else '<div class="panel"><p class="muted">No open projects.</p></div>'),
    ]
    if done:
        body.append(section(12, "Done", '<div class="panel"><ul>' + "".join(
            f"<li>{escape(p.name)} <span class=muted>({escape(agg.as_text(p.meta.get('last_session')))})</span></li>"
            for p in done) + "</ul></div>"))
    if issues:
        body.append(section(13, f"Validation issues ({len(issues)})", '<div class="panel"><ul class="issues">' + "".join(
            f"<li><code>{escape(n)}</code>: {escape('; '.join(m))}</li>" for n, m in sorted(issues.items()))
            + "</ul></div>", lede="Fix these in the status files; the next write clears them."))
    body.append("<footer>Generated by scripts/aggregate.py / data: projects/*/status.md and git history</footer>")
    return ("<!doctype html>\n<html lang=en><head><meta charset=utf-8>"
            '<meta name=viewport content="width=device-width, initial-scale=1">'
            '<meta name="color-scheme" content="dark">'
            f"<title>Project control</title><style>{CSS}</style></head>"
            f"<body><main>{''.join(body)}</main><script>{JS}</script></body></html>\n")
