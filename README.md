# Freelancer Bot

A Freelancer.com bidding bot built on the official REST API. It discovers skill-matched projects, analyzes competitor bids, scores risk, generates proposal variants with DeepSeek via OpenRouter, places bids, watches incoming client messages, auto-replies to low-risk messages, and escalates anything needing a human decision to Telegram.

## Architecture

There are two long-running processes:

```text
fln-bot    Bidding loop
           ├── Freelancer REST API (projects, bids, NDA)
           ├── OpenRouter (proposal generation)
           ├── Postgres (tracked projects, snapshots, search runs, bid history)
           └── SQLite / bid_history.db (local bid history + analytics)

fln-watch  Message watcher + Telegram triage
           ├── Freelancer REST API (message threads)
           ├── OpenRouter (reply drafting / triage decision)
           ├── Telegram Bot API (alerts to you)
           └── message_state.json (last processed message per thread)

Postgres   Managed locally, in Docker, or RDS / any managed Postgres
```

Repository layout:

```text
src/freelancer_bot/
├── api/          Freelancer REST API client and errors
├── bot/          Discovery, bidder, filters, limits, notifications
├── pricing/      Price parsing, scope estimation, bid strategy
├── analysis/     Competitor analysis, proof selection, proposal variants, risk scoring
├── llm/          OpenRouter proposal generation and message auto-responder
├── storage/      Bid history (SQLite), bid manager, tracked projects (Postgres)
├── cli/          fln-bot, fln-check, fln-manage, fln-watch entrypoints
├── config.py     Centralized environment settings
└── logging_config.py

scripts/
├── seed_message_state.py              Snapshot existing threads before first watcher start
├── install_launchd.sh                 macOS launchd installer (bot, watch, awake)
├── com.isaac.freelancer-bot.plist.template
├── com.isaac.freelancer-bot.watch.plist.template
├── com.isaac.caffeinate.plist.template
├── install_systemd.sh                 Linux systemd installer (bot, watch)
└── systemd/
    ├── freelancer-bot.service.template
    └── freelancer-bot-watch.service.template
```

## Setup

Requirements: Python 3.10+, Poetry 2.5.3, Postgres 13+, and optionally `pdftotext` (from `poppler-utils` / `poppler`) for reading a LinkedIn profile PDF.

```bash
pip install poetry==2.5.3
poetry install
cp .env.example .env
chmod 600 .env
```

Fill in `.env` (never commit it; it is ignored by git):

```dotenv
FLN_OAUTH_TOKEN=your_freelancer_oauth_token
OPENROUTER_API_KEY=your_openrouter_key

FREELANCER_FULL_NAME=...
FREELANCER_ADDRESS=...
FREELANCER_CITY=...
FREELANCER_STATE=...
FREELANCER_PHONE=...
FREELANCER_COUNTRY=...

DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/freelancer_bot
```

Telegram notifications are optional; leave the Telegram keys blank for log-only triage:

```dotenv
TELEGRAM_BOT_TOKEN=123456:ABC-your-bot-token
TELEGRAM_CHAT_ID=123456789
```

