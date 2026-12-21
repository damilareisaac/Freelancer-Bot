import os
import unittest
from unittest.mock import MagicMock, patch

from pages.browse_projects_page import BrowseProjects
from services.project_repository import ProjectRepository
from services.proof_selector import ProofSelector
from services.proposal_variants import VARIANTS, ProposalVariantSelector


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
        self.repo = ProjectRepository("sqlite:///:memory:")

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
