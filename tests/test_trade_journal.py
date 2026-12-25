import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trade_journal import (
    PaperTrade,
    daily_guardrails,
    export_csv,
    main,
    position_size,
    save_trades,
    summarise,
    weekly_review,
)

DAY = date(2026, 12, 21)  # fixed date: tests must not depend on today


def trade(symbol="XAUUSD", exit_price=None, opened_on="2026-12-21", notes=""):
    """A long paper trade risking 20 (entry 2600, stop 2590, qty 2)."""
    return PaperTrade(
        symbol,
        "long",
        2600,
        2590,
        2620,
        2,
        exit_price=exit_price,
        opened_on=opened_on,
        notes=notes,
    )


class PositionSizeTests(unittest.TestCase):
    def test_one_percent_risk(self):
        result = position_size(capital=100_000, risk_percent=1, entry=2500, stop=2480)
        self.assertEqual(result["risk_budget"], 1000)
        self.assertEqual(result["quantity"], 50)
        self.assertEqual(result["actual_risk"], 1000)

    def test_rejects_equal_entry_and_stop(self):
        with self.assertRaises(ValueError):
            position_size(capital=100_000, risk_percent=1, entry=100, stop=100)


class PaperTradeTests(unittest.TestCase):
    def test_long_trade_r_multiple(self):
        t = PaperTrade("XAUUSD", "long", 2600, 2590, 2620, 2, exit_price=2620)
        t.validate()
        self.assertEqual(t.planned_risk, 20)
        self.assertEqual(t.pnl, 40)
        self.assertEqual(t.r_multiple, 2)

    def test_short_trade_validation(self):
        t = PaperTrade("NIFTY", "short", 26000, 26050, 25900, 25)
        t.validate()
        self.assertEqual(t.reward_risk, 2)

    def test_invalid_long_levels_rejected(self):
        t = PaperTrade("RELIANCE", "long", 2500, 2520, 2600, 10)
        with self.assertRaises(ValueError):
            t.validate()

    def test_invalid_opened_on_rejected(self):
        t = trade(opened_on="21-12-2026")
        with self.assertRaises(ValueError):
            t.validate()

    def test_summary(self):
        trades = [
            PaperTrade("A", "long", 100, 90, 120, 1, exit_price=120),
            PaperTrade("B", "long", 100, 90, 120, 1, exit_price=90),
            PaperTrade("C", "long", 100, 90, 120, 1),
        ]
        stats = summarise(trades)
        self.assertEqual(stats["closed_trades"], 2)
        self.assertEqual(stats["win_rate_percent"], 50)
        self.assertEqual(stats["total_r"], 1)
        self.assertEqual(stats["average_r"], 0.5)


