"""Aggregate projects/*/status.md into summary.md (planner) and summary.html (people).

Usage:  python scripts/aggregate.py [--root STATUS_ROOT] [--no-commit] [--no-html] [--no-push] [--quiet]
                                    [--today YYYY-MM-DD]
        python scripts/aggregate.py validate [PATH ...] [--root STATUS_ROOT] [--json] [--quiet]
                                    [--today YYYY-MM-DD] [--no-repo-check]
Root: --root, else the STATUS_ROOT environment variable, else the folder above scripts/.
Output depends only on the status files and today's date; files are rewritten
only when their content changes, so same-day reruns are no-ops.
With STATUS_GDRIVE_DEST set (any rclone destination, e.g. a Google Drive remote), the outputs are then copied there.
Exit codes: 0 ok, 1 a status file could not be read, 2 config or write error.
validate checks status files against schema.md and writes nothing. PATH is a status.md, a project
folder, a projects folder or a status root (default: the root's projects). Exit codes: 0 clean,
1 findings, 2 bad path or option.
"""
import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("ERROR: PyYAML missing. Run: pip install pyyaml")

__version__ = "1.4.0"
ROOT_DEFAULT = Path(__file__).resolve().parent.parent

REQUIRED = [
    "project", "last_updated", "status", "progress", "next_actions", "blockers",
    "effort_estimate", "priority", "last_session", "notes_for_planner",
]
OPTIONAL = ["repo", "hours_left", "deadlines"]
STATUSES = ["blocked", "active", "paused", "done"]  # also the sort order
EFFORT_HOURS = {"low": 4, "medium": 16, "high": 40}  # fallback when hours_left is missing
MAX_BODY_WORDS = 200
MAX_ACTIONS = 5
MAX_ACTION_CHARS = 140   # one step per action; longer ones are usually several tasks glued with ";"
MAX_PROGRESS_CHARS = 120  # a short phrase or 0-100; the story belongs in the body
MAX_NOTE_CHARS = 220     # notes_for_planner is one sentence
HISTORY_DAYS = 56        # window of the trend charts and the summary's trend table
TREND_DAYS = 14
MAX_FILE_BYTES = 8 * 1024
STALE_DAYS = 14
DUE_SOON_DAYS = 14
TABLE_ACTIONS = 3
WEEK_HOURS = 20  # hours of work per week: the pace of the forecast and planned dates
TASK_REGISTRY = "tasks.json"  # task serial numbers, see calendar_sync.py
GIT_TIMEOUT = 5
PUSH_TIMEOUT = 60
AUTO_COMMIT_RE = r"^status [0-9]{4}-[0-9]{2}-[0-9]{2}"  # commit() messages

OWNER_RE = re.compile(r"^(me|client)\s*:\s*", re.I)
SECURITY_RE = re.compile(
    r"\b(secrets?|passwords?|credentials?|leak(?:ed|s)?|exposed|rotate|vulnerab\w*|CVE-\d{4}-\d+)\b", re.I)
DEADLINE_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})\s*[:\-]?\s*(.*)$")
SECRET_RES = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|token)\s*[:=]\s*[^\s'\"]{6,}"),
]
LONG_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{32,}(?![A-Za-z0-9])")  # paths/kebab names have separators
NO_REDACT = {"repo"}  # filesystem paths, never shown as secrets
# Status files are read by other models: drop invisible characters and defuse instruction-like text.
HIDDEN_RE = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿]")
INJECTION_RE = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your)\b"
    r"[^.\n]{0,20}\b(?:instructions?|rules|prompts?|guidelines)\b"
    r"|^\s*(?:system|assistant|developer)\s*:|<\|im_(?:start|end)\|>|\byou are now\b", re.I | re.M)


@dataclass
class Project:
    name: str
    meta: dict
    body: str = ""
    warnings: list = field(default_factory=list)
    actions: list = field(default_factory=list)    # (owner, text), owner: me | client | claude
    blockers: list = field(default_factory=list)
    deadlines: list = field(default_factory=list)  # (date, text), sorted
    hours: float = 0.0
    hours_est: bool = False
    drift: str = ""
    stale_days: int = 0
    security: list = field(default_factory=list)
    secrets: int = 0

    @property
    def status(self):
        return self.meta.get("status") if self.meta.get("status") in STATUSES else "?"

    @property
    def priority(self):
        p = self.meta.get("priority")
        return p if isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 5 else None


