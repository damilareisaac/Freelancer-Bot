import os
import unittest
from unittest.mock import MagicMock, patch

from freelancer_bot.pricing import PriceAction
from freelancer_bot.api import FreelancerApiClient, FreelancerApiError
from freelancer_bot.bootstrap import FreelancerContext
from freelancer_bot.bot.bidder import BidProjectPage
from freelancer_bot.bot.discovery import BrowseProjects


def make_project(**overrides):
    project = {
        "id": 12345,
        "title": "Build an API integration",
        "status": "active",
        "frontend_project_status": "open",
        "deleted": False,
        "seo_url": "python/Build-an-API-integration",
        "type": "fixed",
        "description": "Build a Python integration for our data pipeline.",
        "budget": {"minimum": 500, "maximum": 1000},
        "currency": {"code": "USD", "sign": "$"},
        "jobs": [{"seo_url": "python", "name": "Python"}],
        "upgrades": {"NDA": False},
        "owner_id": 99,
    }
    project.update(overrides)
    return project


def make_response(status_code=200, data=None):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = data or {"status": "success", "result": {}}
    return response


class PriceActionApiTest(unittest.TestCase):
    def test_fixed_project(self):
        action = PriceAction.from_project(make_project())
        self.assertFalse(action.is_hourly)
        self.assertTrue(action.is_fit_for_bid())
        self.assertEqual(action.get_amount(), 1000)
        self.assertEqual(action.get_timeline(), "16")
        self.assertEqual(action.get_currency(), "USD")

    def test_hourly_project_below_minimum_is_not_fit(self):
        project = make_project(
            type="hourly",
            budget={"minimum": 2, "maximum": 8},
        )
        action = PriceAction.from_project(project)
        self.assertTrue(action.is_hourly)
        self.assertFalse(action.is_fit_for_bid())

    def test_inr_project_is_not_fit(self):
        project = make_project(currency={"code": "INR", "sign": "₹"})
        action = PriceAction.from_project(project)
        self.assertFalse(action.is_fit_for_bid())


