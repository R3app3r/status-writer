"""Everything a status-writer session needs in one call: time, projects, old status, repo activity, docs.

Usage:  python scripts/status_context.py [NAME] [--schema] [--root STATUS_ROOT]
Without NAME it prints the time and the project folders only. Reads; never writes.
"""
import argparse
import datetime as dt
import os
import re
import sys
import textwrap
from pathlib import Path

import aggregate as agg

DOC_RE = re.compile(r"(todo|backlog|playbook|milestone|changelog|roadmap)", re.I)
TASK_DOC_RE = re.compile(r"(todo|backlog|roadmap)", re.I)  # checkboxes elsewhere are rules, not work
DOC_SUFFIXES = {".md", ".txt", ""}
OPEN_RE = re.compile(r"^\s*[-*]\s*\[ \]\s*(.+)")  # "- [ ] item"
MAX_OPEN = 10
ITEM_CHARS = 140
MAX_COMMITS = 10
MEMORY_ROOT = Path.home() / ".claude" / "projects"


def doc_files(repo):
    found = []
    for folder in (repo, repo / "docs"):
        if folder.is_dir():
            found += sorted(f for f in folder.iterdir() if f.is_file() and DOC_RE.search(f.name)
                            and "archive" not in f.name.lower() and f.suffix.lower() in DOC_SUFFIXES)
    return found


def open_items(path):
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [m.group(1).strip() for m in map(OPEN_RE.match, lines) if m]


def memory_index(repo):
    """The Claude Code memory index for a repo folder (C:\\a\\b -> C--a-b), if there is one."""
    path = MEMORY_ROOT / re.sub(r"[^A-Za-z0-9]", "-", str(repo)) / "memory" / "MEMORY.md"
    return path if path.is_file() else None


def recent_commits(repo, since):
    auto = ["-E", "--invert-grep", f"--grep={agg.AUTO_COMMIT_RE}"]  # skip the aggregator's own commits
    r = agg.git(["log", "--no-merges", "--format=%cs %s", f"--since={since.isoformat()} 00:00",
                 "-n", str(MAX_COMMITS), *auto], repo)
    return r.stdout.strip().splitlines() if r and r.returncode == 0 else []


def main():
    agg.safe_console()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("name", nargs="?", help="project folder name")
    ap.add_argument("--schema", action="store_true", help="also print schema.md")
    ap.add_argument("--root", help="status root (folder that holds projects/); default: STATUS_ROOT")
    args = ap.parse_args()
    if args.root:
        os.environ["STATUS_ROOT"] = args.root

    _, projects_dir, _ = agg.paths()
    print("now:", dt.datetime.now().astimezone().isoformat(timespec="seconds"))
    names = sorted(p.name for p in projects_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))
    print("projects:", ", ".join(names) or "none")
    if args.schema:
        schema = Path(__file__).resolve().parent.parent / "schema.md"  # ships with the skill, not the data
        print(f"\n--- {schema}\n" + schema.read_text(encoding="utf-8").strip())
    if not args.name:
        return 0

    path = projects_dir / args.name / "status.md"
    if not path.is_file():
        print(f"\n--- {args.name}: no status.md yet (new project)")
        return 0
    print(f"\n--- {path}\n" + path.read_text(encoding="utf-8-sig").strip())
    try:
        meta, _ = agg.parse(path)
    except ValueError as e:
        print(f"warn: {e}")
        return 0

    repo = Path(str(meta["repo"])) if meta.get("repo") else None
    if not (repo and repo.is_dir()):
        print("\n--- no repo in the status file: find the docs by hand")
        return 0
    session = agg.to_date(meta.get("last_session"))
    if session:
        commits = recent_commits(repo, session)
        print(f"\n--- commits in {repo} since {session} ({len(commits)}, newest first, max {MAX_COMMITS})")
        print("\n".join(commits) or "none")
    for doc in doc_files(repo):
        if not TASK_DOC_RE.search(doc.name):
            print(f"\n--- {doc} ({doc.stat().st_size // 1024} KB)")
            continue
        items = open_items(doc)
        print(f"\n--- {doc} ({doc.stat().st_size // 1024} KB, {len(items)} open checkbox items, first {MAX_OPEN})")
        print("\n".join(f"- [ ] {textwrap.shorten(i, ITEM_CHARS, placeholder='...')}" for i in items[:MAX_OPEN])
              or "none")
    memory = memory_index(repo)
    if memory:
        print(f"\n--- {memory}\n" + memory.read_text(encoding="utf-8", errors="replace").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
