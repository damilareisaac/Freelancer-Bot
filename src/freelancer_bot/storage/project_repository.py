from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base, sessionmaker

from freelancer_bot.config import Settings

JSONType = JSON().with_variant(JSONB(), "postgresql")
BigIntPK = BigInteger().with_variant(Integer, "sqlite")
Base = declarative_base()


class SearchRun(Base):
    __tablename__ = "search_runs"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    job_ids = Column(JSONType)
    limit = Column(Integer)
    offset = Column(Integer)
    result_count = Column(Integer)


class TrackedProject(Base):
    __tablename__ = "projects"
    id = Column(BigIntPK, primary_key=True)
    title = Column(Text)
    seo_url = Column(Text)
    url = Column(Text)
    description = Column(Text)
    preview_description = Column(Text)
    project_type = Column(String(50))
    status = Column(String(50))
    frontend_project_status = Column(String(50))
    currency_code = Column(String(20))
    budget_min = Column(Float)
    budget_max = Column(Float)
    language = Column(String(20))
    time_submitted = Column(BigInteger)
    time_updated = Column(BigInteger)
    bid_count = Column(Integer)
    bid_avg = Column(Float)
    owner_id = Column(BigInteger, nullable=True)
    jobs = Column(JSONType)
    upgrades = Column(JSONType)
    raw = Column(JSONType)
    first_seen_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=False, index=True)
    times_seen = Column(Integer, nullable=False, default=1)
    last_search_run_id = Column(BigInteger, nullable=True)


class ProjectSnapshot(Base):
    __tablename__ = "project_snapshots"
    __table_args__ = (
        Index("ix_project_snapshots_project_captured", "project_id", "captured_at"),
    )
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    project_id = Column(BigInteger, ForeignKey("projects.id"), nullable=False)
    search_run_id = Column(BigInteger, ForeignKey("search_runs.id"), nullable=True)
    captured_at = Column(DateTime(timezone=True), nullable=False)
    bid_count = Column(Integer)
    bid_avg = Column(Float)
    budget_min = Column(Float)
    budget_max = Column(Float)
    status = Column(String(50))
    time_updated = Column(BigInteger)
    upgrades = Column(JSONType)


