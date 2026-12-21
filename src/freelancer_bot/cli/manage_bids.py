import argparse
import json

from dotenv import load_dotenv

from freelancer_bot.bootstrap import FreelancerContext
from freelancer_bot.storage.bid_history import BidHistoryStore
from freelancer_bot.storage.bid_manager import BidManager
from freelancer_bot.analysis.competitor import analyze_bids, format_analysis_for_prompt
from freelancer_bot.storage.project_repository import ProjectRepository
from freelancer_bot.llm.message_assistant import MessageAssistant
from freelancer_bot.bot.profile_audit import audit_profile


def build_parser():
    parser = argparse.ArgumentParser(description="Manage Freelancer bids and messages")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sync", help="Sync bid outcomes from Freelancer")
    p_list = sub.add_parser("list", help="List your bids from the API")
    p_list.add_argument("--limit", type=int, default=20)

    p_threads = sub.add_parser("threads", help="List message threads")
    p_threads.add_argument("--limit", type=int, default=20)
    p_threads.add_argument("--unread", action="store_true")

    p_messages = sub.add_parser("messages", help="Read messages in a thread")
    p_messages.add_argument("thread_id", type=int)
    p_messages.add_argument("--limit", type=int, default=20)

    p_update = sub.add_parser("update", help="Update an existing bid")
    p_update.add_argument("bid_id", type=int)
    p_update.add_argument("--amount", type=float)
    p_update.add_argument("--period", type=int)
    p_update.add_argument("--milestone", type=float)
    p_update.add_argument("--description")

    p_retract = sub.add_parser("retract", help="Retract a bid")
    p_retract.add_argument("bid_id", type=int)

    p_comp = sub.add_parser("competitors", help="Analyze bids on a project")
    p_comp.add_argument("project_id", type=int)

    p_hist = sub.add_parser("history", help="Show locally stored bid history")
    p_hist.add_argument("--limit", type=int, default=20)

    sub.add_parser("analytics", help="Show learning-loop analytics")

    p_user = sub.add_parser("user", help="Show a user profile")
    p_user.add_argument("user_id", type=int)

    p_tracked = sub.add_parser("tracked", help="List tracked projects from Postgres")
    p_tracked.add_argument("--limit", type=int, default=50)
    sub.add_parser("tracked-summary", help="Summarize tracked projects")

    p_dry = sub.add_parser("dry-runs", help="Show stored dry-run proposals")
    p_dry.add_argument("--limit", type=int, default=20)

    p_inbox = sub.add_parser("inbox", help="Show message threads")
    p_inbox.add_argument("--limit", type=int, default=20)
    p_inbox.add_argument("--unread", action="store_true")

    p_draft = sub.add_parser("draft-reply", help="Draft a reply to a thread")
    p_draft.add_argument("thread_id", type=int)
    p_draft.add_argument("--limit", type=int, default=10)

    p_follow = sub.add_parser("follow-ups", help="Show bids due for follow-up")
    p_follow.add_argument("--hours", type=int, default=24)

    sub.add_parser("profile-audit", help="Audit profile completeness and positioning")
    return parser


def main():
    load_dotenv(".env")
    args = build_parser().parse_args()
    with FreelancerContext() as fln:
        store = BidHistoryStore()
        manager = BidManager(fln.client, fln.user_id, store)
        if args.command == "sync":
            print("updated:", manager.sync())
        elif args.command == "list":
            bids = manager.my_bids(limit=args.limit)
            print(json.dumps(bids, indent=2, default=str))
        elif args.command == "threads":
            threads = manager.threads(limit=args.limit, unread_only=args.unread)
            compact = [
                {
                    "id": t.get("id"),
                    "is_read": t.get("is_read"),
                    "message_count": t.get("message_count"),
                    "unread": t.get("message_unread_count"),
                }
                for t in threads
            ]
            print(json.dumps(compact, indent=2, default=str))
        elif args.command == "messages":
            messages = manager.messages(args.thread_id, limit=args.limit)
            compact = [
                {
                    "id": m.get("id"),
                    "from_user": m.get("from_user"),
                    "time_created": m.get("time_created"),
                    "message": m.get("message"),
                }
                for m in messages
            ]
            print(json.dumps(compact, indent=2, default=str))
        elif args.command == "update":
            fields = {}
            if args.amount is not None:
                fields["amount"] = args.amount
            if args.period is not None:
                fields["period"] = args.period
            if args.milestone is not None:
                fields["milestone_percentage"] = args.milestone
            if args.description is not None:
                fields["description"] = args.description
            print(json.dumps(manager.update_bid(args.bid_id, **fields), indent=2, default=str))
        elif args.command == "retract":
            print(json.dumps(manager.retract_bid(args.bid_id), indent=2, default=str))
        elif args.command == "competitors":
            result = fln.client.get_project_bids(args.project_id, limit=100, full_description=True)
            analysis = analyze_bids(result.get("bids") or [], fln.user_id)
            print(json.dumps(analysis, indent=2, default=str))
            print()
            print(format_analysis_for_prompt(analysis))
        elif args.command == "history":
            print(json.dumps(store.list_bids(args.limit), indent=2, default=str))
        elif args.command == "analytics":
            print(json.dumps(store.analytics(), indent=2, default=str))
        elif args.command == "user":
            print(json.dumps(manager.user_profile(args.user_id), indent=2, default=str))
        elif args.command == "dry-runs":
            print(json.dumps(store.list_dry_runs(args.limit), indent=2, default=str))
        elif args.command == "inbox":
            assistant = MessageAssistant(fln.client, fln.user_id)
            print(json.dumps(assistant.inbox(args.limit, args.unread), indent=2, default=str))
        elif args.command == "draft-reply":
            assistant = MessageAssistant(fln.client, fln.user_id)
            print(assistant.draft_reply(args.thread_id, args.limit))
        elif args.command == "follow-ups":
            assistant = MessageAssistant(fln.client, fln.user_id)
            print(json.dumps(assistant.follow_up_candidates(store, args.hours), indent=2, default=str))
        elif args.command == "profile-audit":
            print(json.dumps(audit_profile(fln.client, fln.user_id), indent=2, default=str))
        elif args.command in {"tracked", "tracked-summary"}:
            repo = ProjectRepository.from_env()
            if repo is None:
                print("DATABASE_URL is not set; project tracking is disabled")
            elif args.command == "tracked":
                print(json.dumps(repo.list_projects(args.limit), indent=2, default=str))
            else:
                print(json.dumps(repo.summary(), indent=2, default=str))


if __name__ == "__main__":
    main()