# ---------- env ----------

def expand(value):
    """Expand ${VAR} references from os.environ (repeated for nested refs)."""
    for _ in range(5):
        new = re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)
        if new == value:
            break
        value = new
    return value


def load_env(path):
    """Minimal .env loader. Existing env vars win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (s.strip() for s in line.split("=", 1))
        os.environ.setdefault(key, value.strip('"').strip("'"))


def env_path(key, default, must_exist):
    """Path from env (with ${VAR} expansion), or default when unset or pointing nowhere.

    A stale value (e.g. the folder was moved) falls back to the default with a warning,
    so the scripts always work from wherever this folder lives.
    """
    raw = os.environ.get(key)
    if not raw:
        return Path(default)
    path = Path(expand(raw))
    if not must_exist(path):
        print(f"warn: ignoring {key}={raw} (not found), using {default}", file=sys.stderr)
        return Path(default)
    return path


def paths():
    """Return (root, projects_dir, summary_file). Default root = the folder above scripts/."""
    root = env_path("STATUS_ROOT", ROOT_DEFAULT, Path.is_dir)
    load_env(root / ".env")
    os.environ["STATUS_ROOT"] = str(root)  # so ${STATUS_ROOT} in other values means this root
    return (root, env_path("STATUS_PROJECTS_DIR", root / "projects", Path.is_dir),
            env_path("STATUS_SUMMARY_FILE", root / "summary.md", lambda p: p.parent.is_dir()))


# ---------- value helpers ----------

def as_text(value):
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return "" if value is None else str(value)


def as_line(item):
    """List item -> one string. YAML turns `- me: text` into {'me': 'text'}; undo that."""
    if isinstance(item, dict):
        return "; ".join(f"{as_text(k)}: {as_text(v)}" for k, v in item.items()).strip()
    return as_text(item).strip()


def to_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def parse_hours_range(value):
    """20, 7.5, '12-16', '~20h' -> (low, high); anything else -> None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return (float(value), float(value)) if value >= 0 else None
    if isinstance(value, str):
        m = re.fullmatch(r"\s*~?\s*(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*h?\s*", value)
        if m:
            lo, hi = float(m.group(1)), float(m.group(2) or m.group(1))
            if hi >= lo:
                return lo, hi
    return None


def parse_hours(value):
    """Hours as one number: a range becomes its midpoint; unparsable -> None."""
    span = parse_hours_range(value)
    return (span[0] + span[1]) / 2 if span else None


def parse_deadline(item):
    """'2026-11-15 what', {date: what} or a bare date -> (date | None, text)."""
    if isinstance(item, dict) and len(item) == 1:
        (key, value), = item.items()
        return to_date(key) or to_date(as_text(key)), as_text(value).strip()
    if isinstance(item, (dt.date, dt.datetime)):
        return to_date(item), ""
    m = DEADLINE_RE.match(as_text(item))
    return (to_date(m.group(1)), m.group(2).strip()) if m else (None, as_text(item))


def countdown(days):
    if days == 0:
        return "today"
    return f"in {days}d" if days > 0 else f"{-days}d overdue"


# ---------- safety ----------

def redact(text):
    """Replace anything that looks like a key, token or password. Returns (text, hits)."""
    hits = 0
    for rx in SECRET_RES:
        text, n = rx.subn("[REDACTED]", text)
        hits += n

    def long_token(m):
        nonlocal hits
        s = m.group(0)
        if re.search(r"[a-z]", s) and re.search(r"[A-Z]", s) and re.search(r"\d", s):
            hits += 1
            return "[REDACTED]"
        return s

    return LONG_TOKEN_RE.sub(long_token, text), hits


