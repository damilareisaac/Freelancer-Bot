import os
import unittest
from unittest.mock import MagicMock, patch

from freelancer_bot.bot.discovery import BrowseProjects
from freelancer_bot.storage.project_repository import ProjectRepository
from freelancer_bot.analysis.proof_selector import ProofSelector
from freelancer_bot.analysis.proposal_variants import VARIANTS, ProposalVariantSelector


def make_project(**overrides):
    project = {
        "id": 1,
        "title": "Django dashboard project",
        "description": "Build a Python Django dashboard",
        "seo_url": "python/django-dashboard",
        "type": "fixed",
        "status": "active",
        "frontend_project_status": "open",
        "currency": {"code": "USD"},
        "budget": {"minimum": 100, "maximum": 500},
        "bid_stats": {"bid_count": 2, "bid_avg": 200},
        "jobs": [{"id": 13, "name": "Python"}],
        "upgrades": {},
    }
    project.update(overrides)
    return project


class ProofSelectorTest(unittest.TestCase):
    def setUp(self):
        self.selector = ProofSelector(
            portfolios=[
                {
                    "title": "BI Dashboard",
                    "description": "Django and Python analytics dashboard",
                    "jobs": [{"id": 13, "name": "Python"}],
                },
                {
                    "title": "Mobile Health App",
                    "description": "Mobile application",
                    "jobs": [{"id": 999, "name": "Mobile"}],
                },
            ],
            reputation={
                "entire_history": {
                    "overall": 4.596,
                    "reviews": 89,
                    "completion_rate": 0.94,
                    "on_time": 0.91,
                }
            },
        )

    def test_selects_relevant_portfolio_and_profile_stats(self):
        context = self.selector.build_context(make_project())
        self.assertIn("BI Dashboard", context)
        self.assertIn("4.6/5 rating from 89 reviews", context)
        self.assertIn("94% completion rate", context)
        self.assertNotIn("Mobile Health App", context)

    def test_no_portfolio_match(self):
        project = make_project(title="Voice recording", description="Greek audio", jobs=[])
        self.assertIsNone(self.selector.select_portfolio(project))


class ProposalVariantTest(unittest.TestCase):
    def test_forced_variant(self):
        with patch.dict(os.environ, {"BID_PROPOSAL_VARIANT": "mini_plan"}):
            selector = ProposalVariantSelector()
        self.assertEqual(selector.choose(make_project()), "mini_plan")
        self.assertIn("3-step", ProposalVariantSelector.instruction("mini_plan"))

    def test_deterministic_variant(self):
        selector = ProposalVariantSelector(forced="")
        chosen = selector.choose(make_project(id=7))
        self.assertIn(chosen, VARIANTS)


