# status-writer

A lightweight Claude skill that keeps a machine-readable project status file so other models or sessions can plan work without re-reading long chat history.

> [!TIP]
> **Built to be cheap to run, for everyday use.**
>
> Each status file is capped at a short frontmatter block plus 200 words, and small Python scripts (not the model) validate them and build the summaries. A planner model reads one `summary.md` instead of long chat histories, which keeps token use low.
>
> It is a simple everyday helper for keeping several projects in view, not a project-management product. Check the summary before relying on it.

## Main description
Writes a short, strict `status.md` (YAML frontmatter + brief body) for each project. An aggregator script then builds:

- **`summary.md`** for a planner model: one table of all projects plus a **Needs attention** list (overdue and upcoming deadlines, security items, stale projects, drift, what waits on you or on a client).
- **`summary.html`** for people: stats, an hours forecast, a priority map, an owner matrix, deadlines and one card per project. Plain HTML, no external scripts.
- **A calendar list** inside `summary.html`: every deadline and open action gets a lasting serial number and a date, with copy-ready instructions for a calendar assistant, so re-running never creates duplicate events.

## What it checks for you
- **Schema:** missing or unknown keys, wrong values, too many actions, body over 200 words.
- **Secrets:** anything that looks like a key, token or password is redacted in the summaries and the file is flagged.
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
1. Clone into your Claude skills folder and install the one dependency (Python 3.10+, tested on 3.14):
   ```bash
   git clone https://github.com/R3app3r/status-writer ~/.claude/skills/status-writer
   pip install -r ~/.claude/skills/status-writer/requirements.txt
   ```
2. Create a status folder anywhere (for example `~/status`) and set `STATUS_ROOT` to its absolute path, either in your shell profile or system environment variables, or in Claude Code's `settings.json`:
   ```json
   { "env": { "STATUS_ROOT": "/absolute/path/to/status" } }
   ```

The skill folder holds the format (`schema.md`) and the scripts; `STATUS_ROOT` holds only your data (`projects/`, the summaries and `tasks.json`).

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

Other options: `--no-html` (summary.md only), `--today YYYY-MM-DD` (test against another date). See [schema.md](schema.md) for the exact file format and an example.

## Author
Marton Rozsas · marton.rozsas@gmail.com  
Feedback and issue reports are welcome.

## License
MIT, see [LICENSE](LICENSE). Provided as is, without warranty.