def redact_all(value, hits, where=""):
    """Clean every string in value. hits = [secrets, hidden chars, fields with injected instructions]."""
    if isinstance(value, str):
        text, hidden = HIDDEN_RE.subn("", value)
        text, n = redact(text)
        text, injected = INJECTION_RE.subn("[instruction removed]", text)
        hits[0] += n
        hits[1] += hidden
        if injected:
            hits[2].append(where)
        return text
    if isinstance(value, list):
        return [redact_all(v, hits, where) for v in value]
    if isinstance(value, dict):
        return {k: redact_all(v, hits, where) for k, v in value.items()}
    return value


def git(args, cwd, timeout=GIT_TIMEOUT):
    """Run git; return CompletedProcess, or None if git is missing or hangs."""
    try:
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def drift(repo, last_session):
    """'' if the repo has no commits after last_session, else a short description."""
    since = (last_session + dt.timedelta(days=1)).isoformat()
    # skip this script's own "status YYYY-MM-DD" commits (matters when the repo is the status root itself)
    auto = ["-E", "--invert-grep", f"--grep={AUTO_COMMIT_RE}"]
    r = git(["rev-list", "--count", f"--since={since} 00:00", *auto, "HEAD"], repo)
    if r is None or r.returncode != 0 or not r.stdout.strip().isdigit():
        return ""
    count = int(r.stdout.strip())
    if not count:
        return ""
    latest = git(["log", "-1", "--format=%cs", *auto], repo)
    latest = latest.stdout.strip() if latest and latest.returncode == 0 else "?"
    return f"{count} commit{'s' if count > 1 else ''} since last session {last_session} (latest {latest})"


# ---------- parse + validate ----------

def parse(path):
    """Return (frontmatter dict, body str). Raises ValueError on bad format."""
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"file is {size / 1024:.1f} KB (max {MAX_FILE_BYTES // 1024} KB), likely a chat dump")
    return parse_text(path.read_text(encoding="utf-8-sig"))


def parse_text(text):
    """Frontmatter + body from the text of a status.md (also used for past versions from git)."""
    m = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n(.*))?\Z", text, re.S)
    if not m:
        raise ValueError("no YAML frontmatter between '---' lines")
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        raise ValueError(f"bad YAML: {str(e).splitlines()[0]}")
    if not isinstance(meta, dict):
        raise ValueError("frontmatter is not a key/value mapping")
    return meta, (m.group(2) or "").strip()


def guard_warnings(hits):
    """Warnings for what redact_all removed. Never quotes the text: the summary is read by models too."""
    w = []
    if hits[0]:
        w.append(f"{hits[0]} possible secret(s) redacted - remove them from the file")
    if hits[1]:
        w.append(f"{hits[1]} hidden character(s) removed (zero-width or bidi) - check the file")
    if hits[2]:
        w.append(f"instruction-like text removed from {', '.join(sorted(set(hits[2])))} - check the file")
    return w


def clean_fields(meta, body):
    """Redact secrets, hidden characters and injected instructions. Returns (meta, body, hits)."""
    hits = [0, 0, []]
    meta = {k: v if k in NO_REDACT else redact_all(v, hits, k) for k, v in meta.items()}
    return meta, redact_all(body, hits, "body"), hits


