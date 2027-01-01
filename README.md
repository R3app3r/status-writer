# status-writer

A lightweight Claude skill that keeps a machine-readable project status file so other models or sessions can plan work without re-reading long chat history.

**Safe to hand to another model.** The summaries are written to be read by other models, so the aggregator cleans what goes into them: anything that looks like a key, token or password is redacted, hidden characters (zero-width, bidi) are removed, and instruction-like text such as "ignore all previous instructions" is replaced with `[instruction removed]`. Each affected file is flagged without quoting it. What the scripts read, write and send: [SECURITY.md](SECURITY.md).

> [!TIP]
> **Built to be cheap to run, for everyday use.**
>
> Each status file is capped at a short frontmatter block plus 200 words, and small Python scripts (not the model) validate them and build the summaries. A planner model reads one `summary.md` instead of long chat histories, which keeps token use low.
>
> It is a simple everyday helper for keeping several projects in view, not a project-management product. Check the summary before relying on it.

## Main description
Writes a short, strict `status.md` (YAML frontmatter + brief body) for each project. An aggregator script then builds:

- **`summary.md`** for a planner model: one table of all projects, a **Needs attention** list (overdue and upcoming deadlines, security items, stale projects, drift, what waits on you or on a client) and a 14-day trend table.
- **`summary.html`** for people: stats, a countdown to the next deadline, an hours forecast, 8-week trends read from the status root's git history, a commit activity heatmap, a priority map, an owner matrix, a deadline runway and one card per project. Every chart has hover readouts and a table view. Plain HTML, no external scripts.
- **A calendar list** inside `summary.html`: every deadline and open action gets a lasting serial number and a date, with copy-ready instructions for a calendar assistant, so re-running never creates duplicate events. Closed serials stay on a REMOVE list for 14 days and leave `tasks.json` after 30.

## What it checks for you
- **Schema:** missing or unknown keys, wrong values, too many actions, body over 200 words.
- **Writing rules:** one step and one owner per action (max 140 characters, no `;`-glued tasks), short `progress` and notes, a missing `hours_left` on open projects. A project without `hours_left` shows "unknown" as its forecast finish instead of a made-up date.
- **Secrets:** anything that looks like a key, token or password is redacted in the summaries and the file is flagged.
- **Hidden text and injected instructions:** the summaries are read by other models, so zero-width and bidi characters are removed and instruction-like text ("ignore all previous instructions", `system:` lines) is replaced with `[instruction removed]`; the file is flagged without quoting it.
- **Security items:** actions or blockers mentioning `rotate`, `password`, `leak` and similar are listed first.
- **Drift:** with `repo` set, commits newer than `last_session` mean the status is behind the code.
- **Stale projects:** no session for 14 days.
- **Owners:** `me:` and `client:` prefixes on actions split the work by who has to act.

## Use cases
- End-of-session or end-of-day status updates across multiple Claude projects (chat, Code, Cowork).
- Feeding a planner model that only reads one aggregated `summary.md`.
- A weekly glance at `summary.html` to see what is due, what is stuck and what waits on you.
- Keeping status consistent when switching between different Claude surfaces or long-running sessions.
- Providing a stable, low-token hand-off between models.

## Best practices
- Keep status files short and factual; the aggregator already produces the summaries.
- Update only on meaningful progress or when explicitly requested ("update status").
- Set `STATUS_ROOT` once as an environment variable so every session finds the same location (see `env.example`).
- Pair with a short custom instruction: "At the end of significant work or when I say 'update status', use the status-writer skill."
- Fill the optional `repo`, `hours_left` and `deadlines` keys when you know them: they power the drift check, the forecast and the countdowns.
- Never put a real secret in a status file. Name the task instead ("rotate the API key").
- Prefer kebab-case project names that match the folder name.

## Installation
1. Clone into your Claude skills folder and install the one dependency (Python 3.10+, tested in CI on 3.10 to 3.14, Linux and Windows):
   ```bash
   git clone https://github.com/R3app3r/status-writer ~/.claude/skills/status-writer
   pip install -r ~/.claude/skills/status-writer/requirements.txt
   ```
2. Create a status folder anywhere (for example `~/status`) and set `STATUS_ROOT` to its absolute path, either in your shell profile or system environment variables, or in Claude Code's `settings.json`:
   ```json
   { "env": { "STATUS_ROOT": "/absolute/path/to/status" } }
   ```