class ExportCsvTests(unittest.TestCase):
    def test_export_writes_computed_columns(self):
        trades = [
            trade(exit_price=2620, notes="target hit"),  # +40, +2R
            trade(symbol="NIFTY"),  # still open
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trades.csv"
            count = export_csv(trades, path)
            self.assertEqual(count, 2)
            with path.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(len(rows), 2)
        closed, open_trade = rows
        self.assertEqual(closed["opened_on"], "2026-12-21")
        self.assertEqual(closed["symbol"], "XAUUSD")
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(float(closed["planned_risk"]), 20)
        self.assertEqual(float(closed["reward_risk"]), 2)
        self.assertEqual(float(closed["pnl"]), 40)
        self.assertEqual(float(closed["r_multiple"]), 2)
        self.assertEqual(closed["notes"], "target hit")
        # Open trades have no exit, P&L or R yet: blanks, not zeroes.
        self.assertEqual(open_trade["status"], "open")
        self.assertEqual(open_trade["exit_price"], "")
        self.assertEqual(open_trade["pnl"], "")
        self.assertEqual(open_trade["r_multiple"], "")

    def test_export_empty_journal_writes_header_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.csv"
            self.assertEqual(export_csv([], path), 0)
            lines = path.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("r_multiple", lines[0])


class DailyGuardrailsTests(unittest.TestCase):
    def guardrails(self, trades, **overrides):
        kwargs = {
            "capital": 100_000,
            "max_daily_loss_percent": 2,  # 2,000 max daily loss
            "max_trades_per_day": 3,
            "day": DAY,
        }
        kwargs.update(overrides)
        return daily_guardrails(trades, **kwargs)

    def test_ok_day(self):
        report = self.guardrails([trade(exit_price=2620)])
        self.assertEqual(report["date"], "2026-12-21")
        self.assertEqual(report["trades_today"], 1)
        self.assertEqual(report["realised_pnl"], 40)
        self.assertEqual(report["realised_r"], 2)
        self.assertEqual(report["max_daily_loss"], 2000)
        self.assertEqual(report["trades_remaining"], 2)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["breaches"], [])
        self.assertEqual(report["warnings"], [])

    def test_other_days_are_ignored(self):
        report = self.guardrails(
            [trade(exit_price=2590, opened_on="2026-12-20")]
        )
        self.assertEqual(report["trades_today"], 0)
        self.assertEqual(report["realised_pnl"], 0)
        self.assertEqual(report["status"], "ok")

    def test_loss_limit_breached(self):
        # One trade losing 2,000 = the full 2% daily limit.
        losing = PaperTrade(
            "NIFTY", "long", 26000, 25900, 26200, 20,
            exit_price=25900, opened_on="2026-12-21",
        )
        report = self.guardrails([losing])
        self.assertEqual(report["realised_pnl"], -2000)
        self.assertEqual(report["loss_remaining"], 0)
        self.assertEqual(report["status"], "breached")
        self.assertTrue(any("loss limit" in b for b in report["breaches"]))

    def test_loss_limit_approached_warns(self):
        # Losing 1,700 is 85% of the 2,000 limit: warning, not breach.
        losing = PaperTrade(
            "NIFTY", "long", 26000, 25900, 26200, 17,
            exit_price=25900, opened_on="2026-12-21",
        )
        report = self.guardrails([losing])
        self.assertEqual(report["status"], "warning")
        self.assertEqual(report["breaches"], [])
        self.assertTrue(any("approached" in w for w in report["warnings"]))

    def test_trades_per_day_limit(self):
        two = self.guardrails([trade(), trade(symbol="NIFTY")])
        self.assertEqual(two["status"], "warning")  # one trade left of 3
        self.assertEqual(two["trades_remaining"], 1)

        three = self.guardrails(
            [trade(), trade(symbol="NIFTY"), trade(symbol="RELIANCE")]
        )
        self.assertEqual(three["status"], "breached")
        self.assertEqual(three["trades_remaining"], 0)
        self.assertTrue(any("trades-per-day" in b for b in three["breaches"]))

    def test_open_trades_count_but_do_not_affect_realised_pnl(self):
        report = self.guardrails([trade(), trade(symbol="NIFTY", exit_price=2590)])
        self.assertEqual(report["trades_today"], 2)
        self.assertEqual(report["open_trades"], 1)
        self.assertEqual(report["closed_trades"], 1)
        self.assertEqual(report["realised_pnl"], -20)
        self.assertEqual(report["realised_r"], -1)

    def test_invalid_limits_rejected(self):
        with self.assertRaises(ValueError):
            self.guardrails([], capital=0)
        with self.assertRaises(ValueError):
            self.guardrails([], max_daily_loss_percent=0)
        with self.assertRaises(ValueError):
            self.guardrails([], max_trades_per_day=0)


