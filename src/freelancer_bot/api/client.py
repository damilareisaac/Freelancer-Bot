from typing import Any
import time

import requests

from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = get_logger(__name__)


class FreelancerApiError(Exception):
    def __init__(
        self,
        message: str,
        error_code: str | None = None,
        request_id: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.request_id = request_id
        self.status_code = status_code


class FreelancerApiClient:
    """Thin client for the official Freelancer.com REST API."""

    DEFAULT_BASE_URL = "https://www.freelancer.com"
    DEFAULT_TIMEOUT = 30

    def __init__(
        self,
        oauth_token: str | None = None,
        base_url: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        backoff_base_seconds: float | None = None,
    ) -> None:
        settings = Settings.from_env()
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.api_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.api_max_retries
        self.backoff_base_seconds = (
            backoff_base_seconds
            if backoff_base_seconds is not None
            else settings.api_backoff_base_seconds
        )
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Freelancer-Bot"})
        if oauth_token:
            self.session.headers.update({"Freelancer-OAuth-V1": oauth_token})

    def _request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
        form_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        retry: bool = True,
    ) -> dict:
        url = f"{self.base_url}/api/{endpoint.lstrip('/')}"
        attempt = 0
        while True:
            try:
                response = self.session.request(
                    method,
                    url,
                    params=params,
                    json=json_data,
                    data=form_data,
                    headers=headers,
                    timeout=self.timeout,
                )
            except requests.RequestException as e:
                if retry and attempt < self.max_retries:
                    delay = self.backoff_base_seconds * (2 ** attempt)
                    logger.error(
                        "Freelancer API %s %s failed (%s); retrying in %.1fs",
                        method, endpoint, e, delay,
                    )
                    time.sleep(delay)
                    attempt += 1
                    continue
                raise FreelancerApiError(f"Freelancer API request failed: {e}") from e

            if retry and (
                response.status_code == 429 or response.status_code >= 500
            ) and attempt < self.max_retries:
                delay = self.backoff_base_seconds * (2 ** attempt)
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = max(delay, float(retry_after))
                except (TypeError, ValueError):
                    pass
                logger.error(
                    "Freelancer API %s %s returned %s; retrying in %.1fs",
                    method, endpoint, response.status_code, delay,
                )
                time.sleep(delay)
                attempt += 1
                continue

            try:
                data = response.json()
            except ValueError as e:
                raise FreelancerApiError(
                    f"Invalid JSON response from Freelancer API: {response.text[:200]}",
                    status_code=response.status_code,
                ) from e

            if response.status_code >= 400 or data.get("status") != "success":
                raise FreelancerApiError(
                    data.get("message") or f"Freelancer API returned {response.status_code}",
                    error_code=data.get("error_code"),
                    request_id=data.get("request_id"),
                    status_code=response.status_code,
                )
            return data

    def get_self_user_id(self) -> int:
        data = self._request("GET", "users/0.1/self/")
        result = data.get("result") or {}
        if "id" not in result:
            raise FreelancerApiError("Unable to retrieve authenticated user id")
        return int(result["id"])

    def get_self_user(self) -> dict:
        data = self._request(
            "GET",
            "users/0.1/self/",
            params={
                "jobs": "true",
                "country_details": "true",
                "status": "true",
                "reputation": "true",
            },
        )
        result = data.get("result") or {}
        if "id" not in result:
            raise FreelancerApiError("Unable to retrieve authenticated user")
        return result

    def get_user(self, user_id: int) -> dict:
        data = self._request(
            "GET",
            f"users/0.1/users/{user_id}/",
            params={
                "user_details": "true",
                "country_details": "true",
                "status": "true",
                "reputation": "true",
            },
        )
        return data.get("result") or {}

    def get_portfolios(
        self,
        user_id: int,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        data = self._request(
            "GET",
            "users/0.1/portfolios/",
            params={"users[]": user_id, "limit": limit, "offset": offset},
        )
        result = data.get("result") or {}
        portfolios = result.get("portfolios") or {}
        return portfolios.get(str(user_id)) or portfolios.get(user_id) or []

    def get_reputation(self, user_id: int, role: str = "freelancer") -> dict:
        data = self._request(
            "GET",
            "users/0.1/reputations/",
            params={"users[]": user_id, "role": role},
        )
        result = data.get("result") or {}
        return result.get(str(user_id)) or result.get(user_id) or {}

    def search_active_projects(
        self,
        limit: int = 20,
        offset: int = 0,
        query: str = "",
        job_ids: list[int] | None = None,
        sort_field: str = "time_updated",
    ) -> dict:
        params: dict[str, Any] = {
            "query": query,
            "limit": limit,
            "offset": offset,
            "sort_field": sort_field,
            "full_description": "true",
            "job_details": "true",
            "upgrade_details": "true",
            "nda_signature_details": "true",
            "user_details": "true",
            "user_country_details": "true",
            "user_location_details": "true",
            "user_profile_description": "true",
        }
        if job_ids:
            params["jobs[]"] = sorted({int(job_id) for job_id in job_ids})
        data = self._request(
            "GET",
            "projects/0.1/projects/active/",
            params=params,
        )
        return data.get("result") or {}

    def get_project_bids(
        self,
        project_id: int,
        limit: int = 100,
        offset: int = 0,
        full_description: bool = True,
        user_details: bool = False,
    ) -> dict:
        params: dict[str, Any] = {
            "projects[]": project_id,
            "limit": limit,
            "offset": offset,
        }
        if full_description:
            params["full_description"] = "true"
        if user_details:
            params["user_details"] = "true"
        data = self._request("GET", "projects/0.1/bids/", params=params)
        return data.get("result") or {}

    def get_my_bids(
        self,
        bidder_id: int,
        limit: int = 100,
        offset: int = 0,
    ) -> dict:
        data = self._request(
            "GET",
            "projects/0.1/bids/",
            params={
                "bidders[]": bidder_id,
                "limit": limit,
                "offset": offset,
            },
        )
        return data.get("result") or {}

    def get_bid(self, bid_id: int) -> dict:
        data = self._request("GET", f"projects/0.1/bids/{bid_id}/")
        return data.get("result") or {}

    def update_bid(
        self,
        bid_id: int,
        description: str | None = None,
        amount: int | float | None = None,
        period: int | None = None,
        milestone_percentage: int | float | None = None,
    ) -> dict:
        payload = {
            key: value
            for key, value in {
                "description": description,
                "amount": amount,
                "period": period,
                "milestone_percentage": milestone_percentage,
            }.items()
            if value is not None
        }
        if not payload:
            raise ValueError("No bid fields provided to update")
        data = self._request(
            "PUT",
            f"projects/0.1/bids/{bid_id}/",
            json_data=payload,
        )
        return data.get("result") or {}

    def retract_bid(self, bid_id: int) -> dict:
        data = self._request(
            "PUT",
            f"projects/0.1/bids/{bid_id}/",
            params={"action": "retract"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        return data.get("result") or {}

    def has_bid(self, project_id: int, bidder_id: int) -> bool:
        data = self._request(
            "GET",
            "projects/0.1/bids/",
            params={
                "projects[]": project_id,
                "bidders[]": bidder_id,
                "limit": 1,
            },
        )
        result = data.get("result") or {}
        return bool(result.get("bids"))

    def place_bid(
        self,
        project_id: int,
        bidder_id: int,
        description: str,
        amount: int,
        period: int,
        milestone_percentage: int = 100,
    ) -> dict:
        payload = {
            "project_id": project_id,
            "bidder_id": bidder_id,
            "description": description,
            "amount": amount,
            "period": period,
            "milestone_percentage": milestone_percentage,
        }
        data = self._request("POST", "projects/0.1/bids/", json_data=payload, retry=False)
        return data.get("result") or {}

    def sign_nda(self, project_id: int, identity: dict[str, str]) -> dict:
        payload = {"action": "sign_nda", **identity}
        data = self._request(
            "PUT",
            f"projects/0.1/projects/{project_id}/",
            json_data=payload,
        )
        return data.get("result") or {}

    def post_message(self, thread_id: int, message: str) -> dict:
        data = self._request(
            "POST",
            f"messages/0.1/threads/{thread_id}/messages/",
            form_data={"message": message},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        return data.get("result") or {}

    def get_threads(
        self,
        limit: int = 20,
        offset: int = 0,
        unread_only: bool = False,
    ) -> dict:
        params: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "message_count": "true",
            "unread_count": "true",
            "last_message": "true",
        }
        if unread_only:
            params["is_read"] = "false"
        data = self._request("GET", "messages/0.1/threads/", params=params)
        return data.get("result") or {}

    def get_messages(
        self,
        thread_id: int,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        data = self._request(
            "GET",
            "messages/0.1/messages/",
            params={
                "threads[]": thread_id,
                "limit": limit,
                "offset": offset,
            },
        )
        return data.get("result") or {}
