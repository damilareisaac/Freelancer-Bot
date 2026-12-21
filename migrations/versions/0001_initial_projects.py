"""Create project tracking tables

Revision ID: 0001_initial_projects
Revises:
Create Date: 2026-12-21
"""
from alembic import op

from freelancer_bot.storage.project_repository import Base

revision = "0001_initial_projects"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
