#!/usr/bin/env python3
"""Paper-trading risk journal.

A small, dependency-free CLI for practising trade discipline:
size a position from a fixed risk budget, log paper trades, and
review results in R multiples. It places no orders and gives no
trade signals.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

__version__ = "0.2.0"

DEFAULT_JOURNAL = Path("paper_trades.json")

CSV_COLUMNS = [
    "opened_on",
    "symbol",
    "side",
    "entry",
    "stop",
    "target",
    "quantity",
    "exit_price",
    "status",
    "planned_risk",
    "reward_risk",
    "pnl",
    "r_multiple",
    "notes",
]

# Phrases in a trade's notes that flag it as a rule break in reviews.
RULE_BREAK_MARKERS = (
    "rule break",
    "rule-break",
    "rulebreak",
    "broke rule",
    "broke my rule",
    "broke the rule",
)

# Fraction of a daily limit at which the guardrail report starts warning
# that the limit is being approached (before it is actually breached).
WARNING_FRACTION = 0.8


@dataclass
class PaperTrade:
    symbol: str
    side: str  # "long" or "short"
    entry: float
    stop: float
    target: float
    quantity: float
    exit_price: float | None = None
    opened_on: str = ""
    notes: str = ""

    @property
    def risk_per_unit(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def planned_risk(self) -> float:
        return self.risk_per_unit * self.quantity

    @property
    def reward_risk(self) -> float:
        if self.risk_per_unit == 0:
            return 0.0
        return abs(self.target - self.entry) / self.risk_per_unit

    @property
    def pnl(self) -> float | None:
        if self.exit_price is None:
            return None
        direction = 1 if self.side == "long" else -1
        return direction * (self.exit_price - self.entry) * self.quantity

    @property
    def r_multiple(self) -> float | None:
        if self.pnl is None or self.planned_risk == 0:
            return None
        return self.pnl / self.planned_risk

    @property
    def is_closed(self) -> bool:
        return self.exit_price is not None

    def validate(self) -> None:
        if self.side not in {"long", "short"}:
            raise ValueError("side must be 'long' or 'short'")
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")
        if self.risk_per_unit == 0:
            raise ValueError("entry and stop cannot be equal")
        if self.side == "long" and not (self.stop < self.entry < self.target):
            raise ValueError("for a long trade, stop < entry < target is required")
        if self.side == "short" and not (self.target < self.entry < self.stop):
            raise ValueError("for a short trade, target < entry < stop is required")
        if self.opened_on:
            parse_date(self.opened_on)  # raises ValueError if malformed


def parse_date(value: str) -> date:
    """Parse an ISO ``YYYY-MM-DD`` date, raising ValueError with context."""
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"invalid date {value!r}: expected YYYY-MM-DD") from None


def position_size(capital: float, risk_percent: float, entry: float, stop: float) -> dict:
    """Return quantity and rupee/dollar risk for a fixed-fractional risk rule."""
    if capital <= 0:
        raise ValueError("capital must be positive")
    if not 0 < risk_percent <= 100:
        raise ValueError("risk_percent must be between 0 and 100")
    risk_per_unit = abs(entry - stop)
    if risk_per_unit == 0:
        raise ValueError("entry and stop cannot be equal")
    risk_budget = capital * risk_percent / 100
    quantity = int(risk_budget // risk_per_unit)
    return {
        "risk_budget": round(risk_budget, 2),
        "risk_per_unit": round(risk_per_unit, 4),
        "quantity": quantity,
        "actual_risk": round(quantity * risk_per_unit, 2),
    }


def load_trades(path: Path) -> list[PaperTrade]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [PaperTrade(**item) for item in raw]


def save_trades(path: Path, trades: list[PaperTrade]) -> None:
    path.write_text(
        json.dumps([asdict(t) for t in trades], indent=2) + "\n", encoding="utf-8"
    )


def summarise(trades: list[PaperTrade]) -> dict:
    closed = [t for t in trades if t.pnl is not None]
    wins = [t for t in closed if (t.pnl or 0) > 0]
    total_pnl = sum(t.pnl or 0 for t in closed)
    total_r = sum(t.r_multiple or 0 for t in closed)
    return {
        "trades_logged": len(trades),
        "closed_trades": len(closed),
        "open_trades": len(trades) - len(closed),
        "win_rate_percent": round(100 * len(wins) / len(closed), 2) if closed else None,
        "total_pnl": round(total_pnl, 2),
        "total_r": round(total_r, 3),
        "average_r": round(total_r / len(closed), 3) if closed else None,
    }


def _csv_value(value: float | None) -> str:
    """Format a number for CSV; blank when the value is not available."""
    if value is None:
        return ""
    return f"{value:.4f}".rstrip("0").rstrip(".") if value % 1 else f"{value:.1f}"


def export_csv(trades: list[PaperTrade], path: Path) -> int:
    """Write trades to ``path`` as CSV. Returns the number of rows written.

    Computed columns (planned risk, reward:risk, P&L, R multiple) are
    included; P&L and R are left blank for trades that are still open.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for trade in trades:
            writer.writerow(
                {
                    "opened_on": trade.opened_on,
                    "symbol": trade.symbol,
                    "side": trade.side,
                    "entry": _csv_value(trade.entry),
                    "stop": _csv_value(trade.stop),
                    "target": _csv_value(trade.target),
                    "quantity": _csv_value(trade.quantity),
                    "exit_price": _csv_value(trade.exit_price),
                    "status": "closed" if trade.is_closed else "open",
                    "planned_risk": _csv_value(round(trade.planned_risk, 4)),
                    "reward_risk": _csv_value(round(trade.reward_risk, 4)),
                    "pnl": _csv_value(
                        round(trade.pnl, 4) if trade.pnl is not None else None
                    ),
                    "r_multiple": _csv_value(
                        round(trade.r_multiple, 4)
                        if trade.r_multiple is not None
                        else None
                    ),
                    "notes": trade.notes,
                }
            )
    return len(trades)


