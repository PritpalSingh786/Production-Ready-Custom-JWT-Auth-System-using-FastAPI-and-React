from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
from app.models.user import _utcnow, _uuid

def _pk():
    return Column(UUID(as_uuid=True), primary_key=True, default=_uuid)

def _fk(target, **kw):
    return Column(UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True, **kw)

class GithubProfile(Base):
    __tablename__ = "github_profiles"
    id = _pk()
    login = Column(String(39), unique=True, nullable=False)  # lowercase
    status = Column(String(30), default="queued", nullable=False)
    total = Column(Integer, default=0, nullable=False)
    done = Column(Integer, default=0, nullable=False)
    failed = Column(Integer, default=0, nullable=False)
    error = Column(String(255))
    repo_total = Column(Integer, default=0, server_default="0", nullable=False)
    forks = Column(Integer, default=0, server_default="0", nullable=False)
    resume_at = Column(DateTime(timezone=True))
    scanned_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

class UserAnalysis(Base):
    __tablename__ = "user_analyses"
    __table_args__ = (UniqueConstraint("user_id", "profile_id", name="uq_user_profile"),)
    id = _pk()
    user_id = _fk("users.id")
    profile_id = _fk("github_profiles.id")
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("profile_id", "github_repo_id", name="uq_profile_repo"),)
    id = _pk()
    profile_id = _fk("github_profiles.id")
    github_repo_id = Column(BigInteger, nullable=False)
    name = Column(String(255), nullable=False)
    pushed_at = Column(String(30))
    scanner_version = Column(Integer, nullable=False)

class RepoExtensionStat(Base):
    __tablename__ = "repo_extension_stats"
    id = _pk()
    repo_id = _fk("repositories.id")
    extension = Column(String(100), nullable=False)
    file_count = Column(Integer, nullable=False)
    size_bytes = Column(BigInteger, nullable=False)

class GithubConnection(Base):
    __tablename__ = "github_connections"
    id = _pk()
    user_id = _fk("users.id", unique=True)
    login = Column(String(39), nullable=False)
    token_encrypted = Column(String(500), nullable=False)
