from functools import partial

from freelancer_bot.api import FreelancerApiClient, FreelancerApiError
from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = partial(get_logger, __name__)


class BrowseProjects:
    def __init__(
        self,
        client: FreelancerApiClient,
        limit: int | None = None,
        job_ids: list[int] | None = None,
        project_repository=None,
    ) -> None:
        self.client = client
        self.limit = (
            limit if limit is not None else Settings.from_env().projects_limit
        )
        self.job_ids = sorted({int(j) for j in (job_ids or [])}) or None
        self.project_repository = project_repository

    def get_projects(self) -> list[dict]:
        logger(to_console=True).info("Browsing projects...")
        try:
            if self.job_ids:
                result = self.client.search_active_projects(
                    limit=self.limit,
                    job_ids=self.job_ids,
                )
            else:
                result = self.client.search_active_projects(limit=self.limit)
        except FreelancerApiError as e:
            logger(to_console=True).error(
                f"Unable to retrieve projects from Freelancer API: {e}"
            )
            return []

        projects = result.get("projects") or []
        if self.job_ids and not projects:
            logger(to_console=True).info(
                "No projects matched skill filter; falling back to latest projects"
            )
            try:
                result = self.client.search_active_projects(limit=self.limit)
                projects = result.get("projects") or []
            except FreelancerApiError as e:
                logger(to_console=True).error(
                    f"Fallback project search failed: {e}"
                )
                return []

        users = result.get("users") or {}
        for project in projects:
            owner_id = project.get("owner_id")
            owner = users.get(str(owner_id)) or users.get(owner_id) or {}
            project["_owner"] = owner
        if self.project_repository is not None:
            try:
                stats = self.project_repository.record_search(
                    projects,
                    job_ids=self.job_ids,
                    limit=self.limit,
                    offset=0,
                )
                logger(to_console=True).info(
                    f"Tracked projects: {stats}"
                )
            except Exception as e:
                logger(to_console=True).error(
                    f"Unable to track projects in database: {e}"
                )
        return projects
