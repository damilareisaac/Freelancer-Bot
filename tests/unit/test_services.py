import os
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from freelancer_bot.pricing import PriceAction
from freelancer_bot.storage.bid_history import BidHistoryStore
from freelancer_bot.storage.bid_manager import BidManager
from freelancer_bot.pricing.strategy import BidStrategy, BidDecision
from freelancer_bot.analysis.competitor import analyze_bids, format_analysis_for_prompt
from freelancer_bot.bot.filters import ProjectFilter


def make_project(**overrides):
    project = {
        "id": 1,
        "title": "Test",
        "budget": {"minimum": 500, "maximum": 1000},
        "currency": {"code": "USD", "sign": "$"},
        "type": "fixed",
        "jobs": [{"id": 13, "name": "Python"}],
        "upgrades": {},
        "bid_stats": {"bid_count": 5},
        "language": "en",
        "time_submitted": int(time.time()),
    }
    project.update(overrides)
    return project


class CompetitorAnalysisTest(unittest.TestCase):
    def test_analyze_and_format(self):
        bids = [
            {"bidder_id": 1, "amount": 300, "period": 5, "milestone_percentage": 50, "description": "generic one", "time_submitted": 2},
            {"bidder_id": 2, "amount": 400, "period": 7, "milestone_percentage": 50, "description": "generic two", "time_submitted": 3},
            {"bidder_id": 42, "amount": 900, "period": 9, "milestone_percentage": 100, "description": "mine"},
        ]
        analysis = analyze_bids(bids, my_bidder_id=42)
        self.assertEqual(analysis["total_bids"], 3)
        self.assertEqual(analysis["competitor_bids"], 2)
        self.assertEqual(analysis["price"]["median"], 350)
        self.assertEqual(analysis["period"]["median"], 6)
        self.assertEqual(analysis["milestone_mode"], 50)
        text = format_analysis_for_prompt(analysis)
        self.assertIn("median 350", text)
        self.assertIn("generic two", text)
        self.assertNotIn("mine", text)


class BidStrategyTest(unittest.TestCase):
    def setUp(self):
        self.price = PriceAction.from_project(make_project())

    def test_competitive_uses_median(self):
        strategy = BidStrategy()
        self.price = PriceAction.from_project(
            make_project(budget={"minimum": 100, "maximum": 1000})
        )
        analysis = {
            "price": {"min": 300, "q1": 320, "median": 350, "max": 500},
            "period": {"median": 7},
            "milestone_mode": 50,
            "priced_bids": 5,
        }
        decision = strategy.decide(self.price, analysis)
        self.assertEqual(decision.amount, 350)
        self.assertEqual(decision.period, 7)
        self.assertEqual(decision.milestone_percentage, 50)

    def test_premium_uses_upper_and_default_milestone(self):
        with patch.dict(os.environ, {"BID_PRICING_STRATEGY": "premium"}, clear=False):
            strategy = BidStrategy()
        decision = strategy.decide(self.price, {})
        self.assertEqual(decision.amount, 1000)
        self.assertEqual(decision.period, 16)
        self.assertEqual(decision.milestone_percentage, 100)

    def test_aggressive_uses_min_and_clamps_to_budget(self):
        with patch.dict(os.environ, {"BID_PRICING_STRATEGY": "aggressive"}, clear=False):
            strategy = BidStrategy()
        analysis = {"price": {"min": 100, "q1": 100, "median": 350, "max": 500}, "priced_bids": 2}
        decision = strategy.decide(self.price, analysis)
        self.assertEqual(decision.amount, 500)


