# Trade Risk Journal

A small, dependency-free Python CLI for practising trading discipline on paper:
size a position from a fixed risk budget, log paper trades, and review results
in R multiples.

It places **no orders**, connects to **no broker**, and gives **no trade
signals**. It is a journal and a calculator, not financial advice.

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

Close it later by logging the exit price, then review:

```bash
python3 trade_journal.py list
python3 trade_journal.py stats
```

Trades are stored locally in `paper_trades.json` (use `--journal PATH` to
choose another file). Nothing is uploaded anywhere.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Roadmap

- CSV export for spreadsheet review
- Maximum daily-loss and trades-per-day guardrails
- Weekly review report (best/worst R, rule breaks from notes)
- Optional chart screenshot attachment per trade

## Contributing

Issues and pull requests are welcome. Please keep the tool dependency-free,
paper-only and free of broker credentials or order placement. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT — see [LICENSE](LICENSE).
