"""github analysis tables"""
from alembic import op
from app.models.analysis import GithubProfile, RepoExtensionStat, Repository, UserAnalysis

revision = "a1c9d2e4f6b8"
down_revision = "eb271b4af149"
branch_labels = depends_on = None
TABLES = (GithubProfile, UserAnalysis, Repository, RepoExtensionStat)

def upgrade():
    for model in TABLES:
        model.__table__.create(op.get_bind(), checkfirst=True)

def downgrade():
    for model in reversed(TABLES):
        model.__table__.drop(op.get_bind(), checkfirst=True)