def trades_between(
    trades: list[PaperTrade], start: date, end: date
) -> list[PaperTrade]:
    """Trades opened between ``start`` and ``end`` inclusive.

    Trades with a missing or malformed ``opened_on`` date are skipped,
    since they cannot be placed in any period.
    """
    selected = []
    for trade in trades:
        try:
            opened = parse_date(trade.opened_on)
        except ValueError:
            continue
        if start <= opened <= end:
            selected.append(trade)
    return selected


def daily_guardrails(
    trades: list[PaperTrade],
    capital: float,
    max_daily_loss_percent: float,
    max_trades_per_day: int,
    day: date,
) -> dict:
    """Advisory check of one day's paper trading against daily limits.

    Reports the trades logged on ``day``, realised P&L/R from closed
    trades, and whether the maximum daily loss or trades-per-day limit
    has been breached or is being approached (>= 80% of the loss limit,
    or one trade left before the trades limit). This only reports; it
    places no orders and blocks nothing.
    """
    if capital <= 0:
        raise ValueError("capital must be positive")
    if not 0 < max_daily_loss_percent <= 100:
        raise ValueError("max_daily_loss_percent must be between 0 and 100")
    if max_trades_per_day < 1:
        raise ValueError("max_trades_per_day must be at least 1")

    todays = trades_between(trades, day, day)
    closed = [t for t in todays if t.pnl is not None]
    realised_pnl = sum(t.pnl or 0 for t in closed)
    realised_r = sum(t.r_multiple or 0 for t in closed)
    max_daily_loss = capital * max_daily_loss_percent / 100
    realised_loss = max(0.0, -realised_pnl)

    breaches: list[str] = []
    warnings: list[str] = []

    if realised_loss >= max_daily_loss:
        breaches.append(
            f"daily loss limit breached: realised loss {realised_loss:.2f} "
            f"has reached the {max_daily_loss:.2f} limit "
            f"({max_daily_loss_percent:g}% of capital)"
        )
    elif realised_loss >= WARNING_FRACTION * max_daily_loss:
        warnings.append(
            f"daily loss limit approached: realised loss {realised_loss:.2f} "
            f"is at least {WARNING_FRACTION:.0%} of the "
            f"{max_daily_loss:.2f} limit"
        )

    if len(todays) >= max_trades_per_day:
        breaches.append(
            f"trades-per-day limit reached: {len(todays)} trades logged, "
            f"limit is {max_trades_per_day}"
        )
    elif len(todays) == max_trades_per_day - 1 and todays:
        warnings.append(
            f"trades-per-day limit approached: {len(todays)} of "
            f"{max_trades_per_day} trades used, one left"
        )

    status = "breached" if breaches else "warning" if warnings else "ok"
    return {
        "date": day.isoformat(),
        "capital": capital,
        "trades_today": len(todays),
        "closed_trades": len(closed),
        "open_trades": len(todays) - len(closed),
        "max_trades_per_day": max_trades_per_day,
        "trades_remaining": max(0, max_trades_per_day - len(todays)),
        "realised_pnl": round(realised_pnl, 2),
        "realised_r": round(realised_r, 3),
        "max_daily_loss_percent": max_daily_loss_percent,
        "max_daily_loss": round(max_daily_loss, 2),
        "loss_remaining": round(max(0.0, max_daily_loss - realised_loss), 2),
        "status": status,
        "breaches": breaches,
        "warnings": warnings,
        "note": "Advisory only, for paper trading. No orders are placed or blocked.",
    }


