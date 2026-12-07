---
name: status-writer
description: Write or update a short project status.md for cross-model planning. Trigger when the user says "update status", "write status", "status update", or at the end of significant work. Do not use on routine turns, questions or aborted attempts.
license: MIT
metadata:
  author: Marton Rozsas
  version: "1.4.0"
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
- Folder name must equal the `project` field.
- Body: at most 200 words (the Todo/Playbook/Milestones lines included), facts only. No chat history, reasoning
  or code dumps. Only the schema's keys: the doc pointers go in the body.
- `priority`: integer 1-5, 1 = highest.
- `status: blocked` requires at least one item in `blockers`.
- `last_updated` = the time from step 1. `last_session` = today (`YYYY-MM-DD`).
- `next_actions`: 1-5 concrete steps, most important first. Start an action with `me:` when the
  user must do it (decide, post, log in, shoot photos) and `client:` when it waits on the client.
  No prefix = a Claude session can do it.
  - **One step per action, at most 140 characters.** Never glue tasks with `;`. If there are more
    than five, keep the five that matter now; the rest live in the todo doc the body points to.
  - **One owner per action.** "me: drop the PDF in, then Claude fills the table" is two actions:
    `me: drop the PDF in` and `Fill the table from the PDF (after the me: step)`.
  - A security step stands alone, so the summary lists that step and nothing else.
- `progress`: a short phrase or 0-100, at most 120 characters (`beta out, collecting feedback`).
  What happened goes in the body, not here.
- `notes_for_planner`: one sentence, at most 220 characters: the risk or dependency a planner must know.
- `hours_left`: always set it on an active or blocked project, and **re-estimate it on every write**
  (lower it as work gets done, raise it when scope grows). The trend charts and the forecast are built
  from it; without it the project shows as "estimated" and its line stays flat.
- `deadlines`: drop a deadline once it has passed and been dealt with; overdue ones stay until they are.
- Security items: say `rotate`, `secret`, `password`, `credential`, `leak` or `exposed` plainly so
  the summary lists them. Never write a key, token or password into the file.
- Optional keys, fill when known: `repo` (absolute repo path; enables the drift check and the
  commit activity chart), `hours_left` (number or `12-16`, see above), `deadlines`
  (`- YYYY-MM-DD what`; real due dates only, not history). Keep dates out of `notes_for_planner`
  when they belong in `deadlines`.
- Write only when the user asks or real work has ended. Never write on every turn.

## No file access (claude.ai chat)
Output the full `status.md` in a single code block and name its target path, so the user can save it and run the
aggregator.

## Output
Confirm the path, show the frontmatter you wrote and give the aggregator's result line. Don't paste the body
unless asked.
