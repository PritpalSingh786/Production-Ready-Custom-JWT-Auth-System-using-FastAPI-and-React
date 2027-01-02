"""repo total and fork counts"""
from alembic import op
import sqlalchemy as sa

revision = "b2d4f6a8c0e1"
down_revision = "a1c9d2e4f6b8"
branch_labels = depends_on = None


def upgrade():
    # a fresh database already gets these columns from the previous revision
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("github_profiles")}
    for name in ("repo_total", "forks"):
        if name not in have:
            op.add_column("github_profiles", sa.Column(name, sa.Integer(), server_default="0", nullable=False))


def downgrade():
    for name in ("forks", "repo_total"):
        op.drop_column("github_profiles", name)
