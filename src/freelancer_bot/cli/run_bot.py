from collections import Counter
from functools import partial
import signal
import time

from dotenv import load_dotenv

from freelancer_bot.analysis.proof_selector import ProofSelector
from freelancer_bot.analysis.proposal_variants import ProposalVariantSelector
from freelancer_bot.bootstrap import FreelancerContext
from freelancer_bot.bot.bidder import BidProjectPage
from freelancer_bot.bot.discovery import BrowseProjects
from freelancer_bot.bot.filters import ProjectFilter
from freelancer_bot.bot.limits import BidGuard
from freelancer_bot.config import Settings
from freelancer_bot.logging_config import configure_logging, get_logger
from freelancer_bot.pricing.strategy import BidStrategy
from freelancer_bot.storage.bid_history import BidHistoryStore
from freelancer_bot.storage.bid_manager import BidManager
from freelancer_bot.storage.project_repository import ProjectRepository

logger = partial(get_logger, __name__)


def main():
    load_dotenv(".env")
    settings = Settings.from_env()
    configure_logging(settings.log_file, settings.log_level)

    def _stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    try:
        run_loop(settings)
    except KeyboardInterrupt:
        logger(to_console=True).info("Shutting down cleanly")


def run_loop(settings):
    with FreelancerContext() as freelancer:
        history_store = BidHistoryStore()
        project_filter = ProjectFilter(skills=freelancer.skills, profile=freelancer.user)
        project_repository = ProjectRepository.from_env()
        bid_guard = BidGuard(settings, history_store)
        bid_page = BidProjectPage(
            freelancer.client,
            freelancer.user_id,
            project_filter=project_filter,
            bid_strategy=BidStrategy(),
            history_store=history_store,
            proof_selector=ProofSelector.from_client(
                freelancer.client, freelancer.user_id
            ),
            variant_selector=ProposalVariantSelector(history_store=history_store),
            bid_guard=bid_guard,
        )
        bid_manager = BidManager(freelancer.client, freelancer.user_id, history_store)
        seen_projects = {}

        while True:
            bid_guard.start_cycle()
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
                if now - seen_at < settings.project_seen_ttl_seconds
            }
            outcome_counts = Counter()
            for project in projects:
                project_id = project.get("id")
                if project_id in seen_projects:
                    outcome_counts["seen"] += 1
                    continue
                try:
                    result = bid_page.bid_project(project)
                    outcome_counts[result] += 1
                    if result == "limit_reached":
                        logger(to_console=True).info(
                            "Bid safety limit reached; stopping this cycle"
                        )
                        break
                    if result == "quota_exhausted":
                        logger(to_console=True).info(
                            "Bid quota exhausted; stopping this cycle"
                        )
                        break
                    if project_id is not None:
                        seen_projects[int(project_id)] = time.time()
                except Exception as e:
                    outcome_counts["error"] += 1
                    logger(to_console=True).exception(
                        f"Unable to complete bid on project {project_id}: {e}"
                    )
                    continue
            logger(to_console=True).info(f"Cycle summary: {dict(outcome_counts)}")

            try:
                updated = bid_manager.sync()
                logger(to_console=True).info(f"Synced {updated} bid outcomes")
                unread = bid_manager.unread_count(limit=20)
                if unread:
                    logger(to_console=True).info(f"Unread messages: {unread}")
            except Exception as e:
                logger(to_console=True).error(f"Unable to sync bids/messages: {e}")

            time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    main()
