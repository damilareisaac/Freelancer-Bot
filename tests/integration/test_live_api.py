import os
import unittest

from freelancer_bot.api import FreelancerApiClient, FreelancerApiError


@unittest.skipUnless(
    os.environ.get("RUN_LIVE_TESTS") == "true",
    "Set RUN_LIVE_TESTS=true to run live API tests",
)
class LiveApiTest(unittest.TestCase):
    def test_public_project_search(self):
        client = FreelancerApiClient()
        try:
            result = client.search_active_projects(limit=1)
        except FreelancerApiError as e:
            self.skipTest(f"Live API unavailable: {e}")
        self.assertIn("projects", result)