class BidRecord(Base):
    __tablename__ = "bid_history"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    bid_id = Column(BigInteger, unique=True, nullable=True)
    project_id = Column(BigInteger, nullable=True, index=True)
    project_url = Column(Text)
    title = Column(Text)
    amount = Column(Float)
    period = Column(Integer)
    milestone_percentage = Column(Float)
    proposal = Column(Text)
    strategy = Column(Text)
    variant = Column(String(50), nullable=True)
    competitor_stats = Column(JSONType)
    status = Column(String(50), nullable=False, default="pending", index=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class ProjectRepository:
    def __init__(self, database_url):
        self.engine = create_engine(database_url, pool_pre_ping=True)
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)

    @classmethod
    def from_env(cls):
        url = Settings.from_env().database_url
        if not url:
            return None
        return cls(url)

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _to_float(value):
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @classmethod
    def _extract_fields(cls, project):
        budget = project.get("budget") or {}
        currency = project.get("currency") or {}
        bid_stats = project.get("bid_stats") or {}
        seo_url = project.get("seo_url") or ""
        return {
            "id": int(project["id"]),
            "title": project.get("title"),
            "seo_url": seo_url,
            "url": f"https://www.freelancer.com/projects/{seo_url}",
            "description": project.get("description"),
            "preview_description": project.get("preview_description"),
            "project_type": project.get("type"),
            "status": project.get("status"),
            "frontend_project_status": project.get("frontend_project_status"),
            "currency_code": currency.get("code"),
            "budget_min": cls._to_float(budget.get("minimum")),
            "budget_max": cls._to_float(budget.get("maximum")),
            "language": project.get("language"),
            "time_submitted": project.get("time_submitted") or project.get("submitdate"),
            "time_updated": project.get("time_updated"),
            "bid_count": bid_stats.get("bid_count"),
            "bid_avg": cls._to_float(bid_stats.get("bid_avg")),
            "owner_id": project.get("owner_id"),
            "jobs": project.get("jobs") or [],
            "upgrades": project.get("upgrades") or {},
            "raw": project,
        }

    @staticmethod
    def _snapshot(project_id, search_run_id, now, fields):
        return ProjectSnapshot(
            project_id=project_id,
            search_run_id=search_run_id,
            captured_at=now,
            bid_count=fields.get("bid_count"),
            bid_avg=fields.get("bid_avg"),
            budget_min=fields.get("budget_min"),
            budget_max=fields.get("budget_max"),
            status=fields.get("status"),
            time_updated=fields.get("time_updated"),
            upgrades=fields.get("upgrades"),
        )

    @staticmethod
    def _has_changed(record, fields):
        for key in (
            "title",
            "status",
            "frontend_project_status",
            "description",
            "budget_min",
            "budget_max",
            "bid_count",
            "bid_avg",
            "time_updated",
            "upgrades",
        ):
            if getattr(record, key) != fields.get(key):
                return True
        return False

    def record_search(self, projects, job_ids=None, limit=None, offset=None):
        now = self._now()
        projects = list(projects or [])
        fields_list = [
            self._extract_fields(project)
            for project in projects
            if project.get("id") is not None
        ]
        ids = [fields["id"] for fields in fields_list]
        created = 0
        changed = 0
        with self.Session() as session:
            run = SearchRun(
                started_at=now,
                job_ids=sorted({int(j) for j in (job_ids or [])}),
                limit=limit,
                offset=offset,
                result_count=len(projects),
            )
            session.add(run)
            session.flush()
            existing = {}
            if ids:
                rows = session.execute(
                    select(TrackedProject).where(TrackedProject.id.in_(ids))
                ).scalars().all()
                existing = {row.id: row for row in rows}
            new_records = []
            snapshots = []
            for fields in fields_list:
                record = existing.get(fields["id"])
                if record is None:
                    record = TrackedProject(
                        **fields,
                        first_seen_at=now,
                        last_seen_at=now,
                        times_seen=1,
                        last_search_run_id=run.id,
                    )
                    new_records.append(record)
                    snapshots.append(
                        self._snapshot(fields["id"], run.id, now, fields)
                    )
                    created += 1
                    continue
                is_changed = self._has_changed(record, fields)
                for key, value in fields.items():
                    setattr(record, key, value)
                record.last_seen_at = now
                record.times_seen = int(record.times_seen or 0) + 1
                record.last_search_run_id = run.id
                if is_changed:
                    snapshots.append(
                        self._snapshot(fields["id"], run.id, now, fields)
                    )
                    changed += 1
            if new_records:
                session.add_all(new_records)
                session.flush()
            if snapshots:
                session.add_all(snapshots)
            session.commit()
            return {
                "search_run_id": run.id,
                "total": len(projects),
                "new": created,
                "changed": changed,
            }

    def list_projects(self, limit=100):
        with self.Session() as session:
            rows = session.execute(
                select(TrackedProject)
                .order_by(TrackedProject.last_seen_at.desc())
                .limit(limit)
            ).scalars().all()
            return [
                {
                    "id": row.id,
                    "title": row.title,
                    "url": row.url,
                    "budget_min": row.budget_min,
                    "budget_max": row.budget_max,
                    "currency": row.currency_code,
                    "bid_count": row.bid_count,
                    "status": row.status,
                    "first_seen_at": row.first_seen_at,
                    "last_seen_at": row.last_seen_at,
                    "times_seen": row.times_seen,
                }
                for row in rows
            ]

    def summary(self):
        with self.Session() as session:
            project_count = session.execute(
                select(func.count()).select_from(TrackedProject)
            ).scalar()
            snapshot_count = session.execute(
                select(func.count()).select_from(ProjectSnapshot)
            ).scalar()
            run_count = session.execute(
                select(func.count()).select_from(SearchRun)
            ).scalar()
        return {
            "projects": project_count,
            "snapshots": snapshot_count,
            "search_runs": run_count,
        }
