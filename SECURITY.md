# Security

status-writer reads and writes plain files on your machine. This is what it touches, so you can judge what it can expose.

## What it reads

- The status files under `STATUS_ROOT` (`projects/<name>/status.md`) and `tasks.json`.
- For a project whose status sets `repo`: that repository's commit dates and subjects (`git log`), for the drift check and the activity chart. Nothing else from the repository.
- The commit history of `STATUS_ROOT` itself, for the trend charts.

## What it writes

- `summary.md` and `summary.html` (in `STATUS_ROOT`, or where `STATUS_SUMMARY_FILE` points) and `tasks.json` in `STATUS_ROOT`.
- A local git commit in `STATUS_ROOT` when it is a git repository (`--no-commit` skips it). It never pushes.

## What leaves the machine

Nothing, unless you set `STATUS_GDRIVE_DEST`. With it set, each run copies the summaries to that rclone destination (for example Google Drive); `--no-push` skips the copy for one run, and `--today` test runs never copy. The status files themselves are not copied.

## Guards

- Text that looks like a secret (common API key and token formats, private key headers, `password=`/`token:` style assignments, long random strings) is redacted in every output, and the file is flagged in the summary so you can fix the source.
- Zero-width and bidi control characters are removed, and instruction-like text aimed at a model is replaced, with the file flagged but not quoted.
- `aggregate.py validate` runs the same checks without writing anything, for a pre-commit hook.

The guards catch common patterns; they are not a secret scanner. Keep keys out of status files in the first place.

## Reporting a problem

For a vulnerability (for example a secret that gets past the redaction, or a way to make the aggregator write somewhere it should not), use GitHub's private reporting on this repository (Security > Report a vulnerability) if it is offered, or write to the email address under Author in the README. Please do not open a public issue with the details.