class FreelancerApiClientTest(unittest.TestCase):
    def setUp(self):
        self.client = FreelancerApiClient(
            oauth_token="token",
            base_url="https://example.test",
        )
        self.client.session.request = MagicMock()

    def test_get_self_user_id(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"id": 42}}
        )
        self.assertEqual(self.client.get_self_user_id(), 42)
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "GET")
        self.assertEqual(args[1], "https://example.test/api/users/0.1/self/")
        self.assertEqual(kwargs["timeout"], 30)
        self.assertEqual(
            self.client.session.headers["Freelancer-OAuth-V1"], "token"
        )

    def test_search_active_projects(self):
        self.client.session.request.return_value = make_response(
            data={
                "status": "success",
                "result": {"projects": [], "users": {}},
            }
        )
        result = self.client.search_active_projects(limit=20)
        self.assertEqual(result, {"projects": [], "users": {}})
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "GET")
        self.assertEqual(
            args[1], "https://example.test/api/projects/0.1/projects/active/"
        )
        params = kwargs["params"]
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["full_description"], "true")
        self.assertEqual(params["job_details"], "true")
        self.assertEqual(params["upgrade_details"], "true")
        self.assertEqual(params["user_details"], "true")

    def test_place_bid(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"id": 777}}
        )
        result = self.client.place_bid(
            project_id=123,
            bidder_id=42,
            description="Proposal",
            amount=1000,
            period=16,
        )
        self.assertEqual(result, {"id": 777})
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(args[1], "https://example.test/api/projects/0.1/bids/")
        self.assertEqual(
            kwargs["json"],
            {
                "project_id": 123,
                "bidder_id": 42,
                "description": "Proposal",
                "amount": 1000,
                "period": 16,
                "milestone_percentage": 100,
            },
        )

    def test_has_bid_filters_by_project_and_bidder(self):
        self.client.session.request.return_value = make_response(
            data={
                "status": "success",
                "result": {"bids": [{"id": 1, "bidder_id": 42}]},
            }
        )
        self.assertTrue(self.client.has_bid(123, 42))
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "GET")
        self.assertEqual(
            args[1], "https://example.test/api/projects/0.1/bids/"
        )
        self.assertEqual(
            kwargs["params"],
            {"projects[]": 123, "bidders[]": 42, "limit": 1},
        )

    def test_get_self_user(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"id": 42, "jobs": []}}
        )
        result = self.client.get_self_user()
        self.assertEqual(result["id"], 42)
        _, kwargs = self.client.session.request.call_args
        self.assertEqual(kwargs["params"]["jobs"], "true")

    def test_get_project_bids(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"bids": [{"id": 1}]}}
        )
        result = self.client.get_project_bids(123)
        self.assertEqual(result["bids"], [{"id": 1}])
        _, kwargs = self.client.session.request.call_args
        self.assertEqual(kwargs["params"]["projects[]"], 123)
        self.assertEqual(kwargs["params"]["full_description"], "true")

    def test_get_my_bids(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"bids": []}}
        )
        self.client.get_my_bids(42)
        _, kwargs = self.client.session.request.call_args
        self.assertEqual(kwargs["params"]["bidders[]"], 42)

    def test_update_bid(self):
        self.client.session.request.return_value = make_response()
        self.client.update_bid(5, amount=100, description="new")
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "PUT")
        self.assertTrue(args[1].endswith("/api/projects/0.1/bids/5/"))
        self.assertEqual(kwargs["json"], {"description": "new", "amount": 100})

    def test_update_bid_requires_fields(self):
        with self.assertRaises(ValueError):
            self.client.update_bid(5)

    def test_retract_bid(self):
        self.client.session.request.return_value = make_response()
        self.client.retract_bid(5)
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "PUT")
        self.assertEqual(kwargs["params"], {"action": "retract"})
        self.assertEqual(
            kwargs["headers"],
            {"Content-Type": "application/x-www-form-urlencoded"},
        )

    def test_get_threads_and_messages(self):
        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"threads": []}}
        )
        self.client.get_threads(limit=5, unread_only=True)
        _, kwargs = self.client.session.request.call_args
        self.assertEqual(kwargs["params"]["is_read"], "false")

        self.client.session.request.return_value = make_response(
            data={"status": "success", "result": {"messages": []}}
        )
        self.client.get_messages(999, limit=3)
        args, kwargs = self.client.session.request.call_args
        self.assertTrue(args[1].endswith("/api/messages/0.1/messages/"))
        self.assertEqual(kwargs["params"]["threads[]"], 999)

    def test_sign_nda(self):
        self.client.session.request.return_value = make_response()
        identity = {
            "fullname": "Isaac",
            "address": "1 Main St",
            "city": "Lagos",
            "state": "Lagos",
            "phone": "+2340000000",
            "country": "NG",
        }
        self.client.sign_nda(123, identity)
        args, kwargs = self.client.session.request.call_args
        self.assertEqual(args[0], "PUT")
        self.assertEqual(
            args[1], "https://example.test/api/projects/0.1/projects/123/"
        )
        self.assertEqual(kwargs["json"], {"action": "sign_nda", **identity})

    def test_error_response_raises(self):
        self.client.session.request.return_value = make_response(
            status_code=400,
            data={
                "status": "error",
                "message": "Not allowed",
                "error_code": "NOT_ALLOWED",
                "request_id": "req-1",
            },
        )
        with self.assertRaises(FreelancerApiError) as caught:
            self.client.get_self_user_id()
        self.assertEqual(str(caught.exception), "Not allowed")
        self.assertEqual(caught.exception.error_code, "NOT_ALLOWED")
        self.assertEqual(caught.exception.request_id, "req-1")


class BrowseProjectsApiTest(unittest.TestCase):
    def test_get_projects_uses_api_search_and_attaches_owner(self):
        client = MagicMock()
        client.search_active_projects.return_value = {
            "projects": [make_project()],
            "users": {"99": {"id": 99, "username": "client"}},
        }

        projects = BrowseProjects(client, limit=20).get_projects()

        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["_owner"]["username"], "client")
        client.search_active_projects.assert_called_once_with(limit=20)