class ProjectFilterTest(unittest.TestCase):
    def test_skill_match(self):
        f = ProjectFilter(skills=[{"id": 13, "name": "Python"}])
        ok, _ = f.evaluate(make_project())
        self.assertTrue(ok)
        ok, reason = f.evaluate(make_project(jobs=[{"id": 99, "name": "Art"}]))
        self.assertFalse(ok)
        self.assertIn("skills", reason)

    def test_upgrades_and_limits(self):
        f = ProjectFilter(skills=[{"id": 13, "name": "Python"}])
        ok, _ = f.evaluate(make_project(upgrades={"pf_only": True}))
        self.assertFalse(ok)
        ok, _ = f.evaluate(make_project(upgrades={"qualified": True}))
        self.assertFalse(ok)
        with patch.dict(os.environ, {"BID_SKIP_NDA": "true"}, clear=False):
            f_nda = ProjectFilter(skills=[{"id": 13, "name": "Python"}])
        ok, _ = f_nda.evaluate(make_project(upgrades={"NDA": True}))
        self.assertFalse(ok)
        with patch.dict(os.environ, {"BID_MAX_BID_COUNT": "2"}, clear=False):
            f_max = ProjectFilter(skills=[{"id": 13, "name": "Python"}])
        ok, _ = f_max.evaluate(make_project())
        self.assertFalse(ok)

    def test_language_budget_and_owner_filters(self):
        with patch.dict(os.environ, {"BID_ALLOWED_LANGUAGES": "en", "BID_MAX_BUDGET": "500"}, clear=False):
            f = ProjectFilter(skills=[{"id": 13, "name": "Python"}])
        ok, _ = f.evaluate(
            make_project(), PriceAction.from_project(make_project())
        )
        self.assertFalse(ok)
        ok, _ = f.evaluate(
            make_project(language="fr", budget={"minimum": 100, "maximum": 400}),
            PriceAction.from_project(make_project()),
        )
        self.assertFalse(ok)
        owner = {
            "status": {"payment_verified": False},
            "reputation": {"entire_history": {"overall": 3.0, "reviews": 2}},
        }
        with patch.dict(os.environ, {"BID_MIN_CLIENT_RATING": "4", "BID_REQUIRE_PAYMENT_VERIFIED": "true"}, clear=False):
            f_owner = ProjectFilter()
        ok, _ = f_owner.evaluate(make_project(_owner=owner))
        self.assertFalse(ok)


class BidHistoryStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = BidHistoryStore(os.path.join(self.tmp.name, "history.db"))
        self.decision = BidDecision(350, 7, 50, "competitive")

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_analytics(self):
        project = make_project()
        self.store.record_bid(project, "proposal", self.decision, {"price": {}}, {"id": 100}, "url")
        self.store.record_failed_attempt(project, "failed", self.decision, {}, "url2")
        rows = self.store.list_bids()
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["status"] for r in rows}, {"pending", "failed"})
        analytics = self.store.analytics()
        self.assertEqual(analytics["total"], 2)
        self.assertEqual(analytics["average_amount"], 350)

    def test_sync_outcomes(self):
        self.store.record_bid(make_project(), "p", self.decision, {}, {"id": 100}, "url")
        client = MagicMock()
        client.get_my_bids.return_value = {
            "bids": [
                {"id": 100, "award_status": "awarded", "project_id": 1, "amount": 350},
                {"id": 200, "shortlisted": True, "project_id": 2, "amount": 100},
            ]
        }
        updated = self.store.sync_outcomes(client, 42)
        self.assertGreaterEqual(updated, 1)
        rows = {r["bid_id"]: r for r in self.store.list_bids()}
        self.assertEqual(rows[100]["status"], "awarded")
        self.assertEqual(rows[200]["status"], "shortlisted")
        analytics = self.store.analytics()
        self.assertIsNotNone(analytics["win_rate"])


class BidManagerTest(unittest.TestCase):
    def test_wrappers(self):
        client = MagicMock()
        store = MagicMock()
        manager = BidManager(client, 42, store)
        client.get_threads.return_value = {
            "threads": [
                {"id": 1, "message_unread_count": 2},
                {"id": 2, "message_unread_count": 1},
            ]
        }
        self.assertEqual(manager.unread_count(), 3)
        manager.retract_bid(5)
        client.retract_bid.assert_called_once_with(5)
        store.update_status.assert_called_once_with(5, "retracted")
        manager.update_bid(5, amount=10)
        client.update_bid.assert_called_once_with(5, amount=10)


if __name__ == "__main__":
    unittest.main()
