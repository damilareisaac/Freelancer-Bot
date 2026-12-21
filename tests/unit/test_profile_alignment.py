import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from freelancer_bot.analysis.proof_selector import ProofSelector
from freelancer_bot.bot.filters import ProjectFilter
from freelancer_bot.llm.proposal_action import ProposalAction


class ProfileFilterTest(unittest.TestCase):
    def setUp(self):
        self.skills = [
            {"id": 47, "name": "Research"},
            {"id": 13, "name": "Python"},
        ]
        self.profile = {
            "location": {"country": {"name": "Nigeria", "code": "ng"}},
            "primary_language": "en",
        }

    def test_rejects_only_generic_skill_overlap(self):
        f = ProjectFilter(skills=self.skills, profile=self.profile)
        project = {
            "jobs": [{"id": 47, "name": "Research"}],
            "description": "Personal assistant role with research tasks.",
            "upgrades": {},
        }
        ok, reason = f.evaluate(project)
        self.assertFalse(ok)
        self.assertIn("generic", reason)

    def test_rejects_location_and_native_language_requirements(self):
        f = ProjectFilter(skills=self.skills, profile=self.profile)
        project = {
            "jobs": [{"id": 13, "name": "Python"}],
            "title": "Personal/Virtual Assistant - Fluent in English & Persian, Europe-Based",
            "description": "Looking for someone based in Europe. Persian as mother tongue required.",
            "upgrades": {},
        }
        ok, reason = f.evaluate(project)
        self.assertFalse(ok)
        self.assertTrue("location" in reason or "language" in reason or "native" in reason)

    def test_allows_matching_location_and_language(self):
        f = ProjectFilter(skills=self.skills, profile=self.profile)
        project = {
            "jobs": [{"id": 13, "name": "Python"}],
            "title": "Python developer based in Nigeria",
            "description": "Python API work, fluent in English.",
            "upgrades": {},
        }
        ok, _ = f.evaluate(project)
        self.assertTrue(ok)


    def test_rejects_non_profile_language(self):
        f = ProjectFilter(skills=self.skills, profile=self.profile)
        project = {
            "jobs": [{"id": 13, "name": "Python"}],
            "title": "CSV Import",
            "description": "Python data import",
            "language": "de",
            "upgrades": {},
        }
        ok, reason = f.evaluate(project)
        self.assertFalse(ok)
        self.assertIn("language", reason)

class ProfileContextTest(unittest.TestCase):
    def test_proof_context_includes_verified_location(self):
        selector = ProofSelector(
            profile={
                "location": {"country": {"name": "Nigeria", "code": "ng"}},
                "primary_language": "en",
            }
        )
        context = selector.build_context({"jobs": [], "title": "Python", "description": ""})
        self.assertIn("Verified profile location: Nigeria", context)
        self.assertIn("primary language: English", context)


class ClaimGuardTest(unittest.TestCase):
    def make_response(self, content):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    def test_unverified_claim_triggers_retry(self):
        action = ProposalAction()
        client = MagicMock()
        client.chat.completions.create.side_effect = [
            self.make_response(
                "I'm based in Europe and a native Persian speaker. Can I help?"
            ),
            self.make_response(
                "I can build this Python integration. What is your first priority?"
            ),
        ]
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal(
                "Build Python integration",
                proof_context="Verified profile location: Nigeria; primary language: English",
            )
        self.assertEqual(client.chat.completions.create.call_count, 2)
        self.assertNotIn("Europe", result)
        self.assertNotIn("Persian", result)
        self.assertIn("?", result)

    def test_unverified_claim_falls_back_safely(self):
        action = ProposalAction()
        client = MagicMock()
        client.chat.completions.create.side_effect = [
            self.make_response("I'm based in Europe. Can I help?"),
            self.make_response("I am based in Europe and fluent in Persian. Can I help?"),
        ]
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal(
                "Build Python integration",
                proof_context="Verified profile location: Nigeria; primary language: English",
            )
        self.assertNotIn("Europe", result)
        self.assertNotIn("Persian", result)
        self.assertIn("?", result)


if __name__ == "__main__":
    unittest.main()
