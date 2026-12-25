#!/usr/bin/env python3
"""Snapshot existing Freelancer threads into the watcher state file.

Run this once before starting fln-watch for the first time so existing
conversations are not treated as new messages.
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from freelancer_bot.bootstrap import FreelancerContext
from freelancer_bot.config import Settings


def main():
    load_dotenv(".env")
    settings = Settings.from_env()
    state_path = Path(settings.message_state_file)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    with FreelancerContext() as fln:
        result = fln.client.get_threads(limit=50) or {}
        threads = result.get("threads") or []
        state = {}
        for thread in threads:
            thread_id = thread.get("id")
            message = (thread.get("thread") or {}).get("message") or {}
            message_id = message.get("id")
            if thread_id is not None and message_id is not None:
                state[str(thread_id)] = message_id

    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"Seeded {len(state)} thread(s) into {state_path}")


if __name__ == "__main__":
    main()
