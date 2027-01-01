# Changelog

## 1.4.1

- SKILL.md no longer repeats `schema.md`, so each status write costs fewer tokens. The rules that are only in SKILL.md stay.
- `summary.html`: the Claude colour in the owner charts has clearly more contrast with the background (5.9 to 1 instead of 3.8 to 1). Me and Client are a little lighter too, so the three stay easy to tell apart.
- README: working over SSH. `SECURITY.md` and trigger evals for the skill description.

## 1.4.0

- `aggregate.py validate [PATH ...]` checks status files against `schema.md` without writing anything: the same schema, writing-rule, secret and hidden-text checks as the aggregator. Exit codes `0` clean, `1` findings, `2` bad path or option; `--json`, `--quiet`, `--today`, `--no-repo-check`. The README shows a pre-commit hook built on it.
- `aggregate.py --version`.
- Fixed: on Python 3.10 and 3.11, `summary.html` was skipped with a warning (a nested f-string that only 3.12 and later accept).
- Tests (`python -m unittest discover -s tests`) with a sample status root: parsing, every schema limit, redaction, the hidden-text guard, ordering, hours, `validate`, and safe test runs (`--today` never commits or saves `tasks.json`). CI runs them on Python 3.10 to 3.14 (Ubuntu) and 3.10 and 3.13 (Windows).
- Packaging: Claude Code plugin (`.claude-plugin/plugin.json` and a one-plugin `marketplace.json`). One version in `SKILL.md`, the script, the manifests and this file, checked in CI; a `vX.Y.Z` tag publishes a GitHub release with that version's notes. CI actions pinned to commit SHAs, read-only permissions, Dependabot for actions and pip.

## 1.3.0

- Hidden-text and injection guard: zero-width and bidi characters are removed and instruction-like text is replaced, with the file flagged but not quoted.
- `doctor.py` health check.
- CI validates `SKILL.md`.

## 1.2.0

- Cheaper status updates (`status_context.py`), 8-week trends from the status root's git history, safer test runs with `--today`, `remove_project.py`.

## 1.1.0

- Needs-attention list, HTML report, calendar list with lasting serial numbers, drift and secret checks.

## 1.0.0

- First public version.
