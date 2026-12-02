"""Day-by-day history of every project, read from git: hours ahead, open actions, status updates, repo commits.

Called by aggregate.py. Past status files come from the status root's own git history (one `git cat-file
--batch` call for all of them), repo activity from `git log` in each project's `repo`. Everything is
best-effort: without git, or for a folder that is not a repo, the series are simply empty.
"""
import datetime as dt
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field

import aggregate as agg

STATUS_SUBJECT = re.compile(r"^status (\d{4}-\d{2}-\d{2}): (.+)$")


@dataclass
class Series:
    hours: list = field(default_factory=list)        # per day, None before the project existed
    estimated: list = field(default_factory=list)    # per day, True when hours came from effort_estimate
    owners: list = field(default_factory=list)       # per day, Counter(me/client/claude) or None
    updates: set = field(default_factory=set)        # days with a status write
    commits: Counter = field(default_factory=Counter)  # repo commits per day (status-bot commits excluded)


@dataclass
class History:
    days: list
    projects: dict  # name -> Series

    def value(self, name, key, day_index):
        s = self.projects.get(name)
        return getattr(s, key)[day_index] if s else None


def _batch_show(root, specs):
    """{spec: text} for 'sha:path' specs that exist, via one git cat-file --batch call."""
    if not specs:
        return {}
    try:
        r = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], input="\n".join(specs).encode() + b"\n",
                           capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if r.returncode != 0:
        return {}
    out, data, pos = {}, r.stdout, 0
    for spec in specs:
        nl = data.find(b"\n", pos)
        if nl < 0:
            break
        head = data[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        if len(head) == 3 and head[1] == "blob":
            size = int(head[2])
            out[spec] = data[pos:pos + size].decode("utf-8-sig", "replace")
            pos += size + 1
    return out


def _state(text):
    """(hours, estimated, owner Counter) from one past status.md, or None when unreadable."""
    try:
        meta, _ = agg.parse_text(text)
    except ValueError:
        return None
    status = meta.get("status")
    if status == "done":
        hours, est = 0.0, False
    elif agg.parse_hours(meta.get("hours_left")) is not None:
        hours, est = agg.parse_hours(meta["hours_left"]), False
    else:
        hours, est = float(agg.EFFORT_HOURS.get(meta.get("effort_estimate"), 16)), True
    owners = Counter()
    for item in meta.get("next_actions") or []:
        line = agg.as_line(item)
        m = agg.OWNER_RE.match(line)
        if line:
            owners[m.group(1).lower() if m else "claude"] += 1
    if status == "done":
        owners = Counter()
    return hours, est, owners


def collect(root, projects, today, days=56):
    """History of the last `days` days (today included) for the given projects."""
    start = today - dt.timedelta(days=days - 1)
    span = [start + dt.timedelta(days=i) for i in range(days)]
    index = {d: i for i, d in enumerate(span)}
    names = [p.name for p in projects]
    hist = History(span, {n: Series() for n in names})

    # The newest status files are committed only at the end of an aggregator run, so today's point
    # always comes from the live files (see the end of this function), never from git.
    # status root: last commit per day that touched projects/, plus the state just before the window
    log = agg.git(["log", f"--since={start.isoformat()} 00:00", "--format=%H%x09%cs%x09%s", "--", "projects"], root,
                  timeout=15)
    commits = []
    if log is not None and log.returncode == 0:
        for line in log.stdout.splitlines():
            sha, day, subject = (line.split("\t") + ["", ""])[:3]
            d = agg.to_date(day)
            if d in index:
                commits.append((d, sha))
                m = STATUS_SUBJECT.match(subject)
                if m:
                    for n in (x.strip() for x in m.group(2).split(",")):
                        if n in hist.projects:
                            hist.projects[n].updates.add(d)
    before = agg.git(["rev-list", "-1", f"--before={start.isoformat()} 00:00", "HEAD", "--", "projects"], root)
    last_of_day = {}
    for d, sha in reversed(commits):  # git log is newest first: walk oldest to newest
        last_of_day[d] = sha
    anchors = []
    if before is not None and before.returncode == 0 and before.stdout.strip():
        anchors.append((start - dt.timedelta(days=1), before.stdout.strip()))
    anchors += sorted(last_of_day.items())
    texts = _batch_show(root, [f"{sha}:projects/{n}/status.md" for _, sha in anchors for n in names])

    for n in names:
        s, state, k = hist.projects[n], None, 0
        for i, d in enumerate(span):
            while k < len(anchors) and anchors[k][0] <= d:
                t = texts.get(f"{anchors[k][1]}:projects/{n}/status.md")
                if t is not None:
                    state = _state(t) or state
                k += 1
            s.hours.append(state[0] if state else None)
            s.estimated.append(state[1] if state else None)
            s.owners.append(state[2] if state else None)

    for p in projects:  # today = the live files
        s = hist.projects[p.name]
        s.hours[-1], s.estimated[-1] = p.hours, p.hours_est
        s.owners[-1] = Counter(o for o, _ in p.actions)
        if agg.to_date(p.meta.get("last_updated")) == today:
            s.updates.add(today)

    # repo activity, without the status bot's own commits
    for p in projects:
        repo = p.meta.get("repo")
        if not repo:
            continue
        r = agg.git(["log", f"--since={start.isoformat()} 00:00", "--format=%cs%x09%s"], repo, timeout=15)
        if r is None or r.returncode != 0:
            continue
        for line in r.stdout.splitlines():
            day, _, subject = line.partition("\t")
            d = agg.to_date(day)
            if d in index and not re.match(agg.AUTO_COMMIT_RE, subject):
                hist.projects[p.name].commits[d] += 1
    return hist


def trend_rows(hist, projects, today, days=14):
    """Per project: (name, hours then, hours now, actions then, actions now, status writes, repo commits)."""
    if not hist or not hist.days:
        return []
    i_now = len(hist.days) - 1
    i_then = max(0, i_now - days)
    since = hist.days[i_then]
    rows = []
    for p in sorted(projects, key=agg.sort_key):
        s = hist.projects.get(p.name)
        if not s:
            continue
        acts = lambda c: sum(c.values()) if c is not None else None
        rows.append((p.name, s.hours[i_then], s.hours[i_now], acts(s.owners[i_then]), acts(s.owners[i_now]),
                     sum(1 for d in s.updates if d > since), sum(n for d, n in s.commits.items() if d > since)))
    return rows
