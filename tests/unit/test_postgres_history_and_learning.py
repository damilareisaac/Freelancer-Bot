import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from freelancer_bot.analysis.proposal_variants import ProposalVariantSelector
from freelancer_bot.pricing.strategy import BidDecision
from freelancer_bot.storage.bid_history import BidHistoryStore


class SqlAlchemyBidHistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmp.name, "history.sqlite")
        self.store = BidHistoryStore(database_url=f"sqlite:///{db_path}")
        self.project = {"id": 1, "title": "Test project"}
        self.decision = BidDecision(100, 5, 50, "competitive")

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_list_analytics_and_sync(self):
        self.assertTrue(self.store.use_sqlalchemy)
        self.store.record_bid(
            self.project, "proposal", self.decision, {"x": 1}, {"id": 10},
            "url", "mini_plan"
        )
        self.store.record_dry_run(
            self.project, "dry", self.decision, {}, "url2", "question_led"
        )
        rows = self.store.list_bids()
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(self.store.list_dry_runs()), 1)
        client = MagicMock()
        client.get_my_bids.return_value = {
            "bids": [{"id": 10, "award_status": "awarded", "project_id": 1, "amount": 100}]
        }
        self.assertGreaterEqual(self.store.sync_outcomes(client, 42), 1)
        analytics = self.store.analytics()
        self.assertEqual(analytics["status_counts"].get("awarded"), 1)
        self.assertIn("mini_plan", analytics["by_variant"])


class OutcomeLearningTest(unittest.TestCase):
    def test_selector_uses_variant_analytics(self):
        store = MagicMock()
        store.analytics.return_value = {
            "by_variant": {
                "question_led": {"status_counts": {"pending": 1}},
                "mini_plan": {"status_counts": {"awarded": 5}},
                "direct_recommendation": {"status_counts": {"rejected": 3}},
                "concise_proof": {"status_counts": {}},
            }
        }
        selector = ProposalVariantSelector(forced="", history_store=store)
        with patch.object(selector.random, "choices", return_value=["mini_plan"]) as mock_choices:
            result = selector.choose({"id": 1})
        self.assertEqual(result, "mini_plan")
        mock_choices.assert_called_once()
        keys = mock_choices.call_args.args[0]
        weights = mock_choices.call_args.kwargs["weights"]
        self.assertEqual(len(keys), len(weights))
        self.assertGreater(weights[keys.index("mini_plan")], weights[keys.index("direct_recommendation")])


if __name__ == "__main__":
    unittest.main()
