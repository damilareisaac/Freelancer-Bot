"""Safe smoke test for the Freelancer.com API integration.

Run with:
    python check_api.py

This only reads data. It never places bids or signs NDAs.
"""

import os
import sys

from dotenv import load_dotenv

from actions import PriceAction
from client import FreelancerApiClient, FreelancerApiError
from pages.bid_project_page import NDA_ENV_FIELDS

load_dotenv(".env")


def requires_nda(project: dict) -> bool:
    upgrades = project.get("upgrades") or {}
    return bool(upgrades.get("NDA") or upgrades.get("nda"))


def main() -> int:
    token = os.environ.get("FLN_OAUTH_TOKEN")
    client = FreelancerApiClient(
        oauth_token=token,
        base_url=os.environ.get("FLN_URL") or None,
    )

    if token:
        try:
            user_id = client.get_self_user_id()
            print(f"[OK] OAuth token valid for user id {user_id}")
        except FreelancerApiError as e:
            print(f"[FAIL] OAuth token check failed: {e}")
            return 1
    else:
        print(
            "[SKIP] FLN_OAUTH_TOKEN is not set; testing public project search only"
        )

    try:
        result = client.search_active_projects(limit=5)
    except FreelancerApiError as e:
        print(f"[FAIL] Active project search failed: {e}")
        return 1

    projects = result.get("projects") or []
    print(f"[OK] Active project search returned {len(projects)} projects")

    fit_count = 0
    for project in projects:
        price = PriceAction.from_project(project)
        fit = price.is_fit_for_bid()
        fit_count += int(fit)
        nda = requires_nda(project)
        print(
            f"  - id={project.get('id')} type={project.get('type')} "
            f"budget={price.price!r} fit={fit} NDA={nda} "
            f"title={project.get('title')!r}"
        )

    if projects:
        print(f"[OK] {fit_count}/{len(projects)} projects pass the price filter")

    missing_nda = [
        env_name
        for env_name in NDA_ENV_FIELDS.values()
        if not os.environ.get(env_name)
    ]
    if missing_nda:
        print(
            "[INFO] NDA projects will be skipped until these env vars are set: "
            + ", ".join(missing_nda)
        )
    else:
        print("[OK] NDA identity environment variables are set")

    return 0


if __name__ == "__main__":
    sys.exit(main())