See [Telegram notifications](#telegram-notifications) for how to obtain both values.

Apply database migrations:

```bash
poetry run alembic upgrade head
```

If you have an existing SQLite bid history, import it once:

```bash
poetry run fln-manage import-history --path bid_history.db
```

Before starting `fln-watch` for the first time, snapshot existing message threads so old conversations are not treated as new and auto-replied to:

```bash
poetry run python scripts/seed_message_state.py
```

Run this only on first setup (or when you deliberately want to mark all current threads as seen). It writes `MESSAGE_STATE_FILE` (default `message_state.json`).

Verify everything:

```bash
poetry run fln-manage doctor
poetry run fln-check
poetry run python -m unittest discover -s tests -t . -v
```

## Commands

```bash
poetry run fln-check                         # Safe API/OAuth smoke test
DRY_RUN=true poetry run fln-bot              # Dry run; no live bids or NDAs
poetry run fln-bot                           # Live bot loop
poetry run fln-watch                         # Message watcher + Telegram triage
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
poetry run python scripts/seed_message_state.py  # Mark existing threads as seen
```

Legacy wrappers `python main.py`, `python check_api.py`, and `python manage_bids.py` still work after installation.

## Telegram notifications

`fln-watch` polls client messages and sends triage alerts to Telegram.

1. Message `@BotFather` in Telegram, create a bot, and copy its token into `TELEGRAM_BOT_TOKEN`.
2. Send your bot a message (e.g. `/start`), then get your numeric chat ID from `@userinfobot` or:
   ```bash
   curl "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates"
   # look for result[].message.chat.id
   ```
3. Set `TELEGRAM_CHAT_ID` to that number and test:
   ```bash
   poetry run python -c "from dotenv import load_dotenv; load_dotenv('.env'); from freelancer_bot.bot.notifications import TelegramNotifier; print(TelegramNotifier().send('Test alert'))"
   ```

### Auto-reply vs triage behavior

`AUTO_REPLY_ENABLED` controls what `fln-watch` does with incoming client messages:

| Setting | Behavior |
| --- | --- |
| `AUTO_REPLY_ENABLED=true` (default) | Low-risk messages (greetings, availability, standard stack, confirming receipt, standard process willingness) get an automatic reply. High-risk messages (pricing/budget, deadlines, contracts/signatures, legal terms, credentials/personal data, unclear or new scope, responder errors) are **not** answered and trigger a Telegram alert for you. |
| `AUTO_REPLY_ENABLED=false` | No automatic replies are posted. Every client message is escalated to Telegram. |

`DRY_RUN` does **not** stop `fln-watch` from posting replies — only `AUTO_REPLY_ENABLED` does.

`fln-watch` stores the last processed message ID per thread in `MESSAGE_STATE_FILE` (default `message_state.json`) so each new message is handled once. Keep this file persistent across restarts and image rebuilds.

## Configuration reference

All settings are read from the environment / `.env`; see `.env.example` for the full annotated list.

| Variable | Purpose / notes |
| --- | --- |
| `FLN_OAUTH_TOKEN` | Freelancer.com OAuth token (required) |
| `FLN_URL` | Freelancer API base URL (default `https://www.freelancer.com`) |
| `DRY_RUN` | `true` generates proposals without placing live bids or signing NDAs |
| `OPENROUTER_API_KEY` | OpenRouter API key for proposals and auto-replies |
| `OPENROUTER_MODEL` | Default `deepseek/deepseek-v4.1-flash` |
| `DATABASE_URL` | Postgres URL, e.g. `...@host:5432/freelancer_bot?sslmode=require` for RDS |
| `FREELANCER_*` | Identity details used for NDA signing |
| `MAX_BIDS_PER_CYCLE`, `MAX_BIDS_PER_DAY`, `MAX_DAILY_BID_VALUE`, `MIN_SECONDS_BETWEEN_BIDS` | Bid safety limits. **`0` disables a limit (unlimited).** |
| `BID_MAX_RISK_SCORE` | Skip projects at or above this risk score (`0` disables) |
| `BID_HISTORY_DB` | SQLite history path (default `bid_history.db`) |
| `PROJECTS_LIMIT`, `POLL_INTERVAL_SECONDS` | Project discovery behavior |
| `MESSAGE_POLL_INTERVAL_SECONDS` | Watcher polling interval (default 30s) |
| `AUTO_REPLY_ENABLED` | See auto-reply vs triage behavior above |
| `MESSAGE_STATE_FILE` | Watcher state path (default `message_state.json`) |
| `PROFILE_PDF_PATH` | Optional LinkedIn profile PDF (requires `pdftotext`) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram notification credentials; blank = log-only |
| `LOG_FILE`, `LOG_LEVEL`, `LOG_JSON` | Logging configuration |

## Safety controls

Example conservative limits:

```dotenv
MAX_BIDS_PER_CYCLE=1
MAX_BIDS_PER_DAY=5
MIN_SECONDS_BETWEEN_BIDS=30
MAX_DAILY_BID_VALUE=2000
BID_MAX_RISK_SCORE=60
```

A numeric limit of `0` disables that limit. Unlimited bidding in live mode (`DRY_RUN=false` with `0` caps) is deliberately supported but risky; if you use it, monitor the bot and Telegram alerts closely. Always run with `DRY_RUN=true` and review `fln-manage dry-runs` before enabling live bidding.

Other options:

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

## Running continuously

### macOS (launchd)

Run both processes in the background as user LaunchAgents:

```bash
./scripts/install_launchd.sh          # installs bot, watcher, and keep-awake
./scripts/install_launchd.sh bot      # only the bidding bot
./scripts/install_launchd.sh watch    # only the message watcher
./scripts/install_launchd.sh awake    # only caffeinate (keep-awake)
```

Note: after pulling changes to `pyproject.toml` entrypoints, run `poetry install` once so `fln-bot` / `fln-watch` exist in the virtualenv.

| Service label | Runs | Purpose |
| --- | --- | --- |
| `com.isaac.freelancer-bot` | `fln-bot` | Bidding loop |
| `com.isaac.freelancer-bot.watch` | `fln-watch` | Message watcher + Telegram alerts |
| `com.isaac.caffeinate` | `caffeinate -i -m -s` | Prevents idle/system/disk sleep |

Manage and inspect:

```bash
launchctl list | grep -E 'freelancer|caffeinate'
tail -f launchd.watch.out.log        # watcher console output
tail -f my_app.log                   # application log
tail -f launchd.out.log              # bot console output

# Restart one service
./scripts/install_launchd.sh watch

# Stop a service
launchctl unload -w ~/Library/LaunchAgents/com.isaac.freelancer-bot.plist
launchctl unload -w ~/Library/LaunchAgents/com.isaac.freelancer-bot.watch.plist
launchctl unload -w ~/Library/LaunchAgents/com.isaac.caffeinate.plist
```

#### macOS sleep and keep-awake behavior

- `caffeinate -i -m -s` blocks idle sleep (including on battery), disk sleep, and AC system sleep. The display can still turn off.
- Closing the lid still sleeps a MacBook unless clamshell mode is used (external display + power + keyboard) or a tool such as Amphetamine is configured to allow closed-display mode.
- On battery the Mac stays awake but drains faster; macOS still forces sleep on critically low battery.
- Keeping the Mac awake does not bypass FileVault, the screen lock, or an admin password. Still set the screen lock to immediate (see [Security hardening](#security-hardening)).

### Linux / VPS / VPC (systemd)

For 24/7 operation, an always-on Linux server or cloud instance is more reliable than a laptop. The repository ships systemd templates and an installer.

Recommended topology:

```text
Internet
  └── NAT Gateway (outbound HTTPS 443 only; no inbound app ports)
        └── EC2 / VM / container in a private subnet
              ├── fln-bot
              ├── fln-watch
              └── Postgres (RDS / managed, private subnet, port 5432 from app SG only)
```

- **No inbound ports are needed.** `fln-bot` and `fln-watch` make outbound HTTPS calls only (Freelancer API, OpenRouter, Telegram `api.telegram.org`) and connect outbound to Postgres.
- Put the instance in a **private subnet** with a NAT Gateway (or VPC endpoints where available). Security Group inbound: none. Outbound: TCP 443 to the internet via NAT and TCP 5432 to the RDS Security Group.
- Use **RDS / managed Postgres** with private subnets, encryption at rest, automated backups, and `sslmode=require` in `DATABASE_URL`.
- Use **Systems Manager Session Manager** instead of public SSH. If SSH is required, restrict port 22 to your admin IP and use key-only auth.
- Run **exactly one** bot and **one** watcher. Multiple replicas will place duplicate bids and send duplicate replies/alerts.
- Persist `message_state.json`, `bid_history.db`, and `bid_cache.json` on durable storage (instance EBS or named container volumes). On a fresh instance, run `scripts/seed_message_state.py` **before** starting `fln-watch` so historical threads are not auto-replied to.
- Keep secrets out of git and out of world-readable files. Prefer AWS Secrets Manager / SSM Parameter Store rendered into a `chmod 600 .env` owned by the service user, or inject environment variables securely. Never bake keys into images or systemd unit files.

Install and start with systemd (optional dedicated non-root service user shown first):

```bash
# Optional: dedicated service user owning the project and its secrets
sudo useradd --system --create-home --shell /bin/bash freelancer
sudo mkdir -p /opt/freelancer-bot
sudo chown freelancer:freelancer /opt/freelancer-bot
sudo -iu freelancer

# Ubuntu / Debian prerequisites (as root or with sudo)
sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv git poppler-utils
python3 -m pip install --user poetry==2.5.3

git clone <your-repo-url> /opt/freelancer-bot
cd /opt/freelancer-bot

poetry install
cp .env.example .env
chmod 600 .env
# Edit .env: FLN_OAUTH_TOKEN, OPENROUTER_API_KEY, DATABASE_URL (managed Postgres,
# sslmode=require), Telegram keys, identity fields, limits, etc.

poetry run alembic upgrade head
poetry run python scripts/seed_message_state.py
poetry run fln-manage doctor

# Installs /etc/systemd/system/freelancer-bot*.service, enables and starts them
sudo ./scripts/install_systemd.sh all
# Or individually:
# sudo ./scripts/install_systemd.sh bot
# sudo ./scripts/install_systemd.sh watch
```

The installer detects the project directory, Poetry path, and the non-root user (`SUDO_USER`) and renders units that run with `Restart=always` and log to journald. It refuses to run the bot as `root`.

Operate the services:

```bash
systemctl status freelancer-bot freelancer-bot-watch
journalctl -u freelancer-bot -f
journalctl -u freelancer-bot-watch -f

sudo systemctl restart freelancer-bot-watch
sudo systemctl stop freelancer-bot freelancer-bot-watch
sudo systemctl disable --now freelancer-bot freelancer-bot-watch
```

For a desktop Linux machine that should never idle-sleep, you can mask sleep targets (not needed on VPS/VPC servers):

```bash
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

### Docker / Docker Compose

The compose stack runs Postgres, a one-shot migration job, `fln-bot`, and `fln-watch` with persistent volumes for bid history and watcher state.

```bash
cp .env.example .env
chmod 600 .env
# Edit .env. Compose uses its own Postgres service by default.

# Start database and run migrations
docker compose up -d db
docker compose run --rm migrate

# Seed watcher state once before starting the watcher
docker compose run --rm watcher python scripts/seed_message_state.py

# Start bot + watcher
docker compose up -d bot watcher

docker compose ps
docker compose logs -f bot watcher
```

State and persistence:

```text
postgres_data  Postgres data (dev only; use managed Postgres in production)
bot_data       bid_history.db and my_app.log
watcher_state  message_state.json and watcher log
```

`docker compose down` stops containers and preserves volumes. `docker compose down -v` deletes all volumes, including Postgres data and watcher state; after that, re-seed state before starting the watcher to avoid replying to old threads.

Notes:

- Compose defaults `DRY_RUN` to `${DRY_RUN:-true}` (true if unset in `.env`).
- `PROFILE_PDF_PATH` inside a container must point to a path inside the container, e.g. `PROFILE_PDF_PATH=/app/state/Profile.pdf`. Copy the PDF into the watcher state volume or bind-mount it.
- For production on a VPS/EC2, replace the bundled `db` service with managed Postgres (set `DATABASE_URL` to it), use secrets injection, restrict inbound ports to none, and run single replicas of `bot` and `watcher`.
- The Dockerfile installs `poppler-utils` so `pdftotext` works inside the container.

## Security hardening

Secrets in `.env`: `FLN_OAUTH_TOKEN`, `OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `DATABASE_URL` credentials, and NDA identity fields.

```bash
chmod 600 .env
# Confirm .env is not tracked
git check-ignore -v .env
```

- Never commit `.env` or share it. If a token leaks, rotate it in Freelancer / OpenRouter / BotFather and update the deployment.
- Logs (`my_app.log`, `launchd.*.log`, journald) and Telegram messages can contain client message text. Restrict access to logs and review retention.
- Review the Telegram alert output and logs regularly; automatic replies are sent as you. Use `AUTO_REPLY_ENABLED=false` if you want notification-only behavior.
- With unlimited bid limits (`0`) and `DRY_RUN=false`, the bot can bid without cap. Prefer conservative limits until you trust the pipeline.
- On macOS:
  - FileVault ON (System Settings → Privacy & Security → FileVault).
  - Screen lock immediate:
    ```bash
    sudo sysadminctl -screenLock immediate -password -
    ```
    or System Settings → Lock Screen → Require password: Immediately.
  - Firewall ON:
    ```bash
    sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on
    ```
    or System Settings → Network → Firewall.
  - Do not enable auto-login; keep the Mac physically secure.
- On Linux/VPC:
  - No inbound security group ports; use SSM Session Manager instead of public SSH.
  - Run as a dedicated non-root user; keep `.env` mode 600 owned by that user.
  - Encrypt disks/RDS, enable automated backups, keep the OS and dependencies patched.
  - Use least-privilege IAM / secrets scopes.
- Keep dependencies updated (`poetry update`, review, `make test`) and never expose the bot on a public HTTP port.

## Testing and quality

```bash
make test
make compile
make check
make migrate
pre-commit install
pre-commit run --all-files
```

## Troubleshooting

- **`Command not found: fln-watch`**: run `poetry install` so the entrypoint is installed in the virtualenv.
- **Watcher logs `telegram=log-only`**: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`; make sure you messaged the bot first.
- **Watcher auto-replied to old threads**: state file was empty/missing. Stop the watcher, run `poetry run python scripts/seed_message_state.py`, then restart.
- **No replies/alerts overnight**: the machine slept (check `pmset -g assertions` on macOS or use a Linux/VPS deployment) or the watcher isn't running (`launchctl list | grep freelancer` / `systemctl status freelancer-bot-watch`).
- **Database errors**: run `poetry run alembic upgrade head` and `poetry run fln-manage doctor`; verify `DATABASE_URL` reachability/SSL.
- **Docker state lost after rebuild**: ensure the `watcher_state` and `bot_data` volumes are mounted and not removed with `down -v`.
