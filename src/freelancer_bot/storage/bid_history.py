import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from freelancer_bot.config import Settings
from freelancer_bot.storage.project_repository import Base, BidRecord


class BidHistoryStore:
    def __init__(self, db_path=None, database_url=None):
        if db_path is not None:
            self.use_sqlalchemy = False
            self.db_path = db_path
        else:
            settings = Settings.from_env()
            url = database_url if database_url is not None else settings.database_url
            if url:
                self.use_sqlalchemy = True
                self.engine = create_engine(url, pool_pre_ping=True)
                self.Session = sessionmaker(bind=self.engine)
                Base.metadata.create_all(self.engine)
            else:
                self.use_sqlalchemy = False
                self.db_path = settings.bid_history_db
        if not self.use_sqlalchemy:
            self._init_sqlite()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _iso_now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _derive_status(bid):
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

    def _connect(self):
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

    def _init_sqlite(self):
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
    def _record_to_dict(record):
        return {
            "id": record.id,
            "bid_id": record.bid_id,
            "project_id": record.project_id,
            "project_url": record.project_url,
            "title": record.title,
            "amount": record.amount,
            "period": record.period,
            "milestone_percentage": record.milestone_percentage,
            "proposal": record.proposal,
            "strategy": record.strategy,
            "variant": record.variant,
            "competitor_stats": record.competitor_stats,
            "status": record.status,
            "error": record.error,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "updated_at": record.updated_at.isoformat() if record.updated_at else None,
        }

    def record_bid(self, project, proposal, decision, analysis, bid, project_url="", variant=""):
        if self.use_sqlalchemy:
            now = self._now()
            with self.Session() as session:
                record = None
                if bid.get("id") is not None:
                    record = session.scalar(
                        select(BidRecord).where(BidRecord.bid_id == bid.get("id"))
                    )
                if record is None:
                    record = BidRecord(bid_id=bid.get("id"), created_at=now)
                    session.add(record)
                record.project_id = project.get("id")
                record.project_url = project_url
                record.title = project.get("title") or ""
                record.amount = decision.amount
                record.period = decision.period
                record.milestone_percentage = decision.milestone_percentage
                record.proposal = proposal
                record.strategy = decision.rationale
                record.variant = variant
                record.competitor_stats = analysis or {}
                record.status = "pending"
                record.error = None
                record.updated_at = now
                session.commit()
            return
        now = self._iso_now()
        values = (
            bid.get("id"), project.get("id"), project_url,
            project.get("title") or "", decision.amount, decision.period,
            decision.milestone_percentage, proposal, decision.rationale,
            variant, json.dumps(analysis or {}), "pending", None, now, now,
        )
        sql = (
            "INSERT OR REPLACE INTO bids "
            "(bid_id, project_id, project_url, title, amount, period, "
            "milestone_percentage, proposal, strategy, variant, competitor_stats, "
            "status, error, created_at, updated_at) VALUES "
            "(:bid_id, :project_id, :url, :title, :amount, :period, "
            ":milestone, :proposal, :strategy, :variant, :stats, :status, "
            ":error, :created, :updated)"
        )
        params = dict(zip(
            ["bid_id", "project_id", "url", "title", "amount", "period",
             "milestone", "proposal", "strategy", "variant", "stats", "status",
             "error", "created", "updated"],
            values,
        ))
        with self._connection() as connection:
            connection.execute(sql, params)

    def record_failed_attempt(self, project, error_text, decision, analysis=None, project_url="", variant=""):
        if self.use_sqlalchemy:
            now = self._now()
            with self.Session() as session:
                session.add(BidRecord(
                    project_id=project.get("id"), project_url=project_url,
                    title=project.get("title") or "",
                    amount=getattr(decision, "amount", None),
                    period=getattr(decision, "period", None),
                    milestone_percentage=getattr(decision, "milestone_percentage", None),
                    proposal="", strategy=getattr(decision, "rationale", ""),
                    variant=variant, competitor_stats=analysis or {},
                    status="failed", error=str(error_text)[:2000],
                    created_at=now, updated_at=now,
                ))
                session.commit()
            return
        now = self._iso_now()
        sql = (
            "INSERT INTO bids "
            "(project_id, project_url, title, amount, period, "
            "milestone_percentage, proposal, strategy, variant, competitor_stats, "
            "status, error, created_at, updated_at) VALUES "
            "(:project_id, :url, :title, :amount, :period, :milestone, "
            ":proposal, :strategy, :variant, :stats, 'failed', :error, "
            ":created, :updated)"
        )
        params = {
            "project_id": project.get("id"), "url": project_url,
            "title": project.get("title") or "",
            "amount": getattr(decision, "amount", None),
            "period": getattr(decision, "period", None),
            "milestone": getattr(decision, "milestone_percentage", None),
            "proposal": "", "strategy": getattr(decision, "rationale", ""),
            "variant": variant, "stats": json.dumps(analysis or {}),
            "error": str(error_text)[:2000], "created": now, "updated": now,
        }
        with self._connection() as connection:
            connection.execute(sql, params)

    def record_dry_run(self, project, proposal, decision, analysis=None, project_url="", variant=""):
        if self.use_sqlalchemy:
            now = self._now()
            with self.Session() as session:
                session.add(BidRecord(
                    project_id=project.get("id"), project_url=project_url,
                    title=project.get("title") or "",
                    amount=getattr(decision, "amount", None),
                    period=getattr(decision, "period", None),
                    milestone_percentage=getattr(decision, "milestone_percentage", None),
                    proposal=proposal, strategy=getattr(decision, "rationale", ""),
                    variant=variant, competitor_stats=analysis or {},
                    status="dry_run", error=None, created_at=now, updated_at=now,
                ))
                session.commit()
            return
        now = self._iso_now()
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
            "project_id": project.get("id"), "url": project_url,
            "title": project.get("title") or "",
            "amount": getattr(decision, "amount", None),
            "period": getattr(decision, "period", None),
            "milestone": getattr(decision, "milestone_percentage", None),
            "proposal": proposal, "strategy": getattr(decision, "rationale", ""),
            "variant": variant, "stats": json.dumps(analysis or {}),
            "created": now, "updated": now,
        }
        with self._connection() as connection:
            connection.execute(sql, params)

    def update_status(self, bid_id, status):
        if self.use_sqlalchemy:
            with self.Session() as session:
                record = session.scalar(
                    select(BidRecord).where(BidRecord.bid_id == bid_id)
                )
                if record:
                    record.status = status
                    record.updated_at = self._now()
                    session.commit()
            return
        now = self._iso_now()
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
        if self.use_sqlalchemy:
            with self.Session() as session:
                for bid in bids:
                    bid_id = bid.get("id")
                    if bid_id is None:
                        continue
                    status = self._derive_status(bid)
                    record = session.scalar(
                        select(BidRecord).where(BidRecord.bid_id == bid_id)
                    )
                    if record:
                        record.status = status
                        record.updated_at = now
                        updated += 1
                        continue
                    session.add(BidRecord(
                        bid_id=bid_id, project_id=bid.get("project_id"),
                        project_url=bid.get("project_url") or "",
                        title=bid.get("title") or "",
                        amount=bid.get("amount"), period=bid.get("period"),
                        milestone_percentage=bid.get("milestone_percentage"),
                        proposal=bid.get("description") or "",
                        strategy="synced", variant=None, competitor_stats={},
                        status=status, error=None, created_at=now, updated_at=now,
                    ))
                session.commit()
            return updated

        with self._connection() as connection:
            for bid in bids:
                bid_id = bid.get("id")
                if bid_id is None:
                    continue
                status = self._derive_status(bid)
                cursor = connection.execute(
                    "UPDATE bids SET status = :status, updated_at = :updated WHERE bid_id = :bid_id",
                    {"status": status, "updated": now.isoformat(), "bid_id": bid_id},
                )
                if cursor.rowcount:
                    updated += cursor.rowcount
                    continue
                connection.execute(
                    "INSERT OR IGNORE INTO bids "
                    "(bid_id, project_id, project_url, title, amount, period, "
                    "milestone_percentage, proposal, strategy, variant, competitor_stats, "
                    "status, error, created_at, updated_at) VALUES "
                    "(:bid_id, :project_id, :url, :title, :amount, :period, :milestone, "
                    ":proposal, :strategy, :variant, :stats, :status, :error, :created, :updated)",
                    {
                        "bid_id": bid_id, "project_id": bid.get("project_id"),
                        "url": bid.get("project_url") or "", "title": bid.get("title") or "",
                        "amount": bid.get("amount"), "period": bid.get("period"),
                        "milestone": bid.get("milestone_percentage"),
                        "proposal": bid.get("description") or "", "strategy": "synced",
                        "variant": None, "stats": "{}", "status": status,
                        "error": None, "created": now.isoformat(), "updated": now.isoformat(),
                    },
                )
        return updated

    def list_bids(self, limit=100):
        if self.use_sqlalchemy:
            with self.Session() as session:
                rows = session.execute(
                    select(BidRecord).order_by(BidRecord.id.desc()).limit(limit)
                ).scalars().all()
                return [self._record_to_dict(row) for row in rows]
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM bids ORDER BY id DESC LIMIT :limit",
                {"limit": limit},
            ).fetchall()
        return [dict(row) for row in rows]

    def list_dry_runs(self, limit=50):
        if self.use_sqlalchemy:
            with self.Session() as session:
                rows = session.execute(
                    select(BidRecord)
                    .where(BidRecord.status == "dry_run")
                    .order_by(BidRecord.id.desc()).limit(limit)
                ).scalars().all()
                return [self._record_to_dict(row) for row in rows]
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM bids WHERE status = 'dry_run' ORDER BY id DESC LIMIT :limit",
                {"limit": limit},
            ).fetchall()
        return [dict(row) for row in rows]

    def import_rows(self, rows):
        if not self.use_sqlalchemy:
            raise RuntimeError("import_rows requires the SQLAlchemy/Postgres backend")
        imported = 0
        with self.Session() as session:
            existing_bid_ids = {
                bid_id for (bid_id,) in session.execute(
                    select(BidRecord.bid_id).where(BidRecord.bid_id.is_not(None))
                ).all()
            }
            for row in rows:
                bid_id = row.get("bid_id")
                if bid_id is not None and bid_id in existing_bid_ids:
                    continue
                def parse_time(value):
                    if not value:
                        return self._now()
                    if isinstance(value, datetime):
                        return value
                    try:
                        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                    except ValueError:
                        return self._now()
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    return parsed
                stats = row.get("competitor_stats")
                if isinstance(stats, str):
                    try:
                        stats = json.loads(stats)
                    except ValueError:
                        stats = {}
                session.add(BidRecord(
                    bid_id=bid_id,
                    project_id=row.get("project_id"),
                    project_url=row.get("project_url") or "",
                    title=row.get("title") or "",
                    amount=row.get("amount"),
                    period=row.get("period"),
                    milestone_percentage=row.get("milestone_percentage"),
                    proposal=row.get("proposal") or "",
                    strategy=row.get("strategy") or "",
                    variant=row.get("variant"),
                    competitor_stats=stats or {},
                    status=row.get("status") or "pending",
                    error=row.get("error"),
                    created_at=parse_time(row.get("created_at")),
                    updated_at=parse_time(row.get("updated_at")),
                ))
                imported += 1
                if bid_id is not None:
                    existing_bid_ids.add(bid_id)
            session.commit()
        return imported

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
        win_rate = round(counts.get("awarded", 0) / decided, 3) if decided else None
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