class WeeklyReviewTests(unittest.TestCase):
    def setUp(self):
        self.trades = [
            trade(exit_price=2620, opened_on="2026-12-21"),               # +2R
            trade(symbol="NIFTY", exit_price=2590, opened_on="2026-12-23",
                  notes="Rule break: moved my stop"),                     # -1R
            trade(symbol="RELIANCE", exit_price=2610, opened_on="2026-12-27"),  # +1R
            trade(symbol="TCS", opened_on="2026-12-27"),                  # open
            trade(symbol="INFY", exit_price=2620, opened_on="2026-12-14"),  # before
            trade(symbol="SBIN", exit_price=2620, opened_on="2026-12-28"),  # after
        ]

    def test_week_summary(self):
        report = weekly_review(self.trades, date(2026, 12, 21), date(2026, 12, 27))
        self.assertEqual(report["period_start"], "2026-12-21")
        self.assertEqual(report["period_end"], "2026-12-27")
        self.assertEqual(report["trades_logged"], 4)
        self.assertEqual(report["closed_trades"], 3)
        self.assertEqual(report["open_trades"], 1)
        self.assertEqual(report["win_rate_percent"], 66.67)
        self.assertEqual(report["total_r"], 2)
        self.assertEqual(report["average_r"], 0.667)
        self.assertEqual(report["best_trade"]["symbol"], "XAUUSD")
        self.assertEqual(report["best_trade"]["r_multiple"], 2)
        self.assertEqual(report["worst_trade"]["symbol"], "NIFTY")
        self.assertEqual(report["worst_trade"]["r_multiple"], -1)

    def test_rule_break_notes_collected(self):
        report = weekly_review(self.trades, date(2026, 12, 21), date(2026, 12, 27))
        self.assertEqual(len(report["rule_breaks"]), 1)
        self.assertEqual(report["rule_breaks"][0]["symbol"], "NIFTY")
        self.assertIn("moved my stop", report["rule_breaks"][0]["notes"])

    def test_empty_period(self):
        report = weekly_review(self.trades, date(2026, 11, 2), date(2026, 11, 8))
        self.assertEqual(report["trades_logged"], 0)
        self.assertIsNone(report["win_rate_percent"])
        self.assertIsNone(report["best_trade"])
        self.assertIsNone(report["worst_trade"])
        self.assertEqual(report["rule_breaks"], [])

    def test_reversed_period_rejected(self):
        with self.assertRaises(ValueError):
            weekly_review(self.trades, date(2026, 12, 27), date(2026, 12, 21))


class CliTests(unittest.TestCase):
    """End-to-end checks of the new commands against a temp journal."""

    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_new_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "paper_trades.json"
            save_trades(
                journal,
                [
                    trade(exit_price=2620, opened_on="2026-12-21"),
                    trade(symbol="NIFTY", exit_price=2590, opened_on="2026-12-21",
                          notes="rule-break: oversized"),
                ],
            )
            base = ["--journal", str(journal)]

            csv_path = Path(tmp) / "export.csv"
            code, out = self.run_cli(base + ["export", "--output", str(csv_path)])
            self.assertEqual(code, 0)
            self.assertIn("Exported 2", out)
            self.assertTrue(csv_path.exists())

            code, out = self.run_cli(
                base + ["guardrails", "--capital", "100000",
                        "--max-daily-loss-percent", "2",
                        "--max-trades-per-day", "3",
                        "--date", "2026-12-21"]
            )
            self.assertEqual(code, 0)
            report = json.loads(out)
            self.assertEqual(report["trades_today"], 2)
            self.assertEqual(report["realised_pnl"], 20)

            code, out = self.run_cli(
                base + ["review", "--end-date", "2026-12-27"]
            )
            self.assertEqual(code, 0)
            report = json.loads(out)
            self.assertEqual(report["period_start"], "2026-12-21")
            self.assertEqual(report["period_end"], "2026-12-27")
            self.assertEqual(len(report["rule_breaks"]), 1)

    def test_add_with_opened_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "paper_trades.json"
            code, _ = self.run_cli(
                ["--journal", str(journal), "add", "--symbol", "xauusd",
                 "--side", "long", "--entry", "2600", "--stop", "2590",
                 "--target", "2620", "--quantity", "2",
                 "--opened-on", "2026-12-21"]
            )
            self.assertEqual(code, 0)
            saved = json.loads(journal.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["symbol"], "XAUUSD")
            self.assertEqual(saved[0]["opened_on"], "2026-12-21")

    def test_invalid_date_is_an_error_not_a_crash(self):
        code, _ = self.run_cli(
            ["guardrails", "--capital", "100000", "--date", "21-12-2026"]
        )
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
