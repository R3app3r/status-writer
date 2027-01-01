---
name: status-writer
description: Write or update a short project status.md for cross-model planning. Trigger when the user says "update status", "write status", "status update", or at the end of significant work. Do not use on routine turns, questions or aborted attempts.
license: MIT
metadata:
  author: Marton Rozsas
  version: "1.4.1"
---

# Status Writer

Write a short, strict `status.md` that other models can read cheaply.

## Configuration
This skill folder ships the format (`schema.md`) and the scripts (`scripts/aggregate.py`, plus `history.py`,
`report_html.py` and `calendar_sync.py`, which it calls, and the helpers `status_context.py` and `doctor.py`).  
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
1. **Collect the context in one call:**
   `python <skill-folder>/scripts/status_context.py <project> --schema --root "$STATUS_ROOT"`
   (leave out `--schema` when `schema.md` is already in context). It prints the real time (use it, never guess),
   the project folders, the existing `status.md`, the repo's commits since `last_session`, the todo/backlog/roadmap
   docs with their first open items, the other doc paths and the project's memory index. Unsure of the name? Run it
   without `<project>` to list the folders; reuse a matching one, new names are kebab-case; if still unclear, ask once.
2. **Keep what did not change** in the old status, such as `priority`. Do not read other projects' files or
   `summary.md`.
3. **Read further only where that output falls short:** for example the newest section of a milestones doc for
   `progress`, or a playbook linked from the user's global instructions. Never whole long files. Take
   `next_actions` from this session's work, the open todo items and the commits shown.
4. **Overwrite** `$STATUS_ROOT/projects/<project>/status.md`, following `schema.md` in this skill folder exactly.
   End the body with three pointer lines (paths only, `none` if missing), so a planner knows where the detail
   lives without reading the repo:
   `Todo: <path(s)>` / `Playbook: <path(s)>` / `Milestones: <path(s)>`
5. **Run the aggregator** from this skill folder:
   `python <skill-folder>/scripts/aggregate.py --root "$STATUS_ROOT" --quiet`
   (prints only warnings, failures and the result line). If it prints `warn` or `FAIL` for this project, fix the
   file and run it again; the warnings name the rule (long or bundled actions, mixed owners, long progress or note,
   missing `hours_left`). If it reports "Drift" for this project, the status is behind the repo: re-check
   `next_actions` and `progress`. If it reports hidden characters or instruction-like text removed, clean the
   file. If the aggregator itself fails to run, `python <skill-folder>/scripts/doctor.py --root "$STATUS_ROOT"`
   names the cause and the fix.

## Rules
`schema.md` has the format, the limits and the prefixes. On top of it:
- `last_updated` is the time from step 1, `last_session` is today.
- More than five next actions: keep the five that matter now; the rest live in the todo doc the body points to.
- Split an action with two owners: "me: drop the PDF in, then Claude fills the table" becomes `me: drop the PDF in` and
  `Fill the table from the PDF (after the me: step)`. A security step stands alone.
- `hours_left`: lower it as work gets done, raise it when the scope grows; the trend charts stay flat otherwise.
- `deadlines`: drop one when it has passed and been dealt with; an overdue one stays until then.
- The three pointer lines count towards the 200 words of the body. They are not frontmatter keys.
- Write only when the user asks or real work has ended. Never write on every turn.

## No file access (claude.ai chat)
Output the full `status.md` in a single code block and name its target path, so the user can save it and run the
aggregator.

## Output
Confirm the path, show the frontmatter you wrote and give the aggregator's result line. Don't paste the body
unless asked.
