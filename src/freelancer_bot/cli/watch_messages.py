import json
import os
import signal
import time

from dotenv import load_dotenv

from freelancer_bot.bootstrap import FreelancerContext
from freelancer_bot.bot.notifications import WhatsAppNotifier
from freelancer_bot.bot.profile_context import build_profile_context
from freelancer_bot.config import Settings
from freelancer_bot.llm.auto_responder import AutoResponder
from freelancer_bot.logging_config import configure_logging, get_logger

logger = get_logger(__name__)


def load_state(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return {}


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def fetch_project(client, context):
    if not context or context.get("type") != "project":
        return {}
    project_id = context.get("id")
    if not project_id:
        return {}
    try:
        return client._request(
            "GET",
            f"projects/0.1/projects/{project_id}/",
            params={"full_description": "true", "job_details": "true"},
        ).get("result") or {}
    except Exception:
        return {}


def process_threads(client, user_id, responder, notifier, state, state_path):
    result = client.get_threads(limit=50)
    threads = result.get("threads") or []
    processed = 0
    for thread in threads:
        thread_id = thread.get("id")
        nested = thread.get("thread") or {}
        last_message = nested.get("message") or {}
        message_id = last_message.get("id")
        from_user = last_message.get("from_user")
        if not thread_id or message_id is None or from_user == user_id:
            continue
        if state.get(str(thread_id)) == message_id:
            continue
        messages = client.get_messages(thread_id, limit=20).get("messages") or []
        messages = sorted(messages, key=lambda m: m.get("time_created") or 0)
        project = fetch_project(client, nested.get("context") or {})
        outcome = responder.respond(messages, project)
        if outcome.get("decision") == "auto_reply":
            try:
                client.post_message(thread_id, outcome["reply"])
                logger.info(
                    "Auto-replied in thread %s: %s",
                    thread_id,
                    outcome["reply"][:200].replace("\n", " "),
                )
            except Exception as e:
                logger.error("Auto-reply failed for thread %s: %s", thread_id, e)
                continue
        else:
            project_title = (project or {}).get("title") or ""
            alert = (
                "Freelancer message requires review\n"
                f"Thread: {thread_id}\n"
                f"Project: {project_title}\n"
                f"Message: {outcome.get('client_message') or ''}\n"
                f"Reason: {outcome.get('reason') or 'triage'}"
            )
            notifier.send(alert)
            logger.info("Triaged thread %s: %s", thread_id, outcome.get("reason"))
        state[str(thread_id)] = message_id
        save_state(state_path, state)
        processed += 1
    return processed


def main():
    load_dotenv(".env")
    settings = Settings.from_env()
    configure_logging(settings.log_file, settings.log_level)

    def _stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    state_path = settings.message_state_file
    state = load_state(state_path)
    try:
        with FreelancerContext() as fln:
            profile_context = build_profile_context(
                fln.client, fln.user_id, settings.profile_pdf_path
            )
            responder = AutoResponder(profile_context, user_id=fln.user_id)
            notifier = WhatsAppNotifier(settings)
            logger.info(
                "Watching messages every %ss (auto-reply=%s, whatsapp=%s)",
                settings.message_poll_interval_seconds,
                settings.auto_reply_enabled,
                settings.whatsapp_provider or "log-only",
            )
            while True:
                try:
                    count = process_threads(
                        fln.client, fln.user_id, responder, notifier, state, state_path
                    )
                    if count:
                        logger.info("Processed %s new thread(s)", count)
                except Exception as e:
                    logger.error("Message watch cycle failed: %s", e)
                time.sleep(settings.message_poll_interval_seconds)
    except KeyboardInterrupt:
        logger.info("Stopping message watcher cleanly")


if __name__ == "__main__":
    main()