def _trade_brief(trade: PaperTrade) -> dict:
    return {
        "opened_on": trade.opened_on,
        "symbol": trade.symbol,
        "side": trade.side,
        "pnl": round(trade.pnl, 2) if trade.pnl is not None else None,
        "r_multiple": (
            round(trade.r_multiple, 3) if trade.r_multiple is not None else None
        ),
        "notes": trade.notes,
    }


def is_rule_break(trade: PaperTrade) -> bool:
    notes = trade.notes.lower()
    return any(marker in notes for marker in RULE_BREAK_MARKERS)


def weekly_review(
    trades: list[PaperTrade], start: date, end: date
) -> dict:
    """Summarise paper trades opened between ``start`` and ``end`` inclusive."""
    if end < start:
        raise ValueError("end date must not be before start date")
    period = trades_between(trades, start, end)
    closed = [t for t in period if t.r_multiple is not None]
    summary = summarise(period)
    best = max(closed, key=lambda t: t.r_multiple or 0, default=None)
    worst = min(closed, key=lambda t: t.r_multiple or 0, default=None)
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "trades_logged": summary["trades_logged"],
        "closed_trades": summary["closed_trades"],
        "open_trades": summary["open_trades"],
        "win_rate_percent": summary["win_rate_percent"],
        "total_pnl": summary["total_pnl"],
        "total_r": summary["total_r"],
        "average_r": summary["average_r"],
        "best_trade": _trade_brief(best) if best is not None else None,
        "worst_trade": _trade_brief(worst) if worst is not None else None,
        "rule_breaks": [
            {
                "opened_on": t.opened_on,
                "symbol": t.symbol,
                "notes": t.notes,
            }
            for t in period
            if is_rule_break(t)
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, default=DEFAULT_JOURNAL)
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    size = sub.add_parser("size", help="calculate quantity from a risk budget")
    size.add_argument("--capital", type=float, required=True)
    size.add_argument("--risk-percent", type=float, default=1.0)
    size.add_argument("--entry", type=float, required=True)
    size.add_argument("--stop", type=float, required=True)

    add = sub.add_parser("add", help="log a paper trade")
    add.add_argument("--symbol", required=True)
    add.add_argument("--side", choices=["long", "short"], required=True)
    add.add_argument("--entry", type=float, required=True)
    add.add_argument("--stop", type=float, required=True)
    add.add_argument("--target", type=float, required=True)
    add.add_argument("--quantity", type=float, required=True)
    add.add_argument("--exit-price", type=float)
    add.add_argument(
        "--opened-on",
        help="date the paper trade was opened, YYYY-MM-DD (default: today)",
    )
    add.add_argument("--notes", default="")

    sub.add_parser("list", help="list logged paper trades")
    sub.add_parser("stats", help="summarise closed paper trades")

    export = sub.add_parser("export", help="export logged paper trades to CSV")
    export.add_argument(
        "--output", type=Path, required=True, help="path of the CSV file to write"
    )

    guardrails = sub.add_parser(
        "guardrails",
        help="advisory check of a day's paper trades against daily limits",
    )
    guardrails.add_argument("--capital", type=float, required=True)
    guardrails.add_argument("--max-daily-loss-percent", type=float, default=2.0)
    guardrails.add_argument("--max-trades-per-day", type=int, default=3)
    guardrails.add_argument(
        "--date", help="day to check, YYYY-MM-DD (default: today)"
    )

    review = sub.add_parser(
        "review", help="weekly review report for a chosen period"
    )
    review.add_argument(
        "--start-date",
        help="first day of the period, YYYY-MM-DD "
        "(default: 6 days before --end-date)",
    )
    review.add_argument(
        "--end-date",
        help="last day of the period, YYYY-MM-DD "
        "(default: today, or 6 days after --start-date)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "size":
            print(json.dumps(position_size(args.capital, args.risk_percent, args.entry, args.stop), indent=2))
        elif args.command == "add":
            opened_on = (
                parse_date(args.opened_on).isoformat()
                if args.opened_on
                else date.today().isoformat()
            )
            trade = PaperTrade(
                symbol=args.symbol.upper(),
                side=args.side,
                entry=args.entry,
                stop=args.stop,
                target=args.target,
                quantity=args.quantity,
                exit_price=args.exit_price,
                opened_on=opened_on,
                notes=args.notes,
            )
            trade.validate()
            trades = load_trades(args.journal)
            trades.append(trade)
            save_trades(args.journal, trades)
            print(
                f"Logged {trade.symbol} {trade.side}: planned risk "
                f"{trade.planned_risk:.2f}, reward:risk {trade.reward_risk:.2f}R"
            )
        elif args.command == "list":
            for i, trade in enumerate(load_trades(args.journal), start=1):
                if trade.pnl is None:
                    pnl = "open"
                elif trade.r_multiple is None:
                    pnl = f"PnL {trade.pnl:.2f}"
                else:
                    pnl = f"PnL {trade.pnl:.2f} ({trade.r_multiple:.2f}R)"
                print(
                    f"{i}. {trade.opened_on} {trade.symbol} {trade.side} "
                    f"entry {trade.entry} stop {trade.stop} target {trade.target} "
                    f"qty {trade.quantity} - {pnl}"
                )
        elif args.command == "stats":
            print(json.dumps(summarise(load_trades(args.journal)), indent=2))
        elif args.command == "export":
            count = export_csv(load_trades(args.journal), args.output)
            print(f"Exported {count} trade(s) to {args.output}")
        elif args.command == "guardrails":
            day = parse_date(args.date) if args.date else date.today()
            report = daily_guardrails(
                load_trades(args.journal),
                capital=args.capital,
                max_daily_loss_percent=args.max_daily_loss_percent,
                max_trades_per_day=args.max_trades_per_day,
                day=day,
            )
            print(json.dumps(report, indent=2))
        elif args.command == "review":
            if args.start_date and args.end_date:
                start, end = parse_date(args.start_date), parse_date(args.end_date)
            elif args.start_date:
                start = parse_date(args.start_date)
                end = start + timedelta(days=6)
            elif args.end_date:
                end = parse_date(args.end_date)
                start = end - timedelta(days=6)
            else:
                end = date.today()
                start = end - timedelta(days=6)
            print(json.dumps(weekly_review(load_trades(args.journal), start, end), indent=2))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
