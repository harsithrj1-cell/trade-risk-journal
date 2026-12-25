# Changelog

All notable changes to Trade Risk Journal are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-25

### Added

- `export` command: write logged paper trades to a CSV file at a
  user-chosen path, including computed planned risk, reward:risk,
  P&L and R multiple (blank for open trades).
- `guardrails` command: advisory daily check against a maximum daily
  loss percentage and a maximum trades-per-day limit, reporting the
  day's trades, realised P&L/R, and breached or approached limits.
  Accepts `--date` so any day can be checked, not just today.
- `review` command: weekly review report for a chosen period
  (`--start-date` / `--end-date`, defaulting to the last 7 days) with
  win rate, total/average R, best and worst trade, and rule-break
  notes flagged from trade notes.
- `add --opened-on YYYY-MM-DD` to log a paper trade against the day
  it was opened.
- `--version` flag.
- GitHub Actions CI running the test suite on push and pull requests,
  plus bug-report and feature-request issue templates.

## [0.1.0] - 2026-12-25

### Added

- Initial release: `size`, `add`, `list` and `stats` commands for
  fixed-fractional position sizing and paper-trade journaling in
  R multiples. Dependency-free Python 3.10+, MIT licensed, paper-only:
  no orders, no broker connection, no signals.
