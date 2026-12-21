import json
import unittest

from freelancer_bot.analysis.bid_insights import analyze_bid_history


class BidInsightsTest(unittest.TestCase):
    def test_analyze_history(self):
        rows = [
            {
                "project_id": 1,
                "title": "Project one",
                "amount": 150,
                "status": "pending",
                "variant": "question_led",
                "proposal": "Short generic proposal with no question.",
                "competitor_stats": json.dumps({"price": {"median": 100}, "urgent": True}),
            },
            {
                "project_id": 2,
                "title": "Project two",
                "amount": 100,
                "status": "awarded",
                "variant": "mini_plan",
                "proposal": "A detailed proposal that asks a question? Yes it does.",
                "competitor_stats": {"price": {"median": 100}},
            },
        ]
        result = analyze_bid_history(rows)
        self.assertEqual(result["total_bids"], 2)
        self.assertEqual(result["status_counts"]["pending"], 1)
        self.assertEqual(result["overbids"][0]["project_id"], 1)
        self.assertIn("pending_proposal_issues", result)
        self.assertTrue(result["recommendations"])


if __name__ == "__main__":
    unittest.main()
