from functools import partial
from dotenv import load_dotenv
import time

from context import FreelancerContext
from logs import get_logger
from pages.bid_project_page import BidProjectPage
from pages.browse_projects_page import BrowseProjects
from services.bid_history import BidHistoryStore
from services.bid_manager import BidManager
from services.bid_strategy import BidStrategy
from services.project_filter import ProjectFilter

load_dotenv(".env")


logger = partial(get_logger, __name__)


with FreelancerContext() as freelancer:
    history_store = BidHistoryStore()
    project_filter = ProjectFilter(skills=freelancer.skills)
    bid_page = BidProjectPage(
        freelancer.client,
        freelancer.user_id,
        project_filter=project_filter,
        bid_strategy=BidStrategy(),
        history_store=history_store,
    )
    bid_manager = BidManager(freelancer.client, freelancer.user_id, history_store)
    while True:
        projects = BrowseProjects(freelancer.client).get_projects()
        logger(to_console=True).info(f"Browsed {len(projects)} projects")

        if len(projects) >= 20:
            for project in projects:
                try:
                    bid_page.bid_project(project)
                except Exception as e:
                    logger(to_console=True).exception(
                        f"Unable to complete bid on project {project.get('id')}: {e}"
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

        # wait 3 minutes before checking again
        time.sleep(180)