class BidProjectPageApiTest(unittest.TestCase):
    def make_bid_page(self):
        client = MagicMock()
        client.has_bid.return_value = False
        client.get_project_bids.return_value = {"bids": []}
        return BidProjectPage(client=client, user_id=42)

    def test_successful_bid(self):
        page = self.make_bid_page()
        page.client.place_bid.return_value = {"id": 777}
        project = make_project()
        with patch.object(
            page.proposal_action, "check_proposal_in_cache_for_link", return_value=None
        ), patch.object(
            page.proposal_action, "get_proposal", return_value="I can help."
        ), patch.object(
            page.proposal_action, "delete_proposal_from_cache"
        ) as delete_mock, patch.object(
            page.proposal_action, "update_bid_cache"
        ) as update_mock:
            page.bid_project(project)

        page.client.place_bid.assert_called_once()
        _, kwargs = page.client.place_bid.call_args
        self.assertEqual(kwargs["project_id"], 12345)
        self.assertEqual(kwargs["bidder_id"], 42)
        self.assertEqual(kwargs["amount"], 1000)
        self.assertEqual(kwargs["period"], 16)
        self.assertEqual(kwargs["milestone_percentage"], 100)
        self.assertIn("I can help.", kwargs["description"])
        delete_mock.assert_called_once()
        update_mock.assert_not_called()

    def test_failed_bid_caches_proposal(self):
        page = self.make_bid_page()
        page.client.place_bid.side_effect = FreelancerApiError(
            "failed", error_code="ERR", request_id="req"
        )
        project = make_project()
        with patch.object(
            page.proposal_action, "check_proposal_in_cache_for_link", return_value="Cached"
        ), patch.object(
            page.proposal_action, "delete_proposal_from_cache"
        ) as delete_mock, patch.object(
            page.proposal_action, "update_bid_cache"
        ) as update_mock:
            page.bid_project(project)

        update_mock.assert_called_once()
        delete_mock.assert_not_called()

    def test_nda_is_signed_before_bidding(self):
        page = self.make_bid_page()
        page.client.place_bid.return_value = {"id": 1}
        project = make_project(upgrades={"NDA": True})
        env = {
            "FREELANCER_FULL_NAME": "Isaac",
            "FREELANCER_ADDRESS": "1 Main St",
            "FREELANCER_CITY": "Lagos",
            "FREELANCER_STATE": "Lagos",
            "FREELANCER_PHONE": "+2340000000",
            "FREELANCER_COUNTRY": "NG",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            page.proposal_action, "check_proposal_in_cache_for_link", return_value="Cached"
        ), patch.object(
            page.proposal_action, "delete_proposal_from_cache"
        ):
            page.bid_project(project)

        page.client.sign_nda.assert_called_once()
        args, _ = page.client.sign_nda.call_args
        self.assertEqual(args[0], 12345)
        self.assertEqual(args[1]["fullname"], "Isaac")
        page.client.place_bid.assert_called_once()

    def test_nda_skips_bid_when_details_missing(self):
        page = self.make_bid_page()
        project = make_project(upgrades={"NDA": True})
        cleaned = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("FREELANCER_")
        }
        with patch.dict(os.environ, cleaned, clear=True), patch(
            "freelancer_bot.bot.bidder.logger"
        ):
            page.bid_project(project)
        page.client.sign_nda.assert_not_called()
        page.client.place_bid.assert_not_called()

    def test_unfit_project_is_skipped(self):
        page = self.make_bid_page()
        project = make_project(budget={"minimum": 10, "maximum": 20})
        page.bid_project(project)
        page.client.place_bid.assert_not_called()

    def test_already_bid_project_is_skipped(self):
        page = self.make_bid_page()
        page.client.get_project_bids.return_value = {
            "bids": [{"bidder_id": 42, "amount": 100}]
        }
        project = make_project()
        with patch.object(page.proposal_action, "delete_proposal_from_cache") as delete_mock:
            page.bid_project(project)
        delete_mock.assert_called_once()
        page.client.place_bid.assert_not_called()

    def test_competitor_analysis_affects_bid_strategy(self):
        page = self.make_bid_page()
        page.client.place_bid.return_value = {"id": 10}
        page.client.get_project_bids.return_value = {
            "bids": [
                {
                    "bidder_id": 1,
                    "amount": 300,
                    "period": 5,
                    "milestone_percentage": 50,
                    "description": "Generic proposal",
                },
                {
                    "bidder_id": 2,
                    "amount": 400,
                    "period": 7,
                    "milestone_percentage": 50,
                    "description": "Another proposal",
                },
            ]
        }
        project = make_project(budget={"minimum": 100, "maximum": 1000})
        with patch.object(
            page.proposal_action,
            "check_proposal_in_cache_for_link",
            return_value="Cached",
        ), patch.object(page.proposal_action, "delete_proposal_from_cache"):
            page.bid_project(project)
        _, kwargs = page.client.place_bid.call_args
        self.assertEqual(kwargs["amount"], 350)
        self.assertEqual(kwargs["period"], 6)
        self.assertEqual(kwargs["milestone_percentage"], 50)

    def test_learning_store_records_success_and_failure(self):
        page = self.make_bid_page()
        page.history_store = MagicMock()
        page.client.place_bid.return_value = {"id": 777}
        project = make_project()
        with patch.object(
            page.proposal_action,
            "check_proposal_in_cache_for_link",
            return_value="Cached",
        ), patch.object(page.proposal_action, "delete_proposal_from_cache"):
            page.bid_project(project)
        page.history_store.record_bid.assert_called_once()

        page.client.place_bid.side_effect = FreelancerApiError("failed")
        with patch.object(
            page.proposal_action,
            "check_proposal_in_cache_for_link",
            return_value="Cached",
        ), patch.object(page.proposal_action, "update_bid_cache"):
            page.bid_project(make_project(id=22222))
        page.history_store.record_failed_attempt.assert_called_once()

    def test_filter_rejects_unmatched_skills(self):
        from freelancer_bot.bot.filters import ProjectFilter

        page = BidProjectPage(
            client=MagicMock(has_bid=MagicMock(return_value=False)),
            user_id=42,
            project_filter=ProjectFilter(skills=[{"id": 13, "name": "Python"}]),
        )
        project = make_project(jobs=[{"id": 99, "name": "Illustration"}])
        page.bid_project(project)
        page.client.place_bid.assert_not_called()

    def test_dry_run_does_not_bid_or_sign_nda(self):
        project = make_project(upgrades={"NDA": True})
        env = {
            "DRY_RUN": "true",
            "FREELANCER_FULL_NAME": "Isaac",
            "FREELANCER_ADDRESS": "1 Main St",
            "FREELANCER_CITY": "Lagos",
            "FREELANCER_STATE": "Lagos",
            "FREELANCER_PHONE": "+2340000000",
            "FREELANCER_COUNTRY": "NG",
        }
        with patch.dict(os.environ, env, clear=False):
            page = self.make_bid_page()
            with patch.object(
                page.proposal_action,
                "check_proposal_in_cache_for_link",
                return_value="Cached",
            ):
                page.bid_project(project)

        page.client.sign_nda.assert_not_called()
        page.client.place_bid.assert_not_called()


