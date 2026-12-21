# Freelancer Bot

A Freelancer.com bidding bot built on the official REST API. It discovers skill-matched projects, analyzes competitor bids, scores risk, generates proposal variants with DeepSeek via OpenRouter, places guarded bids, and tracks results over time.

## Architecture

```text
src/freelancer_bot/
├── api/          Freelancer REST API client and errors
├── bot/          Discovery, bidder, project filters, bid safety limits, profile audit
├── pricing/      Price parsing, scope estimation, bid strategy
├── analysis/     Competitor analysis, proof selection, proposal variants, risk scoring
├── llm/          OpenRouter proposal generation and message drafting
├── storage/      Bid history (SQLite), bid manager, tracked projects (Postgres)
├── cli/          Bot runner, API check, management CLI
├── config.py     Centralized environment settings
└── logging_config.py
```

## Setup

```bash
pip install poetry==2.5.3
poetry install
cp .env.example .env
```

Fill in `.env`:

```dotenv
FLN_OAUTH_TOKEN=your_freelancer_oauth_token
OPENROUTER_API_KEY=your_openrouter_key
FREELANCER_FULL_NAME=...
FREELANCER_ADDRESS=...
FREELANCER_CITY=...
FREELANCER_STATE=...
FREELANCER_PHONE=...
FREELANCER_COUNTRY=...
```

Postgres stores tracked projects, search runs, snapshots, and bid history:

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/freelancer_bot
```

Use RDS for an always-on bot; only the URL changes. Run migrations:

```bash
poetry run alembic upgrade head
```

Legacy SQLite history can be imported once with:

```bash
poetry run fln-manage import-history --path bid_history.db
```

## Commands

```bash
poetry run fln-check                         # Safe API/OAuth smoke test
DRY_RUN=true poetry run fln-bot              # Dry run; no live bids or NDAs
poetry run fln-bot                           # Live bot loop
poetry run fln-manage sync                   # Sync bid outcomes
poetry run fln-manage list                   # List your bids
poetry run fln-manage analytics              # Win rate and variant analytics
poetry run fln-manage insights               # Bid/proposal performance review
poetry run fln-manage doctor                 # Validate env/API/DB settings
poetry run fln-manage questions PROJECT_ID   # Draft clarification questions for manual posting
poetry run fln-manage tracked                # List Postgres-tracked projects
poetry run fln-manage tracked-summary        # Project tracking summary
poetry run fln-manage dry-runs               # Review dry-run proposals
poetry run fln-manage inbox                  # Show message threads
poetry run fln-manage draft-reply THREAD_ID  # Draft a reply with DeepSeek
poetry run fln-manage follow-ups --hours 24  # Bids due for follow-up
poetry run fln-manage follow-ups --draft     # Include draft follow-up messages
poetry run fln-manage export --format csv --output bids.csv
poetry run fln-manage export --format json
poetry run fln-manage import-history --path bid_history.db
poetry run fln-manage profile-audit          # Audit profile completeness
```

Legacy wrappers `python main.py`, `python check_api.py`, and `python manage_bids.py` still work after installation.

## Safety controls

Bid limits are enabled by default:

```dotenv
MAX_BIDS_PER_CYCLE=1
MAX_BIDS_PER_DAY=5
MIN_SECONDS_BETWEEN_BIDS=30
MAX_DAILY_BID_VALUE=2000
BID_MAX_RISK_SCORE=60
```

Set a numeric limit to `0` to disable it. Always run with `DRY_RUN=true` and review `fln-manage dry-runs` before live bidding.

## Discovery and proposal options

```dotenv
PROJECTS_LIMIT=100
POLL_INTERVAL_SECONDS=180
PROJECT_SEEN_TTL_SECONDS=3600
BID_REQUIRE_SKILL_MATCH=true
BID_SKIP_PREFERRED_ONLY=true
BID_SKIP_QUALIFICATION_REQUIRED=true
BID_SKIP_NDA=false
BID_PROPOSAL_VARIANT=
BID_PRICING_STRATEGY=competitive
BID_DEFAULT_MILESTONE=100
```

`BID_PROPOSAL_VARIANT` can force one of: `question_led`, `mini_plan`, `direct_recommendation`, `concise_proof`.

## Docker

```bash
docker compose up --build
```

The compose setup runs Postgres, applies migrations, and starts the bot with `DRY_RUN=true` by default.

## Testing and quality

```bash
make test
make compile
make check
make migrate
pre-commit install
pre-commit run --all-files
```

## Local macOS scheduler

To run the bot continuously in the background with `launchd`:

```bash
./scripts/install_launchd.sh
```

Logs go to `launchd.out.log` and `launchd.err.log`. Stop it with:

```bash
launchctl unload -w ~/Library/LaunchAgents/com.isaac.freelancer-bot.plist
```

Make sure `DRY_RUN` and bid safety limits are configured in `.env` before enabling the scheduler.
