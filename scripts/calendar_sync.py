"""Give every deadline and open action a lasting serial number and a date, and build the calendar list.

Called by aggregate.py; the list goes into the copy box in summary.html.
Serials live in tasks.json, because status files get rewritten: a reworded action keeps its serial
(fuzzy match), so a calendar assistant updates the event instead of adding a second one.
Actions without a deadline take their date from the forecast line, so the work always lines up:
a project's hours are shared across its own actions; client actions take no hours of yours.
"""
import datetime as dt
import json
import math
import textwrap
from dataclasses import dataclass
from difflib import SequenceMatcher

import aggregate as agg

FUZZY = 0.6        # text similarity that still counts as the same task
REMOVE_DAYS = 14   # how long a closed serial stays on the list, so it leaves the calendar
PRUNE_DAYS = 30    # after this a closed serial leaves tasks.json; "next" never goes back, so no reuse
TITLE_CHARS = 90

RULES = """Rules:
- Every entry has a unique serial number in square brackets. Keep it in the event title.
- Before adding, search my calendar for that serial. If an event has it, update that event's date and title to match this list. Never create a second event for the same serial.
- If no event has it, create an all-day event on the date.
- DEADLINE dates are fixed. PLANNED dates are my target order and can move between lists.
- Delete the events listed under REMOVE, if they exist. Change nothing else in my calendar."""


@dataclass
class Item:
    project: str
    kind: str  # deadline | task
    text: str
    date: dt.date
    who: str = ""
    id: str = ""


def norm(text):
    return " ".join(text.lower().split())


def load(path):
    """Read the registry. Raises on a damaged file: restarting at 1 would reuse serials."""
    if not path.is_file():
        return {"next": 1, "tasks": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("next"), int) or not isinstance(data.get("tasks"), dict):
        raise ValueError("unexpected structure")
    return data


def wanted(projects, today):
    """Everything that belongs on the calendar today, deadlines first."""
    items = [Item(p.name, "deadline", text or "deadline", d)
             for p in sorted(projects, key=agg.sort_key) if p.status != "done" for d, text in p.deadlines]
    per_day = agg.WEEK_HOURS / 7
    for p, start, end in agg.forecast_rows(projects):
        share = (end - start) / max(sum(o != "client" for o, _ in p.actions), 1)
        clock = start
        for owner, text in p.actions:
            clock += 0 if owner == "client" else share
            who = owner + (", blocked" if p.status == "blocked" else "")
            items.append(Item(p.name, "task", text, today + dt.timedelta(days=math.ceil(clock / per_day)), who))
    return items


def assign(registry, items, keep, today):
    """Match items to serials: same text, then reworded, then new. Close what is gone."""
    tasks = registry["tasks"]
    free = set(tasks)

    def same_slot(item, tid):
        return tasks[tid]["project"] == item.project and tasks[tid]["kind"] == item.kind

    def take(item, tid):
        tasks[tid].update(text=item.text, closed=None)
        tasks[tid].pop("purged", None)  # a restored project's task is back on the list
        free.discard(tid)
        item.id = tid

    for item in items:
        hits = [t for t in sorted(free) if same_slot(item, t) and norm(tasks[t]["text"]) == norm(item.text)]
        if hits:
            take(item, min(hits, key=lambda t: tasks[t]["closed"] is not None))  # prefer an open serial

    pairs = []
    for item in (i for i in items if not i.id):
        for tid in filter(lambda t: same_slot(item, t), free):
            ratio = SequenceMatcher(None, norm(item.text), norm(tasks[tid]["text"])).ratio()
            if ratio >= FUZZY:
                pairs.append((ratio, tid, item))
    for _, tid, item in sorted(pairs, key=lambda x: (-x[0], x[1])):
        if tid in free and not item.id:
            take(item, tid)

    for item in (i for i in items if not i.id):
        item.id = f"ST-{registry['next']:04d}"
        registry["next"] += 1
        tasks[item.id] = {"project": item.project, "kind": item.kind, "text": item.text,
                          "opened": today.isoformat(), "closed": None}

    for tid in free:
        if tasks[tid]["closed"] is None and tasks[tid]["project"] not in keep:
            tasks[tid]["closed"] = today.isoformat()

    for tid in [t for t in free if tasks[t]["closed"]
                and (today - dt.date.fromisoformat(tasks[t]["closed"])).days > PRUNE_DAYS]:
        del tasks[tid]


def title(text):
    return textwrap.shorten(text, TITLE_CHARS, placeholder="...")


def build_text(registry, items, today):
    def line(i):
        who = f" | {i.who}" if i.who else ""
        return f"{i.date} | [{i.id}] {i.project}: {title(i.text)}{who}"

    gone = [(tid, e) for tid, e in sorted(registry["tasks"].items()) if e["closed"] and not e.get("purged")
            and (today - dt.date.fromisoformat(e["closed"])).days <= REMOVE_DAYS]
    deadlines = sorted((i for i in items if i.kind == "deadline"), key=lambda i: (i.date, i.id))
    planned = sorted((i for i in items if i.kind == "task"), key=lambda i: (i.date, i.id))
    out = [f"CALENDAR LIST from my project status, {today}. Apply it to my calendar.", "", RULES, "",
           "Format: date | [serial] project: title | who does it (me, client or claude)", "",
           "DEADLINES"] + ([line(i) for i in deadlines] or ["none"])
    out += ["", "PLANNED"] + ([line(i) for i in planned] or ["none"])
    out += ["", "REMOVE"] + ([f"[{tid}] {e['project']}: {title(e['text'])}" for tid, e in gone] or ["none"])
    return "\n".join(out)


def update(path, projects, issues, today, log=print, save=True):
    """Update the registry and return the list, or None if serials can't be trusted right now.

    save=False builds the list without writing tasks.json (test runs with a made-up date).
    """
    try:
        registry = load(path)
    except (OSError, ValueError, AttributeError) as e:
        log(f"warn: calendar list skipped, cannot read {path.name}: {e}")
        return None
    items = wanted(projects, today)
    # an unreadable status file must not close its project's serials
    assign(registry, items, set(issues) - {p.name for p in projects}, today)
    if not save:
        return build_text(registry, items, today)
    try:
        agg.write_if_changed(path, json.dumps(registry, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    except OSError as e:
        log(f"warn: calendar list skipped, cannot write {path.name}: {e}")
        return None
    return build_text(registry, items, today)