class FreelancerContextTest(unittest.TestCase):
    def test_missing_token_raises(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                FreelancerContext()

    @patch("freelancer_bot.bootstrap.FreelancerApiClient")
    def test_creates_api_client(self, client_cls):
        skills = [{"id": 13, "name": "Python"}]
        client_cls.return_value.get_self_user.return_value = {
            "id": 42,
            "jobs": skills,
        }
        with patch.dict(
            os.environ,
            {"FLN_OAUTH_TOKEN": "token", "FLN_URL": "https://example.test"},
            clear=True,
        ):
            context = FreelancerContext()

        client_cls.assert_called_once_with(
            oauth_token="token", base_url="https://example.test"
        )
        self.assertEqual(context.user_id, 42)
        self.assertEqual(context.skills, skills)
        client_cls.return_value.get_self_user.assert_called_once_with()

    def test_retries_transient_server_error(self):
        from unittest.mock import patch
        client = FreelancerApiClient(oauth_token="token", base_url="https://example.test")
        client.session.request = MagicMock()
        first = make_response(status_code=500, data={"status": "error", "message": "boom"})
        second = make_response(data={"status": "success", "result": {"id": 42}})
        client.session.request.side_effect = [first, second]
        with patch("freelancer_bot.api.client.time.sleep") as sleep_mock:
            self.assertEqual(client.get_self_user_id(), 42)
        sleep_mock.assert_called_once()
        self.assertEqual(client.session.request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
