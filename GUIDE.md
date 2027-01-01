# status-writer guide

What the README leaves out. The format of a status file is in [schema.md](schema.md).

## The summaries

- **`summary.md`**, for a model: one table of all projects, a "Needs attention" list and the changes of the last 14 days.
- **`summary.html`**, for people: the next deadline, a forecast in hours, trends over 8 weeks from the git history of the status folder, commit activity, priorities, who holds what, deadlines and one card per project. It is one file without external scripts.
- **Calendar list**, inside `summary.html`: every deadline and open step has a number that stays the same, and a date. Copy the list to a calendar assistant; the numbers let it update events instead of adding them again. Closed numbers stay on a REMOVE list for 14 days and leave `tasks.json` after 30.

"Needs attention" lists, in this order: missed and near deadlines, statuses behind their repository, projects without a recent session, security steps, and what waits on you or on a client.

## Options of aggregate.py

| Option | What it does |
| --- | --- |
| `--root FOLDER` | the status folder; without it, `STATUS_ROOT` |
| `--quiet` | only warnings, failures and the result line |
| `--no-html` | writes `summary.md` only |
| `--no-commit` | no local git commit |
| `--no-push` | no copy to the cloud drive |
| `--today YYYY-MM-DD` | a test with another date; never commits, copies or saves `tasks.json` |

## Check files without writing anything

```bash
python ~/.claude/skills/status-writer/scripts/aggregate.py validate /full/path/to/status
```

It checks the format, the writing rules, secrets and hidden text. It takes a `status.md`, a project folder or the status folder. Exit codes: 0 clean, 1 findings, 2 wrong path or option. Options: `--json`, `--quiet`, `--today`, and `--no-repo-check` for files written on another computer.

To check every status file before a commit, save this as `.git/hooks/pre-commit` in a status folder that is a git repository. It also stops the script's own commit until the file is fixed:

```sh
#!/bin/sh
files=$(git diff --cached --name-only --diff-filter=ACM -- 'projects/*/status.md' | grep -v '^projects/[_.]')
[ -z "$files" ] || exec python ~/.claude/skills/status-writer/scripts/aggregate.py validate $files
```

## Copy to a cloud drive

Set `STATUS_GDRIVE_DEST` to an [rclone](https://rclone.org) destination, and each run copies the two summaries there, for example to read them on a phone. See [env.example](env.example).

## Helper scripts

All take `--root`.

- `scripts/status_context.py <project>` prints what an update needs in one call: the time, the old status, new commits, open todo items and where the documents are.
- `scripts/remove_project.py <project>` moves a project to `projects/_archive/` and takes its steps off the calendar list. `--restore` brings it back.
- `scripts/doctor.py` checks that everything can run and prints the fix for each problem. `--offline` skips the network request.

## Working over SSH

Nothing needs a screen. Read `summary.md` in the terminal, and copy `summary.html` to your own computer:

```bash
cat "$STATUS_ROOT/summary.md"
scp me@server:/full/path/to/status/summary.html .   # run this on your own computer
```

`validate --json` gives every finding as JSON; a normal run prints text.

## Tips

- Fill in `repo`, `hours_left` and `deadlines` when you know them: the warnings, the forecast and the countdown use them.
- Add this to your own instructions: "At the end of significant work, or when I say 'update status', use the status-writer skill."
- Name a security task without the secret: "rotate the API key".

## Tests

`python -m unittest discover -s tests`. Tests for when the skill is triggered: [evals/README.md](evals/README.md).
