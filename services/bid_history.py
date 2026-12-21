import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


class BidHistoryStore:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = (
            db_path or os.environ.get("BID_HISTORY_DB") or "bid_history.db"
        )
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _init_schema(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS bids (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bid_id INTEGER UNIQUE,
                    project_id INTEGER,
                    project_url TEXT,
                    title TEXT,
                    amount REAL,
                    period INTEGER,
                    milestone_percentage REAL,
                    proposal TEXT,
                    strategy TEXT,
                    variant TEXT,
                    competitor_stats TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(bids)").fetchall()
            }
            if "variant" not in columns:
                connection.execute("ALTER TABLE bids ADD COLUMN variant TEXT")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _derive_status(bid: dict) -> str:
        if bid.get("retracted"):
            return "retracted"
        award_status = str(bid.get("award_status") or "").lower()
        if award_status == "awarded":
            return "awarded"
        if award_status in {"rejected", "revoked", "canceled"}:
            return award_status
        if bid.get("shortlisted"):
            return "shortlisted"
        complete_status = str(bid.get("complete_status") or "").lower()
        if complete_status == "complete":
            return "completed"
        if complete_status == "incomplete":
            return "incomplete"
        return "pending"


    def record_bid(self, project, proposal, decision, analysis, bid, project_url="", variant=""):
        now = self._now()
        values = (
            bid.get("id"),
            project.get("id"),
            project_url,
            project.get("title") or "",
            decision.amount,
            decision.period,
            decision.milestone_percentage,
            proposal,
            decision.rationale,
            variant,
            json.dumps(analysis or {}),
            "pending",
            None,
            now,
            now,
        )
        sql = (
            "INSERT OR REPLACE INTO bids "
            "(bid_id, project_id, project_url, title, amount, period, "
            "milestone_percentage, proposal, strategy, variant, competitor_stats, "
            "status, error, created_at, updated_at) "
            "VALUES (:bid_id, :project_id, :project_url, :title, :amount, "
            ":period, :milestone, :proposal, :strategy, :variant, :stats, :status, "
            ":error, :created, :updated)"
        )
        params = {
            "bid_id": values[0], "project_id": values[1],
            "project_url": values[2], "title": values[3],
            "amount": values[4], "period": values[5],
            "milestone": values[6], "proposal": values[7],
            "strategy": values[8], "variant": values[9],
            "stats": values[10], "status": values[11], "error": values[12],
            "created": values[13], "updated": values[14],
        }
        with self._connection() as connection:
            connection.execute(sql, params)

    def record_failed_attempt(self, project, error_text, decision, analysis=None, project_url="", variant=""):
        now = self._now()
        sql = (
            "INSERT INTO bids "
            "(project_id, project_url, title, amount, period, "
            "milestone_percentage, proposal, strategy, variant, competitor_stats, "
            "status, error, created_at, updated_at) "
            "VALUES (:project_id, :project_url, :title, :amount, :period, "
            ":milestone, :proposal, :strategy, :variant, :stats, :status, :error, "
            ":created, :updated)"
        )
        params = {
            "project_id": project.get("id"),
            "project_url": project_url,
            "title": project.get("title") or "",
            "amount": getattr(decision, "amount", None),
            "period": getattr(decision, "period", None),
            "milestone": getattr(decision, "milestone_percentage", None),
            "proposal": "",
            "strategy": getattr(decision, "rationale", ""),
            "variant": variant,
            "stats": json.dumps(analysis or {}),
            "status": "failed",
            "error": str(error_text)[:1000],
            "created": now,
            "updated": now,
        }
        with self._connection() as connection:
            connection.execute(sql, params)

    def record_dry_run(self, project, proposal, decision, analysis=None, project_url="", variant=""):
        now = self._now()
        sql = (
            "INSERT INTO bids "
            "(project_id, project_url, title, amount, period, "
            "milestone_percentage, proposal, strategy, variant, competitor_stats, "
            "status, error, created_at, updated_at) VALUES "
            "(:project_id, :url, :title, :amount, :period, :milestone, "
            ":proposal, :strategy, :variant, :stats, 'dry_run', NULL, "
            ":created, :updated)"
        )
        params = {
            "project_id": project.get("id"),
            "url": project_url,
            "title": project.get("title") or "",
            "amount": getattr(decision, "amount", None),
            "period": getattr(decision, "period", None),
            "milestone": getattr(decision, "milestone_percentage", None),
            "proposal": proposal,
            "strategy": getattr(decision, "rationale", ""),
            "variant": variant,
            "stats": json.dumps(analysis or {}),
            "created": now,
            "updated": now,
        }
        with self._connection() as connection:
            connection.execute(sql, params)

    def update_status(self, bid_id, status):
        now = self._now()
        with self._connection() as connection:
            connection.execute(
                "UPDATE bids SET status = :status, updated_at = :updated WHERE bid_id = :bid_id",
                {"status": status, "updated": now, "bid_id": bid_id},
            )

    def sync_outcomes(self, client, bidder_id):
        result = client.get_my_bids(bidder_id, limit=100)
        bids = result.get("bids") or []
        updated = 0
        now = self._now()
        with self._connection() as connection:
            for bid in bids:
                bid_id = bid.get("id")
                if bid_id is None:
                    continue
                status = self._derive_status(bid)
                cursor = connection.execute(
                    "UPDATE bids SET status = :status, updated_at = :updated WHERE bid_id = :bid_id",
                    {"status": status, "updated": now, "bid_id": bid_id},
                )
                if cursor.rowcount:
                    updated += cursor.rowcount
                    continue
                sql = (
                    "INSERT OR IGNORE INTO bids "
                    "(bid_id, project_id, project_url, title, amount, period, "
                    "milestone_percentage, proposal, strategy, variant, competitor_stats, "
                    "status, error, created_at, updated_at) VALUES "
                    "(:bid_id, :project_id, :url, :title, :amount, :period, "
                    ":milestone, :proposal, :strategy, :variant, :stats, :status, :error, "
                    ":created, :updated)"
                )
                params = {
                    "bid_id": bid_id, "project_id": bid.get("project_id"),
                    "url": bid.get("project_url") or "",
                    "title": bid.get("title") or "",
                    "amount": bid.get("amount"), "period": bid.get("period"),
                    "milestone": bid.get("milestone_percentage"),
                    "proposal": bid.get("description") or "",
                    "strategy": "synced", "variant": None, "stats": "{}",
                    "status": status, "error": None,
                    "created": now, "updated": now,
                }
                connection.execute(sql, params)
        return updated

    def list_dry_runs(self, limit=50):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM bids WHERE status = 'dry_run' ORDER BY id DESC LIMIT :limit",
                {"limit": limit},
            ).fetchall()
        return [dict(row) for row in rows]

    def list_bids(self, limit=100):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM bids ORDER BY id DESC LIMIT :limit",
                {"limit": limit},
            ).fetchall()
        return [dict(row) for row in rows]

    def analytics(self):
        rows = self.list_bids(limit=10000)
        total = len(rows)
        counts = {}
        for row in rows:
            status = row.get("status") or "unknown"
            counts[status] = counts.get(status, 0) + 1
        priced = [row for row in rows if row.get("amount")]
        avg_amount = (
            round(sum(float(row["amount"]) for row in priced) / len(priced), 2)
            if priced else None
        )
        decided = counts.get("awarded", 0) + counts.get("rejected", 0)
        win_rate = (
            round(counts.get("awarded", 0) / decided, 3) if decided else None
        )
        variants = {}
        for row in rows:
            variant = row.get("variant") or "unknown"
            entry = variants.setdefault(variant, {"total": 0, "status_counts": {}})
            entry["total"] += 1
            status = row.get("status") or "unknown"
            entry["status_counts"][status] = entry["status_counts"].get(status, 0) + 1
        for entry in variants.values():
            sc = entry["status_counts"]
            decided_v = sc.get("awarded", 0) + sc.get("rejected", 0)
            entry["win_rate"] = (
                round(sc.get("awarded", 0) / decided_v, 3) if decided_v else None
            )
        return {
            "total": total,
            "status_counts": counts,
            "average_amount": avg_amount,
            "win_rate": win_rate,
            "by_variant": variants,
        }
