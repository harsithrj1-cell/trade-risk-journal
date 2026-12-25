#!/usr/bin/env python3
"""Paper-trading risk journal.

A small, dependency-free CLI for practising trade discipline:
size a position from a fixed risk budget, log paper trades, and
review results in R multiples. It places no orders and gives no
trade signals.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

DEFAULT_JOURNAL = Path("paper_trades.json")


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, default=DEFAULT_JOURNAL)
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
    add.add_argument("--notes", default="")

    sub.add_parser("list", help="list logged paper trades")
    sub.add_parser("stats", help="summarise closed paper trades")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "size":
            print(json.dumps(position_size(args.capital, args.risk_percent, args.entry, args.stop), indent=2))
        elif args.command == "add":
            trade = PaperTrade(
                symbol=args.symbol.upper(),
                side=args.side,
                entry=args.entry,
                stop=args.stop,
                target=args.target,
                quantity=args.quantity,
                exit_price=args.exit_price,
                opened_on=date.today().isoformat(),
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
                pnl = "open" if trade.pnl is None else f"PnL {trade.pnl:.2f} ({trade.r_multiple:.2f}R)"
                print(
                    f"{i}. {trade.opened_on} {trade.symbol} {trade.side} "
                    f"entry {trade.entry} stop {trade.stop} target {trade.target} "
                    f"qty {trade.quantity} - {pnl}"
                )
        elif args.command == "stats":
            print(json.dumps(summarise(load_trades(args.journal)), indent=2))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
