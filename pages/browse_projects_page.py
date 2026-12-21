from functools import partial

from client import FreelancerApiClient, FreelancerApiError
from logs import get_logger

logger = partial(get_logger, __name__)


class BrowseProjects:
    def __init__(self, client: FreelancerApiClient, limit: int = 20) -> None:
        self.client = client
        self.limit = limit

    def get_projects(self) -> list[dict]:
        logger(to_console=True).info("Browsing projects...")
        try:
            result = self.client.search_active_projects(limit=self.limit)
        except FreelancerApiError as e:
            logger(to_console=True).error(
                f"Unable to retrieve projects from Freelancer API: {e}"
            )
            return []

        projects = result.get("projects") or []
        users = result.get("users") or {}
        for project in projects:
            owner_id = project.get("owner_id")
            owner = users.get(str(owner_id)) or users.get(owner_id) or {}
            project["_owner"] = owner
        return projects
