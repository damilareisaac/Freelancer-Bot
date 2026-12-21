"""Create bid history table

Revision ID: 0002_bid_history
Revises: 0001_initial_projects
Create Date: 2026-12-21
"""
from alembic import op

from freelancer_bot.storage.project_repository import BidRecord

revision = "0002_bid_history"
down_revision = "0001_initial_projects"
branch_labels = None
depends_on = None


def upgrade():
    BidRecord.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade():
    BidRecord.__table__.drop(bind=op.get_bind(), checkfirst=True)
