# Trade Risk Journal

A small, dependency-free Python CLI for practising trading discipline on paper:
size a position from a fixed risk budget, log paper trades, and review results
in R multiples.

It places **no orders**, connects to **no broker**, and gives **no trade
signals**. It is a journal and a calculator, not financial advice.

Current version: **0.2.0** (see [CHANGELOG.md](CHANGELOG.md)).

## Why

Most beginners size positions by gut feel and judge results only in rupees or
dollars. This tool makes two habits mechanical:

1. Decide the maximum loss **before** entering (for example, 1% of capital).
2. Review every result in **R** (multiples of the amount risked), so a win and
   a loss can be compared fairly across symbols such as NIFTY, RELIANCE or
   XAUUSD.

## Requirements

- Python 3.10 or newer
- No third-party packages

## Usage

Calculate quantity for a ₹1,00,000 account risking 1% with entry 2500 and
stop 2480:

```bash
python3 trade_journal.py size --capital 100000 --risk-percent 1 --entry 2500 --stop 2480
```

Log a paper trade:

```bash
python3 trade_journal.py add --symbol XAUUSD --side long \
  --entry 2600 --stop 2590 --target 2620 --quantity 2 \
  --notes "Opening-range breakout, paper only"
```

Add `--exit-price` when the paper trade closes, and `--opened-on YYYY-MM-DD`
if you are logging it after the day it was opened. If you broke one of your
own rules, say so in the notes (for example `"rule break: moved my stop"`) —
the weekly review picks those up.

List and summarise logged trades:

```bash
python3 trade_journal.py list
python3 trade_journal.py stats
```

Trades are stored locally in `paper_trades.json` (use `--journal PATH` to
choose another file). Nothing is uploaded anywhere.

### Export to CSV

Write all logged trades, with computed planned risk, reward:risk, P&L and
R multiple, to a spreadsheet-friendly CSV file (P&L and R are blank for
trades still open):

```bash
python3 trade_journal.py export --output trades.csv
```

### Daily guardrails

Check a day's paper trading against your own limits — maximum daily loss
as a percentage of capital, and maximum trades per day. The report shows
the day's trades, realised P&L/R, and whether a limit is breached or being
approached. It is advisory only: it places no orders and blocks nothing.

```bash
python3 trade_journal.py guardrails --capital 100000 \
  --max-daily-loss-percent 2 --max-trades-per-day 3
```

Add `--date YYYY-MM-DD` to check a past day instead of today.

### Weekly review

Summarise a week of paper trades: trades logged, win rate, total and
average R, best and worst trade, and any rule-break notes.

```bash
# Last 7 days including today
python3 trade_journal.py review

# A specific week (7 days ending 27 Dec 2026)
python3 trade_journal.py review --end-date 2026-12-27

# An explicit period
python3 trade_journal.py review --start-date 2026-12-21 --end-date 2026-12-27
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

CI runs the same suite on Python 3.10–3.13 for every push and pull request.

## Roadmap

- Close or update an open paper trade in place (set its exit price later)
- Import trades back from CSV
- Per-symbol and per-setup breakdowns in the weekly review
- Optional chart screenshot attachment per trade

## Contributing

Issues and pull requests are welcome. Please keep the tool dependency-free,
paper-only and free of broker credentials or order placement. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT — see [LICENSE](LICENSE).