class ProjectRepositoryTest(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import event
        self.repo = ProjectRepository("sqlite:///:memory:")

        @event.listens_for(self.repo.engine, "connect")
        def _enable_fk(dbapi_connection, _):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

    def test_upsert_and_snapshots(self):
        project = make_project()
        first = self.repo.record_search([project], job_ids=[13], limit=100)
        self.assertEqual(first["new"], 1)
        self.assertEqual(first["changed"], 0)
        second = self.repo.record_search([project], job_ids=[13], limit=100)
        self.assertEqual(second["new"], 0)
        self.assertEqual(second["changed"], 0)
        changed_project = make_project(bid_stats={"bid_count": 5, "bid_avg": 250})
        third = self.repo.record_search([changed_project], job_ids=[13], limit=100)
        self.assertEqual(third["changed"], 1)
        summary = self.repo.summary()
        self.assertEqual(summary["projects"], 1)
        self.assertEqual(summary["snapshots"], 2)
        self.assertEqual(summary["search_runs"], 3)
        listed = self.repo.list_projects()
        self.assertEqual(listed[0]["id"], 1)
        self.assertEqual(listed[0]["times_seen"], 3)


class TargetedSearchTest(unittest.TestCase):
    def test_uses_job_ids_and_tracks_projects(self):
        client = MagicMock()
        client.search_active_projects.return_value = {
            "projects": [make_project()],
            "users": {},
        }
        repo = MagicMock()
        projects = BrowseProjects(
            client,
            limit=100,
            job_ids=[13, 113],
            project_repository=repo,
        ).get_projects()
        self.assertEqual(len(projects), 1)
        client.search_active_projects.assert_called_once_with(
            limit=100,
            job_ids=[13, 113],
        )
        repo.record_search.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class ScopeAndRiskTest(unittest.TestCase):
    def test_complexity_and_competitive_pricing(self):
        from freelancer_bot.pricing.scope_estimator import estimate_complexity
        from freelancer_bot.pricing.strategy import BidStrategy
        from freelancer_bot.pricing import PriceAction

        simple = make_project(title="Tiny fix", description="Fix a button color")
        complex_project = make_project(
            title="AI marketplace platform",
            description="Build a multi-tenant SaaS marketplace with machine learning, payment integration, mobile app, real-time analytics and OCR workflow. " * 3,
            jobs=[{"id": 13, "name": "Python"}],
        )
        self.assertGreaterEqual(estimate_complexity(complex_project), 4)
        self.assertLess(estimate_complexity(complex_project), 5.1)
        price = PriceAction.from_project(complex_project)
        analysis = {
            "price": {"min": 300, "q1": 320, "median": 400, "q3": 600, "max": 700},
            "period": {"median": 10},
            "milestone_mode": 50,
            "priced_bids": 4,
        }
        decision = BidStrategy().decide(price, analysis, complex_project)
        self.assertGreater(decision.amount, 400)
        self.assertGreaterEqual(decision.period, 12)

    def test_risk_scorer_flags_off_platform_terms(self):
        from freelancer_bot.analysis.risk_scorer import RiskScorer

        project = make_project(
            description="Contact me on WhatsApp and pay via gift card. docs.google.com/abc"
        )
        result = RiskScorer().score(project)
        self.assertGreaterEqual(result["score"], 60)
        self.assertEqual(result["level"], "high")
        self.assertTrue(result["flags"])

    def test_risk_scorer_low_for_normal_project(self):
        from freelancer_bot.analysis.risk_scorer import RiskScorer

        result = RiskScorer().score(make_project())
        self.assertEqual(result["level"], "low")


class AssistantAndAuditTest(unittest.TestCase):
    def test_message_assistant(self):
        from freelancer_bot.llm.message_assistant import MessageAssistant

        client = MagicMock()
        client.get_threads.return_value = {
            "threads": [
                {
                    "id": 1,
                    "is_read": False,
                    "message_unread_count": 1,
                    "message_count": 1,
                    "folder": "inbox",
                    "thread": {"message": {"message": "Hello", "from_user": 99}},
                }
            ]
        }
        client.get_messages.return_value = {
            "messages": [{"from_user": 99, "message": "Are you available?"}]
        }
        llm = MagicMock()
        llm.draft_reply.return_value = "Yes, I am available."
        assistant = MessageAssistant(client, 42, llm=llm)
        inbox = assistant.inbox()
        self.assertEqual(inbox[0]["id"], 1)
        reply = assistant.draft_reply(1)
        self.assertEqual(reply, "Yes, I am available.")
        llm.draft_reply.assert_called_once()

    def test_profile_audit(self):
        from freelancer_bot.bot.profile_audit import audit_profile

        client = MagicMock()
        client.get_self_user.return_value = {
            "username": "isaac",
            "tagline": "",
            "hourly_rate": 0,
            "profile_description": "short",
            "jobs": [],
            "status": {"profile_complete": False},
        }
        client.get_portfolios.return_value = []
        client.get_reputation.return_value = {}
        result = audit_profile(client, 42)
        self.assertEqual(result["metrics"]["username"], "isaac")
        self.assertGreaterEqual(len(result["suggestions"]), 4)
