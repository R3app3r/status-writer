# status.md schema

One file per project: `projects/<project>/status.md`. The folder name must equal `project`.
Folders starting with `_` or `.` (e.g. `projects/_archive/`) are ignored by the aggregator.
Use exactly this YAML frontmatter + short body. No chat history.

```markdown
---
project: exact-name
last_updated: ISO-8601
status: active | blocked | paused | done
progress: qualitative or 0-100
next_actions:
  - concrete next step
blockers: []
effort_estimate: low | medium | high
priority: 1-5
last_session: date
notes_for_planner: one sentence
# optional:
repo: C:\absolute\path\to\repo
hours_left: 20
deadlines:
  - 2026-11-15 what is due
---
Brief factual summary only (max 200 words). No chat history.
```

## Required fields

| Field | Rule |
|---|---|
| `project` | Exact project name, kebab-case, same as the folder name. |
| `last_updated` | ISO-8601 timestamp of this write, e.g. `2026-11-02T14:30:00+01:00`. |
| `status` | One of `active`, `blocked`, `paused`, `done`. Use `blocked` only if `blockers` is non-empty. |
| `progress` | Integer 0-100, or a short phrase (`prototype works`, `in review`), max 120 characters. What happened goes in the body. |
| `next_actions` | List of 1-5 concrete steps, most important first. **One step and one owner per action, max 140 characters, no `;`-glued tasks.** Empty list only when `done`. See prefixes below. |
| `blockers` | List of short strings; `[]` when none. |
| `effort_estimate` | Remaining effort: `low`, `medium`, `high`. |
| `priority` | Integer 1-5, **1 = highest**. |
| `last_session` | Date of the last real work session, `YYYY-MM-DD`. |
| `notes_for_planner` | One sentence the planner should know (risk, dependency), max 220 characters. Put dates in `deadlines`. |

## Optional fields

| Field | Rule |
|---|---|
| `repo` | Absolute path of the project's git repo. Enables the drift check (commits newer than `last_session`) and the commit activity charts. |
| `hours_left` | Remaining work in hours: a number (`20`) or a range (`12-16`, midpoint is used). Set it on every active or blocked project and re-estimate it at every write: the trend charts are built from it. Without it the aggregator estimates from `effort_estimate` (low 4, medium 16, high 40), marks it "est." and warns. |
| `deadlines` | List of `YYYY-MM-DD what` strings. Only real dates something is due; not history. |

## next_actions prefixes

Who has to act, as the first word of an action:

- `me: ...` the user must do it (decisions, photos, account access, posting).
- `client: ...` waiting on the client.
- no prefix: a Claude session can do it.

Security items: name them plainly (`rotate`, `secret`, `password`, `credential`, `leak`, `exposed`)
so the aggregator lists them under "Security". Never write the secret itself.

Body: plain facts about current state, max 200 words. No transcripts, no reasoning, no code dumps,
no keys or passwords (the aggregator redacts anything that looks like one and flags the file).

## Example

```markdown
---
project: website-redesign
last_updated: 2026-11-02T14:30:00+01:00
status: active
progress: 60
next_actions:
  - Finish mobile nav component
  - "me: Send the client the staging link"
  - "client: Approve the new logo"
blockers: []
effort_estimate: medium
priority: 2
last_session: 2026-11-02
notes_for_planner: Logo approval gates the final colour pass.
repo: C:\Projects\website-redesign
hours_left: 12-16
deadlines:
  - 2026-11-20 launch
---
Home, about and contact pages are rebuilt and deployed to staging.
Mobile navigation and image optimisation remain.

Todo: todo.md
Playbook: none
Milestones: none
```

Quoting is optional: `- me: text` and `- "me: text"` both work (the aggregator turns YAML's
one-key mapping back into a string).