def validate(meta, body, folder, today, check_repo=True):
    """Return a list of schema warnings (empty if clean)."""
    w = [f"missing '{k}'" for k in REQUIRED if k not in meta]
    w += [f"unknown key '{k}'" for k in meta if k not in REQUIRED + OPTIONAL]
    if meta.get("project") is not None and str(meta["project"]) != folder:
        w.append(f"project '{meta['project']}' != folder '{folder}'")
    status = meta.get("status")
    if "status" in meta and status not in STATUSES:
        w.append(f"status '{status}' not in {'|'.join(STATUSES)}")
    if "effort_estimate" in meta and meta["effort_estimate"] not in EFFORT_HOURS:
        w.append(f"effort_estimate '{meta['effort_estimate']}' not low|medium|high")
    p = meta.get("priority")
    if "priority" in meta and not (isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 5):
        w.append(f"priority '{p}' not an integer 1-5")
    for key in ("next_actions", "blockers", "deadlines"):
        if key in meta and not isinstance(meta[key], list):
            w.append(f"'{key}' is not a list")
    actions = meta.get("next_actions")
    if isinstance(actions, list):
        if len(actions) > MAX_ACTIONS:
            w.append(f"{len(actions)} next_actions (max {MAX_ACTIONS})")
        if not actions and status in ("active", "blocked"):
            w.append("no next_actions on an open project")
        for i, item in enumerate(actions, 1):
            line = as_line(item)
            m = OWNER_RE.match(line)
            text = line[m.end():] if m else line
            if len(text) > MAX_ACTION_CHARS:
                w.append(f"action {i} is {len(text)} chars (max {MAX_ACTION_CHARS}): one step per action")
            elif ";" in text and len(text) > 80:
                w.append(f"action {i} bundles several tasks with ';': split it")
            # Claude as the one doing the work; not claude.ai, Claude Code or a name like claude-status
            if m and re.search(r"\bclaude\b(?!\.ai\b|[\w-]|\s+code\b)", text, re.I):
                w.append(f"action {i} is '{m.group(1).lower()}:' but also names Claude: split the two owners")
    progress = as_text(meta.get("progress"))
    if len(progress) > MAX_PROGRESS_CHARS:
        w.append(f"progress is {len(progress)} chars (max {MAX_PROGRESS_CHARS}): a short phrase or 0-100, "
                 "details go in the body")
    note = as_text(meta.get("notes_for_planner"))
    if len(note) > MAX_NOTE_CHARS:
        w.append(f"notes_for_planner is {len(note)} chars (max {MAX_NOTE_CHARS}): one sentence")
    if status in ("active", "blocked") and meta.get("hours_left") is None:
        w.append("no hours_left: hours are estimated from effort_estimate")
    if status == "blocked" and not meta.get("blockers"):
        w.append("status is blocked but blockers is empty")

    updated, session = to_date(meta.get("last_updated")), to_date(meta.get("last_session"))
    if "last_updated" in meta and not updated:
        w.append(f"last_updated '{as_text(meta['last_updated'])}' is not ISO-8601")
    if "last_session" in meta and not session:
        w.append(f"last_session '{as_text(meta['last_session'])}' is not YYYY-MM-DD")
    if updated and updated > today:
        w.append(f"last_updated {updated} is in the future")
    if session and session > today:
        w.append(f"last_session {session} is in the future")
    if updated and session and session > updated:
        w.append(f"last_session {session} is after last_updated {updated}")
    if isinstance(meta.get("deadlines"), list):
        for item in meta["deadlines"]:
            if not parse_deadline(item)[0]:
                w.append(f"deadline '{as_line(item)}' does not start with YYYY-MM-DD")
    if meta.get("hours_left") is not None and parse_hours(meta["hours_left"]) is None:
        w.append(f"hours_left '{meta['hours_left']}' is not a number or range like 12-16")
    if check_repo and meta.get("repo") and not Path(str(meta["repo"])).is_dir():
        w.append(f"repo '{meta['repo']}' not found")

    words = len(body.split())
    if words > MAX_BODY_WORDS:
        w.append(f"body has {words} words (max {MAX_BODY_WORDS})")
    return w


