# status-writer

Keeps one short status file per project, and turns them into one page that shows what needs you.

- **See all projects at a glance:** what is due, what is stuck, and what waits on you or on a client.
- **Start any AI session without retelling the story:** it reads one short summary instead of long chats.
- **Private by default:** plain files on your computer. Text that looks like a password or key is blanked out in the summaries.

![The summary page: hours ahead, open actions, the next deadline and a list of what needs attention](docs/summary.png)

The picture shows three made-up projects.

## Installation

You need Python 3.10 or newer.

1. Get the skill and its one package:
   ```bash
   git clone https://github.com/R3app3r/status-writer ~/.claude/skills/status-writer
   pip install -r ~/.claude/skills/status-writer/requirements.txt
   ```
2. Make a folder for your status files, and put its full path in Claude Code's `settings.json`:
   ```json
   { "env": { "STATUS_ROOT": "/full/path/to/status" } }
   ```

It is also a Claude Code plugin: `/plugin marketplace add R3app3r/status-writer`, then `/plugin install status-writer@status-writer`. You still need `pip install pyyaml` and step 2.

## Use it

At the end of a work session, say "update status". Claude writes `projects/<project>/status.md` and rebuilds two summaries in your status folder:

- `summary.html` for you: open it in a browser.
- `summary.md` for an AI model: give it this one file and ask what to do next.

A status file has the progress, up to five next steps, blockers, deadlines and a few sentences. Steps that start with `me:` or `client:` show who has to act. The format, with an example: [schema.md](schema.md).

To rebuild the summaries yourself:

```bash
python ~/.claude/skills/status-writer/scripts/aggregate.py --root /full/path/to/status
```

## What it warns you about

- deadlines that are close or missed
- projects without a session for more than 14 days
- a status that is older than the latest commits in the project's repository
- steps about passwords, keys or leaks
- files that are too long, unclear or wrongly filled in

## Good to know

- Nothing leaves your computer, unless you set up a copy to a cloud drive yourself.
- If the status folder is a git repository, each run makes a local commit. It never pushes.
- The filter for passwords, and the one for hidden instructions to an AI, catch common patterns and not everything. Keep secrets out of the files. Details: [SECURITY.md](SECURITY.md).

Calendar list, checks before a commit, cloud copy, helper scripts and working over SSH: [GUIDE.md](GUIDE.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## Author

Marton Rozsas, marton.rozsas@gmail.com. Feedback and issue reports are welcome.

## License

MIT, see [LICENSE](LICENSE).
