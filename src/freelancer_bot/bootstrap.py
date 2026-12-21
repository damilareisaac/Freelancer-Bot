from functools import partial

from freelancer_bot.api import FreelancerApiClient
from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = partial(get_logger, __name__)


class FreelancerContext:
    """Authenticate against the official Freelancer.com API using an OAuth token."""

    def __init__(self) -> None:
        settings = Settings.from_env()
        oauth_token = settings.fln_oauth_token
        if not oauth_token:
            raise RuntimeError(
                "FLN_OAUTH_TOKEN is not set. Create an OAuth token in the "
                "Freelancer.com developer portal and add it to .env."
            )

        self.client = FreelancerApiClient(
            oauth_token=oauth_token,
            base_url=settings.fln_url,
        )
        logger(to_console=True).info("Using the official Freelancer.com API")
        self.user = self.client.get_self_user()
        self.user_id = int(self.user["id"])
        self.skills = self.user.get("jobs") or []
        logger(to_console=True).info(f"Authenticated as user {self.user_id}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, trace) -> bool:
        if exc_type and not issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            logger().exception(f"{trace}")
        logger().info("Exiting Freelancer API context")
        return False
