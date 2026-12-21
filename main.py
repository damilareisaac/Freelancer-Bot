from functools import partial
from dotenv import load_dotenv
import os
import time

from context import FreelancerContext
from logs import get_logger
from pages.bid_project_page import BidProjectPage
from pages.browse_projects_page import BrowseProjects
from services.bid_history import BidHistoryStore
from services.bid_manager import BidManager
from services.bid_strategy import BidStrategy
from services.proof_selector import ProofSelector
from services.project_filter import ProjectFilter
from services.project_repository import ProjectRepository
from services.proposal_variants import ProposalVariantSelector

load_dotenv(".env")


logger = partial(get_logger, __name__)


with FreelancerContext() as freelancer:
    history_store = BidHistoryStore()
    project_filter = ProjectFilter(skills=freelancer.skills)
    project_repository = ProjectRepository.from_env()
    bid_page = BidProjectPage(
        freelancer.client,
        freelancer.user_id,
        project_filter=project_filter,
        bid_strategy=BidStrategy(),
        history_store=history_store,
        proof_selector=ProofSelector.from_client(
            freelancer.client, freelancer.user_id
        ),
        variant_selector=ProposalVariantSelector(),
    )
    bid_manager = BidManager(freelancer.client, freelancer.user_id, history_store)
    seen_projects = {}
    seen_ttl = int(os.environ.get("PROJECT_SEEN_TTL_SECONDS") or 3600)
    poll_interval = int(os.environ.get("POLL_INTERVAL_SECONDS") or 180)
    while True:
        projects = BrowseProjects(
            freelancer.client,
            job_ids=sorted(project_filter.skill_ids),
            project_repository=project_repository,
        ).get_projects()
        logger(to_console=True).info(f"Browsed {len(projects)} projects")

        now = time.time()
        seen_projects = {
            project_id: seen_at
            for project_id, seen_at in seen_projects.items()
            if now - seen_at < seen_ttl
        }
        for project in projects:
            project_id = project.get("id")
            if project_id in seen_projects:
                continue
            try:
                bid_page.bid_project(project)
                if project_id is not None:
                    seen_projects[int(project_id)] = time.time()
            except Exception as e:
                logger(to_console=True).exception(
                    f"Unable to complete bid on project {project_id}: {e}"
                )
                continue

        try:
            updated = bid_manager.sync()
            logger(to_console=True).info(f"Synced {updated} bid outcomes")
            unread = bid_manager.unread_count(limit=20)
            if unread:
                logger(to_console=True).info(f"Unread messages: {unread}")
        except Exception as e:
            logger(to_console=True).error(f"Unable to sync bids/messages: {e}")

        # wait before checking again
        time.sleep(poll_interval)
