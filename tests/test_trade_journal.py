import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trade_journal import PaperTrade, position_size, summarise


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
        trade = PaperTrade("XAUUSD", "long", 2600, 2590, 2620, 2, exit_price=2620)
        trade.validate()
        self.assertEqual(trade.planned_risk, 20)
        self.assertEqual(trade.pnl, 40)
        self.assertEqual(trade.r_multiple, 2)

    def test_short_trade_validation(self):
        trade = PaperTrade("NIFTY", "short", 26000, 26050, 25900, 25)
        trade.validate()
        self.assertEqual(trade.reward_risk, 2)

    def test_invalid_long_levels_rejected(self):
        trade = PaperTrade("RELIANCE", "long", 2500, 2520, 2600, 10)
        with self.assertRaises(ValueError):
            trade.validate()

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


if __name__ == "__main__":
    unittest.main()
