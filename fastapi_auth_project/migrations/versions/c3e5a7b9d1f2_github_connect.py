"""github connections and resume time"""
from alembic import op
import sqlalchemy as sa
from app.models.analysis import GithubConnection

revision = "c3e5a7b9d1f2"
down_revision = "b2d4f6a8c0e1"
branch_labels = depends_on = None


def upgrade():
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("github_profiles")}
    if "resume_at" not in have:
        op.add_column("github_profiles", sa.Column("resume_at", sa.DateTime(timezone=True)))
    GithubConnection.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    GithubConnection.__table__.drop(op.get_bind(), checkfirst=True)
    op.drop_column("github_profiles", "resume_at")
