import os
import unittest
from unittest.mock import patch

from freelancer_bot.bot.limits import BidGuard
from freelancer_bot.config import Settings


class BidGuardTest(unittest.TestCase):
    def make_guard(self, env=None):
        values = {
            "MAX_BIDS_PER_CYCLE": "1",
            "MAX_BIDS_PER_DAY": "2",
            "MIN_SECONDS_BETWEEN_BIDS": "0",
            "MAX_DAILY_BID_VALUE": "1000",
        }
        values.update(env or {})
        with patch.dict(os.environ, values, clear=False):
            settings = Settings.from_env()
        store = type("Store", (), {"list_bids": lambda self, limit=5000: []})()
        return BidGuard(settings, store)

    def test_cycle_limit(self):
        guard = self.make_guard()
        guard.start_cycle()
        self.assertTrue(guard.can_bid(100)[0])
        guard.record_bid(100)
        self.assertFalse(guard.can_bid(100)[0])
        guard.start_cycle()
        self.assertTrue(guard.can_bid(100)[0])

    def test_daily_count_and_value_limits(self):
        guard = self.make_guard(
            {"MAX_BIDS_PER_CYCLE": "0", "MAX_DAILY_BID_VALUE": "150"}
        )
        self.assertTrue(guard.can_bid(100)[0])
        guard.record_bid(100)
        allowed, reason = guard.can_bid(100)
        self.assertFalse(allowed)
        self.assertIn("value", reason)
        small_guard = self.make_guard(
            {"MAX_BIDS_PER_CYCLE": "0", "MAX_BIDS_PER_DAY": "1", "MAX_DAILY_BID_VALUE": "0"}
        )
        small_guard.record_bid(50)
        allowed, reason = small_guard.can_bid(50)
        self.assertFalse(allowed)
        self.assertIn("daily", reason)


if __name__ == "__main__":
    unittest.main()
