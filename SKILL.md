---
name: status-writer
description: Write or update a short project status.md for cross-model planning. Trigger when the user says "update status", "write status", "status update", or at the end of significant work. Do not use on routine turns, questions or aborted attempts.
license: MIT
metadata:
  author: Marton Rozsas
  version: "1.1"
---

# Status Writer

Write a short, strict `status.md` that other models can read cheaply.

## Configuration
This skill folder ships the format (`schema.md`) and the scripts (`scripts/aggregate.py`, plus `report_html.py`
and `calendar_sync.py`, which it calls).  
Status data lives in `STATUS_ROOT`, an environment variable holding the absolute path of the status folder.  
If it is unset, ask the user once for the path and remember it for the session.

Expected layout:
```
$STATUS_ROOT/
├── projects/<project-name>/status.md
├── summary.md          (written by the aggregator, for planner models)
├── summary.html        (written by the aggregator, for people)
└── tasks.json          (task serial numbers, kept by the aggregator)
```

## Steps
1. **Pick the project name.** List `$STATUS_ROOT/projects/` and reuse an existing folder if it matches this
   project. New names are kebab-case. If unclear, ask once.
2. **Read the existing `status.md`** (if any) and keep fields that did not change, such as `priority`.
   Do not read other projects' files or `summary.md`.
3. **Find the project's todo, playbook and milestones docs.** Look in the repo root and `docs/` (names like
   `todo.md`, `TODO`, `backlog`, `*playbook*`, `milestones.md`, `CHANGELOG`), the project memory index if there is
   one, and playbooks linked from the user's global instructions. Skim only the open or latest sections: take
   `next_actions` from the open todo items and `progress` from the latest milestone. Don't read whole long files;
   grep for open items or read the newest section.
4. **Get the real time.** Don't guess it. Run:
   `python -c "import datetime;print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'))"`
5. **Overwrite** `$STATUS_ROOT/projects/<project>/status.md`, following `schema.md` in this skill folder exactly.
   Read the schema if it isn't already in context. End the body with three pointer lines (paths only, `none` if
   missing), so a planner knows where the detail lives without reading the repo:
   `Todo: <path(s)>` / `Playbook: <path(s)>` / `Milestones: <path(s)>`
6. **Run the aggregator** from this skill folder:
   `python <skill-folder>/scripts/aggregate.py --root "$STATUS_ROOT"`
   If it prints `warn` or `FAIL` for this project, fix the file and run it again. If it reports "Drift" for this
   project, the status is behind the repo: re-check `next_actions` and `progress`.

## Rules
- Folder name must equal the `project` field.
- Body: at most 200 words (the Todo/Playbook/Milestones lines included), facts only. No chat history, reasoning
  or code dumps. Only the schema's keys: the doc pointers go in the body.
- `priority`: integer 1-5, 1 = highest.
- `status: blocked` requires at least one item in `blockers`.
- `last_updated` = the time from step 4. `last_session` = today (`YYYY-MM-DD`).
- `next_actions`: 1-5 concrete steps, most important first. Start an action with `me:` when the user must do it
  (decide, post, log in, shoot photos) and `client:` when it waits on the client. No prefix = a Claude session
  can do it.
- Security items: say `rotate`, `secret`, `password`, `credential`, `leak` or `exposed` plainly so the summary
  lists them. Never write a key, token or password into the file.
- Optional keys, fill when known: `repo` (absolute repo path; enables the drift check), `hours_left` (number or
  `12-16`; from the todo or plan estimates, otherwise leave it out), `deadlines` (`- YYYY-MM-DD what`; real due
  dates only, not history). Keep dates out of `notes_for_planner` when they belong in `deadlines`.
- Write only when the user asks or real work has ended. Never write on every turn.

## No file access (claude.ai chat)
Output the full `status.md` in a single code block and name its target path, so the user can save it and run the
aggregator.

## Output
Confirm the path, show the frontmatter you wrote and give the aggregator's result line. Don't paste the body
unless asked.