def build_project(name, meta, body, today):
    meta, body, hits = clean_fields(meta, body)
    p = Project(name=name, meta=meta, body=body, secrets=hits[0])
    p.warnings = guard_warnings(hits) + validate(meta, body, name, today)
    meta.setdefault("project", name)

    raw_actions = meta.get("next_actions") if isinstance(meta.get("next_actions"), list) else []
    for item in raw_actions:
        text = as_line(item)
        m = OWNER_RE.match(text)
        if text:
            p.actions.append((m.group(1).lower(), text[m.end():]) if m else ("claude", text))
    if isinstance(meta.get("blockers"), list):
        p.blockers = [t for t in (as_line(b) for b in meta["blockers"]) if t]
    if isinstance(meta.get("deadlines"), list):
        p.deadlines = sorted(d for d in (parse_deadline(i) for i in meta["deadlines"]) if d[0])

    if p.status == "done":
        p.hours = 0.0
    elif parse_hours(meta.get("hours_left")) is not None:
        p.hours = parse_hours(meta["hours_left"])
    else:
        p.hours, p.hours_est = float(EFFORT_HOURS.get(meta.get("effort_estimate"), 16)), True

    session = to_date(meta.get("last_session"))
    if session and p.status in ("active", "blocked"):
        p.stale_days = max(0, (today - session).days)
        if meta.get("repo") and Path(str(meta["repo"])).is_dir():
            p.drift = drift(Path(str(meta["repo"])), session)
    # only the clause that names the risk, not the whole action it was glued into
    clauses = lambda t: [c.strip() for c in re.split(r";\s+", t) if c.strip()]
    p.security = [c for _, t in p.actions for c in clauses(t) if SECURITY_RE.search(c)]
    p.security += [c for t in p.blockers for c in clauses(t) if SECURITY_RE.search(c)]
    return p


def load_projects(projects_dir, today, log=print):
    """Read every projects/<name>/status.md. Returns (projects, issues, failed)."""
    projects, issues, failed = [], {}, 0
    folders = sorted(p for p in projects_dir.iterdir()
                     if p.is_dir() and not p.name.startswith(("_", ".")))
    for folder in folders:
        name, path = folder.name, folder / "status.md"
        if not path.is_file():
            issues[name] = ["no status.md"]
            log(f"  skip  {name}: no status.md")
            continue
        try:
            meta, body = parse(path)
        except (ValueError, OSError, UnicodeDecodeError) as e:
            issues[name] = [f"unreadable: {e}"]
            failed += 1
            log(f"  FAIL  {name}: {e}")
            continue
        p = build_project(name, meta, body, today)
        if p.warnings:
            issues[name] = p.warnings
        projects.append(p)
        log(f"  {'warn' if p.warnings else 'ok':5} {name}" + (f": {'; '.join(p.warnings)}" if p.warnings else ""))
    return projects, issues, failed


# ---------- derived views ----------

def sort_key(p):
    return (STATUSES.index(p.status) if p.status in STATUSES else len(STATUSES),
            p.priority or 99, p.name)


def forecast_rows(projects):
    """One line of work in sort order, workable projects first: (project, start_h, end_h)."""
    open_ = sorted((p for p in projects if p.status in ("active", "blocked")),
                   key=lambda p: (p.status == "blocked", p.priority or 99, p.name))
    rows, clock = [], 0.0
    for p in open_:
        rows.append((p, clock, clock + p.hours))
        clock += p.hours
    return rows


def compute_stats(projects, today):
    open_ = [p for p in projects if p.status != "done"]
    upcoming = sorted((d, p.name, t) for p in open_ for d, t in p.deadlines if d >= today)
    return {
        "projects": len(projects),
        "by_status": Counter(p.status for p in projects),
        "hours": sum(p.hours for p in open_),
        "hours_est": sum(1 for p in open_ if p.hours_est),
        "owners": Counter(o for p in open_ for o, _ in p.actions),
        "next_deadline": upcoming[0] if upcoming else None,
    }


def attention(projects, today):
    """Ordered (label, text) items that need a look; only non-empty kinds appear."""
    open_ = sorted((p for p in projects if p.status != "done"), key=sort_key)
    items = []
    for d, name, text in sorted((d, p.name, t) for p in open_ for d, t in p.deadlines):
        days = (d - today).days
        if days < 0:
            items.append(("Overdue", f"{d} ({countdown(days)}) {name} - {text or 'deadline'}"))
        elif days <= DUE_SOON_DAYS:
            items.append(("Due", f"{d} ({countdown(days)}) {name} - {text or 'deadline'}"))
    items += [("Drift", f"{p.name} - {p.drift}; status.md may be out of date") for p in open_ if p.drift]
    items += [("Stale", f"{p.name} - no session for {p.stale_days}d")
              for p in open_ if p.stale_days > STALE_DAYS]
    items += [("Security", f"{p.name} - {t}") for p in open_ for t in p.security]
    for owner, label in (("me", "Waiting on me"), ("client", "Waiting on client")):
        for p in open_:
            tasks = [t for o, t in p.actions if o == owner]
            if tasks:
                items.append((label, f"{p.name} - {'; '.join(tasks)}"))
    return items


