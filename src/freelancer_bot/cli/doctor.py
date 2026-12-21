import os
import sys
from collections import Counter

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from freelancer_bot.api import FreelancerApiClient, FreelancerApiError
from freelancer_bot.config import Settings


REQUIRED_ENV = (
    "FLN_OAUTH_TOKEN",
    "OPENROUTER_API_KEY",
    "FREELANCER_FULL_NAME",
    "FREELANCER_ADDRESS",
    "FREELANCER_CITY",
    "FREELANCER_STATE",
    "FREELANCER_PHONE",
    "FREELANCER_COUNTRY",
)


def run_checks():
    results = []

    def add(ok, message):
        results.append((bool(ok), message))

    for key in REQUIRED_ENV:
        add(bool(os.environ.get(key)), f"env {key} is {'set' if os.environ.get(key) else 'missing'}")

    settings = Settings.from_env()
    if settings.dry_run:
        add(True, "DRY_RUN=true (safe mode)")
    else:
        add(True, "DRY_RUN=false (live bidding enabled)")

    client = FreelancerApiClient(
        oauth_token=settings.fln_oauth_token,
        base_url=settings.fln_url,
    )
    try:
        user = client.get_self_user()
        add(True, f"Freelancer auth OK (user {user.get('id')})")
    except Exception as e:
        add(False, f"Freelancer auth failed: {e}")

    try:
        result = client.search_active_projects(limit=1)
        add(True, f"Project search OK ({len(result.get('projects') or [])} sample)")
    except Exception as e:
        add(False, f"Project search failed: {e}")

    if not settings.database_url:
        add(False, "DATABASE_URL is not set")
    else:
        try:
            engine = create_engine(settings.database_url, pool_pre_ping=True)
            with engine.connect() as connection:
                version = connection.execute(text("select version_num from alembic_version")).scalar()
                tables = set(connection.execute(text(
                    "select tablename from pg_tables where schemaname='public'"
                )).scalars())
            required = {"projects", "project_snapshots", "search_runs", "bid_history"}
            missing = required - tables
            add(not missing, f"Postgres OK (migration {version})" if not missing else f"Postgres missing tables: {sorted(missing)}")
        except Exception as e:
            add(False, f"Postgres check failed: {e}")

    return results


def main():
    load_dotenv(".env")
    results = run_checks()
    for ok, message in results:
        print(f"[{'OK' if ok else 'FAIL'}] {message}")
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