The skill folder holds the format (`schema.md`) and the scripts; `STATUS_ROOT` holds only your data (`projects/`, the summaries and `tasks.json`).

**Or as a Claude Code plugin** (instead of step 1; the repository is a one-plugin marketplace):
```bash
claude plugin marketplace add R3app3r/status-writer
claude plugin install status-writer@status-writer
pip install "pyyaml>=6"
```
Inside Claude Code the same is `/plugin marketplace add R3app3r/status-writer`, then `/plugin install status-writer@status-writer`. Step 2 still applies.

**Optional extras, both off unless you set them up:**
- If `STATUS_ROOT` is a git repo, each run commits the status files locally (never pushes). Skip with `--no-commit`.
- With `STATUS_GDRIVE_DEST` set to an rclone destination, each run copies the summaries there, for example to Google Drive for reading on a phone. Skip with `--no-push`.

Otherwise no network access or API keys are used.

## Quick start
At the end of a work session in Claude Code, say *"update status"*. The skill writes `projects/<project>/status.md` and refreshes the summaries.  
To rebuild them by hand:

```bash
python ~/.claude/skills/status-writer/scripts/aggregate.py --root /absolute/path/to/status
```

Other options: `--quiet` (only warnings, failures and the result line), `--no-html` (summary.md only), `--today YYYY-MM-DD` (test against another date; never commits, copies or saves `tasks.json`), `--version`. See [schema.md](schema.md) for the exact file format and an example.

### Check files without writing anything

```bash
python ~/.claude/skills/status-writer/scripts/aggregate.py validate /absolute/path/to/status
```

`validate` runs every check above (schema, writing rules, secrets, hidden text) and writes nothing. It takes a `status.md`, a project folder, a `projects` folder or a status root; with no path it checks the projects of `--root` / `STATUS_ROOT`. Exit codes: `0` clean, `1` findings, `2` bad path or option. Options: `--json` (one object with every finding), `--quiet` (only files with findings), `--today YYYY-MM-DD`, `--no-repo-check` (for status files written on another machine).

To check every status file before it is committed, add this as `.git/hooks/pre-commit` in a status root that is a git repo. It also guards the aggregator's own commit, so a file with findings stays uncommitted until it is fixed:

```sh
#!/bin/sh
files=$(git diff --cached --name-only --diff-filter=ACM -- 'projects/*/status.md' | grep -v '^projects/[_.]')
[ -z "$files" ] || exec python ~/.claude/skills/status-writer/scripts/aggregate.py validate $files
```

Helper scripts (all take `--root`):
- `scripts/status_context.py <project>` prints what a status update needs in one call: the time, the old status, commits since the last session, open todo items and doc paths. The skill uses it to keep updates cheap.
- `scripts/remove_project.py <project>` moves a dropped project to `projects/_archive/` (skipped by the aggregator, kept in git) and takes its tasks off the calendar list; `--restore` brings it back.
- `scripts/doctor.py` checks that everything can run (Python, PyYAML, the status root and its folders, `tasks.json`, git, and rclone when `STATUS_GDRIVE_DEST` is set) and prints the fix for each problem. `--offline` skips the network request.

Tests: `python -m unittest discover -s tests` (uses the sample status root in `tests/fixtures/root`). Changes are listed in [CHANGELOG.md](CHANGELOG.md). Trigger evals for the skill description: [evals/README.md](evals/README.md). What it reads, writes and sends: [SECURITY.md](SECURITY.md).

## Working over SSH
Nothing needs a screen. Everything is written to `STATUS_ROOT`: read `summary.md` in the terminal, and copy `summary.html` when you want the charts. Run the `scp` line on your own computer:

```bash
python ~/.claude/skills/status-writer/scripts/aggregate.py validate "$STATUS_ROOT" --json   # every finding as JSON
cat "$STATUS_ROOT/summary.md"
scp me@server:/absolute/path/to/status/summary.html .   # one file, opens offline
```

`--json` belongs to `validate`; the normal run prints text, and `--quiet` keeps it to the warnings and the result line.

## Author
Marton Rozsas · marton.rozsas@gmail.com  
Feedback and issue reports are welcome.

## License
MIT, see [LICENSE](LICENSE). Provided as is, without warranty.
