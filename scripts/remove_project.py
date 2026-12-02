"""Remove a project from the status system, then rebuild the summaries.

Usage:
  python scripts/remove_project.py NAME [NAME ...]        archive and drop its calendar entries
  python scripts/remove_project.py NAME --keep-in-calendar   archive, but list its serials under
                                                             REMOVE for 14 days so the calendar
                                                             assistant deletes the events
  python scripts/remove_project.py NAME --restore          bring an archived project back

Nothing is deleted: the folder moves to projects/_archive/ (the aggregator skips it) and git keeps
the history. Afterwards aggregate.py runs as usual: summaries, plus the commit and rclone copy if set up.
Root: --root, else the STATUS_ROOT environment variable.
Exit codes: 0 ok, 2 bad name or config error, otherwise the aggregator's code.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import aggregate as agg
import calendar_sync


def archive(projects_dir, name, today):
    src, dest = projects_dir / name, projects_dir / "_archive" / name
    if not src.is_dir():
        if dest.is_dir():
            print(f"  {name}: already archived")
            return True
        print(f"ERROR: no project folder {src}")
        return False
    if dest.exists():
        dest = dest.with_name(f"{name}-{today}")
        if dest.exists():
            print(f"ERROR: {dest} already exists")
            return False
    dest.parent.mkdir(exist_ok=True)
    shutil.move(str(src), str(dest))
    print(f"  {name}: moved to {dest.relative_to(projects_dir.parent)}")
    return True


def restore(projects_dir, name):
    src, dest = projects_dir / "_archive" / name, projects_dir / name
    if not src.is_dir() or dest.exists():
        print(f"ERROR: cannot restore {name}: " + ("not in _archive" if not src.is_dir() else f"{dest} exists"))
        return False
    shutil.move(str(src), str(dest))
    print(f"  {name}: restored to projects/{name}")
    return True


def drop_from_calendar(registry_path, names, today):
    """Close the projects' serials and hide them from the REMOVE list. Serials are never reused."""
    try:
        registry = calendar_sync.load(registry_path)
    except (OSError, ValueError, AttributeError) as e:
        print(f"warn: calendar entries kept, cannot read {registry_path.name}: {e}")
        return
    hits = 0
    for entry in registry["tasks"].values():
        if entry["project"] in names and not entry.get("purged"):
            entry["closed"] = entry["closed"] or today.isoformat()
            entry["purged"] = True
            hits += 1
    agg.write_if_changed(registry_path,
                         json.dumps(registry, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"  calendar: {hits} serial(s) dropped from the list")


def main():
    agg.safe_console()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="+", metavar="NAME", help="project folder name(s)")
    ap.add_argument("--keep-in-calendar", action="store_true",
                    help="list the serials under REMOVE for 14 days instead of dropping them now")
    ap.add_argument("--restore", action="store_true", help="move archived projects back")
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD), for testing")
    ap.add_argument("--no-push", action="store_true", help="pass --no-push to the aggregator")
    ap.add_argument("--no-commit", action="store_true", help="pass --no-commit to the aggregator")
    ap.add_argument("--root", help="status root (folder that holds projects/); default: STATUS_ROOT")
    args = ap.parse_args()
    if args.root:  # the aggregator run below inherits it
        os.environ["STATUS_ROOT"] = args.root

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    root, projects_dir, _ = agg.paths()
    bad = [n for n in args.names if not n or n.startswith(("_", ".")) or Path(n).name != n]
    if bad or not projects_dir.is_dir():
        print(f"ERROR: invalid project name(s): {', '.join(bad)}" if bad else f"ERROR: no {projects_dir}")
        return 2

    if args.restore:
        ok = all([restore(projects_dir, n) for n in args.names])
    else:
        ok = all([archive(projects_dir, n, today) for n in args.names])
        if ok and not args.keep_in_calendar:
            drop_from_calendar(root / agg.TASK_REGISTRY, set(args.names), today)
    if not ok:
        return 2

    cmd = [sys.executable, str(Path(__file__).with_name("aggregate.py"))]
    cmd += [f for f, on in (("--no-push", args.no_push), ("--no-commit", args.no_commit)) if on]
    cmd += ["--today", args.today] if args.today else []
    sys.stdout.flush()  # keep this script's lines above the aggregator's
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
