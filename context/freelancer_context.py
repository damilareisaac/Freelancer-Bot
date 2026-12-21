from functools import partial
import os

from client import FreelancerApiClient
from logs import get_logger

logger = partial(get_logger, __name__)


class FreelancerContext:
    """Authenticate against the official Freelancer.com API using an OAuth token."""

    def __init__(self) -> None:
        oauth_token = os.environ.get("FLN_OAUTH_TOKEN")
        if not oauth_token:
            raise RuntimeError(
                "FLN_OAUTH_TOKEN is not set. Create an OAuth token in the "
                "Freelancer.com developer portal and add it to .env."
            )

        self.client = FreelancerApiClient(
            oauth_token=oauth_token,
            base_url=os.environ.get("FLN_URL") or None,
        )
        logger(to_console=True).info("Using the official Freelancer.com API")
        self.user = self.client.get_self_user()
        self.user_id = int(self.user["id"])
        self.skills = self.user.get("jobs") or []
        logger(to_console=True).info(f"Authenticated as user {self.user_id}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, trace) -> bool:
        if exc_type:
            logger().exception(f"{trace}")
        logger().info("Exiting Freelancer API context")
        return False
