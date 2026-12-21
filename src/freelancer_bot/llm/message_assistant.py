from datetime import datetime, timezone

from freelancer_bot.llm.proposal_action import ProposalAction


class MessageAssistant:
    def __init__(self, client, user_id, llm=None):
        self.client = client
        self.user_id = user_id
        self.llm = llm or ProposalAction()

    def inbox(self, limit=20, unread_only=False):
        result = self.client.get_threads(limit=limit, unread_only=unread_only)
        threads = result.get("threads") or []
        compact = []
        for thread in threads:
            nested = thread.get("thread") or {}
            last = nested.get("message") or {}
            compact.append(
                {
                    "id": thread.get("id"),
                    "is_read": thread.get("is_read"),
                    "unread": thread.get("message_unread_count"),
                    "message_count": thread.get("message_count"),
                    "folder": thread.get("folder"),
                    "last_message": (last.get("message") or "")[:300],
                    "last_from": last.get("from_user"),
                }
            )
        return compact

    def messages(self, thread_id, limit=20):
        result = self.client.get_messages(thread_id, limit=limit)
        return result.get("messages") or []

    def draft_reply(self, thread_id, limit=10, project_title=""):
        messages = self.messages(thread_id, limit=limit)
        lines = []
        for message in messages:
            sender = "Me" if int(message.get("from_user") or 0) == int(self.user_id) else "Client"
            text = str(message.get("message") or "").replace("\n", " ").strip()
            lines.append(f"{sender}: {text[:1000]}")
        return self.llm.draft_reply("\n".join(lines), project_title=project_title)

    def draft_follow_up(self, candidate):
        title = candidate.get("title") or "the project"
        age = candidate.get("age_hours")
        prompt = (
            f"Write a brief, polite follow-up message about my bid on '{title}' "
            f"sent {age} hours ago. Mention I remain interested and ask whether "
            "they need any clarification. Plain text only, no placeholders."
        )
        return self.llm.draft_reply(prompt, project_title=title)

    def follow_up_candidates(self, store, hours=24):
        now = datetime.now(timezone.utc)
        results = []
        for row in store.list_bids(limit=1000):
            if row.get("status") != "pending":
                continue
            created_raw = row.get("created_at")
            try:
                created = datetime.fromisoformat(str(created_raw).replace("Z", "+00:00"))
            except ValueError:
                continue
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            age_hours = (now - created).total_seconds() / 3600
            if age_hours >= hours:
                results.append(
                    {
                        "bid_id": row.get("bid_id"),
                        "project_id": row.get("project_id"),
                        "title": row.get("title"),
                        "url": row.get("project_url"),
                        "age_hours": round(age_hours, 1),
                    }
                )
        return results