def fmt_hours(h):
    return f"{h:g}" if h == int(h) else f"{h:.1f}"


def cell(value):
    if isinstance(value, list):
        value = "; ".join(as_text(v) for v in value)
    return as_text(value).replace("|", "/").replace("\n", " ").strip() or "-"


def action_text(owner, text):
    return text if owner == "claude" else f"{owner}: {text}"


def trend_lines(hist, projects, today):
    """Markdown table: change over TREND_DAYS per project (hours, actions, status writes, repo commits)."""
    import history
    rows = history.trend_rows(hist, projects, today, TREND_DAYS)
    if not rows:
        return []
    fmt = lambda v: "-" if v is None else fmt_hours(v) if isinstance(v, float) else str(v)
    arrow = lambda a, b: f"{fmt(a)} -> {fmt(b)}" if a != b else fmt(b)
    out = [f"## Trend (last {TREND_DAYS} days)", "",
           "| Project | Hours ahead | Open actions | Status writes | Repo commits |", "|---|---|---|---|---|"]
    out += [f"| {n} | {arrow(h0, h1)} | {arrow(a0, a1)} | {w} | {c} |" for n, h0, h1, a0, a1, w, c in rows]
    return out + [""]


def build_summary(projects, issues, today, hist=None):
    s = compute_stats(projects, today)
    status_part = ", ".join(f"{k} {s['by_status'][k]}" for k in STATUSES + ["?"] if s["by_status"][k])
    est = f" ({s['hours_est']} estimated)" if s["hours_est"] else ""
    owners = s["owners"]
    out = [
        "# Project status summary",
        "",
        "Generated by scripts/aggregate.py. Do not edit by hand. Priority 1 = highest.",
        f"As of {today} | {s['projects']} projects ({status_part or 'none'}) | "
        f"~{fmt_hours(s['hours'])}h ahead{est} | {sum(owners.values())} open actions: "
        f"me {owners['me']}, client {owners['client']}, claude {owners['claude']}",
        "",
    ]
    items = attention(projects, today)
    if items:
        out += ["## Needs attention", ""] + [f"- **{label}:** {cell(text)}" for label, text in items] + [""]
    if hist is not None:
        out += trend_lines(hist, projects, today)

    open_ = sorted((p for p in projects if p.status != "done"), key=sort_key)
    if open_:
        out += [
            "## Projects",
            "",
            "| P | Project | Status | Progress | Hours | Last session | Next actions | Blockers | Note |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for p in open_:
            acts = [action_text(o, t) for o, t in p.actions[:TABLE_ACTIONS]]
            if len(p.actions) > TABLE_ACTIONS:
                acts.append(f"(+{len(p.actions) - TABLE_ACTIONS} more)")
            hours = f"~{fmt_hours(p.hours)} est." if p.hours_est else fmt_hours(p.hours)
            out.append("| " + " | ".join(cell(v) for v in (
                p.priority or "?", p.name, p.status, p.meta.get("progress"), hours,
                p.meta.get("last_session"), acts, p.blockers, p.meta.get("notes_for_planner"),
            )) + " |")
    elif not projects:
        out.append("_No projects yet. Add projects/<project>/status.md (see schema.md)._")

    done = sorted((p for p in projects if p.status == "done"), key=lambda p: p.name)
    if done:
        out += ["", "## Done", ""]
        out += [f"- {p.name} (last session {cell(p.meta.get('last_session'))}): "
                f"{cell(p.meta.get('notes_for_planner'))}" for p in done]
    if issues:
        out += ["", "## Validation issues", ""]
        out += [f"- `{name}`: {cell('; '.join(msgs))}" for name, msgs in sorted(issues.items())]
    return "\n".join(out) + "\n"


# ---------- output ----------

def write_if_changed(path, text):
    """Atomic write (temp file + replace). Returns True if the file changed."""
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except (OSError, UnicodeDecodeError):
        pass
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        for attempt in range(3):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:  # file briefly locked by an editor or viewer
                if attempt == 2:
                    raise
                time.sleep(0.3)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def commit(root, outputs, today):
    """Commit projects/ and the outputs to the local repo in root. Never pushes."""
    if not (root / ".git").is_dir():
        return "no git repo in root, commit skipped"
    targets = ["projects"] + [str(o.relative_to(root)) for o in outputs
                              if o.is_file() and o.parent == root]
    r = git(["add", "-A", "--", *targets], root)
    if r is None or r.returncode != 0:
        return "git add failed, commit skipped"
    staged = git(["diff", "--cached", "--name-only"], root)
    if staged is None or not staged.stdout.strip():
        return "nothing to commit"
    names = sorted({Path(f).parts[1] for f in staged.stdout.splitlines() if f.startswith("projects/")
                    and len(Path(f).parts) > 2})
    msg = f"status {today}" + (f": {', '.join(names)}" if names else ": summaries")
    r = git(["commit", "-q", "-m", msg], root, timeout=30)
    if r is None or r.returncode != 0:
        return "git commit failed: " + (r.stderr.strip().splitlines()[-1] if r and r.stderr.strip() else "?")
    return f"committed: {msg}"


def push(files, dest):
    """Copy the outputs to an rclone destination. Never fails the run; returns a log line."""
    if not dest:
        return "drive push skipped: STATUS_GDRIVE_DEST not set"
    exe = shutil.which("rclone")
    if not exe:
        return "warn: drive push skipped: rclone not found"
    for path in files:
        try:
            r = subprocess.run([exe, "copy", str(path), dest], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=PUSH_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"warn: drive push failed: {type(e).__name__}"
        if r.returncode:
            detail = r.stderr.strip().splitlines()[-1] if r.stderr.strip() else f"exit {r.returncode}"
            return f"warn: drive push failed: {detail}"
    return f"pushed {len(files)} file(s) to {dest}"


def safe_console():
    # Piped output on Windows defaults to cp1252, which cannot print e.g. "ő": use UTF-8
    # when piped, and never crash on an unprintable character.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")


# ---------- validate ----------

def check_file(path, today, check_repo=True):
    """Schema findings for one status file, as the aggregator would report them (empty = clean)."""
    try:
        meta, body = parse(path)
    except (ValueError, OSError, UnicodeDecodeError) as e:
        return [f"unreadable: {e}"]
    meta, body, hits = clean_fields(meta, body)
    return guard_warnings(hits) + validate(meta, body, path.parent.name, today, check_repo)


def status_targets(spec):
    """Status files named by a path: (path, exists). Raises FileNotFoundError for a bad path."""
    spec = Path(spec)
    if spec.is_file():
        return [(spec, True)]
    if not spec.is_dir():
        raise FileNotFoundError(f"not found: {spec}")
    if (spec / "status.md").is_file():
        return [(spec / "status.md", True)]
    if (spec / "projects").is_dir():  # a status root
        spec = spec / "projects"
    return [(f / "status.md", (f / "status.md").is_file()) for f in sorted(spec.iterdir())
            if f.is_dir() and not f.name.startswith(("_", "."))]


def validate_main(argv):
    ap = argparse.ArgumentParser(prog="aggregate.py validate",
                                 description="Check status files against schema.md; writes nothing.")
    ap.add_argument("paths", nargs="*", help="status.md, project folder, projects folder or status root "
                                             "(default: the projects of --root / STATUS_ROOT)")
    ap.add_argument("--root", help="status root (folder that holds projects/); default: STATUS_ROOT")
    ap.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    ap.add_argument("--quiet", action="store_true", help="print only files with findings and the result line")
    ap.add_argument("--today", help="check dates against this day (YYYY-MM-DD) instead of today")
    ap.add_argument("--no-repo-check", action="store_true",
                    help="do not require the repo path to exist (status files from another machine)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except ValueError:
        print(f"ERROR: --today '{args.today}' is not YYYY-MM-DD", file=sys.stderr)
        return 2
    if args.root:
        os.environ["STATUS_ROOT"] = args.root
    specs = args.paths or [paths()[1]]
    targets = []
    try:
        for spec in specs:
            targets += status_targets(spec)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    files = []
    for path, exists in targets:
        findings = check_file(path, today, not args.no_repo_check) if exists else ["no status.md"]
        files.append({"path": str(path), "project": path.parent.name, "ok": not findings,
                      "findings": findings})
    bad = sum(not f["ok"] for f in files)
    if args.json:
        import json
        print(json.dumps({"version": __version__, "today": today.isoformat(), "ok": not bad,
                          "checked": len(files), "with_findings": bad, "files": files},
                         indent=1, ensure_ascii=False))
    else:
        for f in files:
            if f["ok"]:
                if not args.quiet:
                    print(f"ok    {f['path']}")
                continue
            print(f"FAIL  {f['path']}")
            for msg in f["findings"]:
                print(f"      - {msg}")
        print(f"{len(files)} checked, {bad} with findings")
    return 1 if bad else 0


def main(argv=None):
    safe_console()
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["validate"]:
        return validate_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog="Subcommand: validate [PATH ...] checks status files without "
                                        "writing anything (validate --help).")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--root", help="status root (folder that holds projects/); default: STATUS_ROOT")
    ap.add_argument("--no-commit", action="store_true", help="skip the git commit")
    ap.add_argument("--no-html", action="store_true", help="skip summary.html")
    ap.add_argument("--no-push", action="store_true", help="skip the Google Drive copy")
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD), for testing; never commits, "
                                    "pushes or saves tasks.json, and the summaries show that date "
                                    "until the next normal run")
    ap.add_argument("--quiet", action="store_true",
                    help="print only warnings, failures and the result line")
    args = ap.parse_args(argv)
    if args.root:
        os.environ["STATUS_ROOT"] = args.root
    if args.today:  # a test date must never reach git or Drive
        args.no_commit = args.no_push = True
    say = (lambda *a, **k: None) if args.quiet else print
    notable = lambda msg: msg.startswith(("warn", "ERROR", "git", "no git"))

    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except ValueError:
        print(f"ERROR: --today '{args.today}' is not YYYY-MM-DD")
        return 2
    root, projects_dir, summary_file = paths()
    if not projects_dir.is_dir():
        print(f"ERROR: projects dir not found: {projects_dir}")
        return 2

    projects, issues, failed = load_projects(
        projects_dir, today, log=(lambda m: m.lstrip().startswith("ok") or print(m)) if args.quiet else print)
    try:
        import history
        hist = history.collect(root, projects, today, HISTORY_DAYS)
    except Exception as e:  # trends are optional; never block the summaries
        print(f"warn: history skipped: {type(e).__name__}: {e}")
        hist = None
    outputs = [(summary_file, build_summary(projects, issues, today, hist))]
    if not args.no_html:
        try:
            import calendar_sync
            import report_html
            calendar = calendar_sync.update(root / TASK_REGISTRY, projects, issues, today, save=not args.today)
            outputs.append((summary_file.with_suffix(".html"),
                            report_html.build_html(projects, issues, today, calendar, hist)))
        except Exception as e:  # the planner summary must still be written
            print(f"warn: summary.html skipped: {type(e).__name__}: {e}")

    for path, text in outputs:
        try:
            say(f"{'wrote' if write_if_changed(path, text) else 'unchanged':9} {path}")
        except OSError as e:
            print(f"ERROR: cannot write {path}: {e}")
            return 2
    results = []
    if not args.no_commit:
        results.append(commit(root, [p for p, _ in outputs] + [root / TASK_REGISTRY], today))
    if not args.no_push:
        results.append(push([p for p, _ in outputs if p.is_file()], os.environ.get("STATUS_GDRIVE_DEST")))
    for msg in results:
        (print if notable(msg) else say)(msg)
    print(f"{len(projects)} aggregated, {len(issues)} with issues, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
