from datetime import timedelta, timezone
import requests
import socketio
from app.celery_app import celery_worker
from app.config import settings
from app.database import SessionLocal
from app.logging_config import get_logger
from app.models.analysis import GithubProfile, RepoExtensionStat, Repository, UserAnalysis
from app.models.user import _utcnow
from app.services import analyzer, github_client as gh, github_oauth

log = get_logger("analysis", "celery.log")

def _iso(value):
    if value and not value.tzinfo:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat() if value else None

def notify(db, profile):
    """Send progress to every login user who follows this profile."""
    try:
        manager = socketio.RedisManager(settings.REDIS_URL, write_only=True)
        data = {"profile_id": str(profile.id), "login": profile.login, "status": profile.status,
                "done": profile.done, "total": profile.total, "failed": profile.failed,
                "repo_total": profile.repo_total, "forks": profile.forks, "resume_at": _iso(profile.resume_at)}
        for (user_id,) in db.query(UserAnalysis.user_id).filter_by(profile_id=profile.id):
            manager.emit("analysis_progress", data, room=f"analysis_{user_id}")
    except Exception:
        log.exception("socket notify failed")

def _set(db, profile, **values):
    for key, value in values.items():
        setattr(profile, key, value)
    profile.updated_at = _utcnow()
    db.commit()
    notify(db, profile)

@celery_worker.task(bind=True, max_retries=None, time_limit=3600, soft_time_limit=3500)
def scan_profile(self, profile_id: str, user_id: str = None):
    import uuid
    db = SessionLocal()
    profile = None
    try:
        gh.user_token.set(github_oauth.user_token(db, uuid.UUID(user_id)) if user_id else None)
        profile = db.get(GithubProfile, uuid.UUID(profile_id))
        if not profile:
            return
        found = gh.list_repos(profile.login)
        repos = [r for r in found if not r["fork"]]
        known = {r.github_repo_id: r for r in db.query(Repository).filter_by(profile_id=profile.id)}
        for gone in set(known) - {r["id"] for r in repos}:
            _drop_stats(db, known[gone].id)
            db.delete(known[gone])
        _set(db, profile, status="scanning", total=len(repos), repo_total=len(found), forks=len(found) - len(repos),
             done=0, failed=0, error=None, resume_at=None)
        for repo in repos:
            row = known.get(repo["id"])
            if not (row and row.pushed_at == repo["pushed_at"] and row.scanner_version == analyzer.SCANNER_VERSION):
                try:
                    stats = analyzer.extension_stats(
                        gh.list_files(profile.login, repo["name"], repo["default_branch"]))
                except (gh.GithubError, requests.RequestException) as error:
                    log.warning("repo %s/%s failed: %s", profile.login, repo["name"], error)
                    _set(db, profile, done=profile.done + 1, failed=profile.failed + 1)
                    continue
                if not row:
                    row = Repository(profile_id=profile.id, github_repo_id=repo["id"], name=repo["name"],
                                     scanner_version=analyzer.SCANNER_VERSION)
                    db.add(row)
                row.name, row.pushed_at = repo["name"], repo["pushed_at"]
                row.scanner_version = analyzer.SCANNER_VERSION
                db.flush()
                _drop_stats(db, row.id)
                db.add_all([RepoExtensionStat(repo_id=row.id, extension=e, file_count=c, size_bytes=s)
                            for e, (c, s) in stats.items()])
            _set(db, profile, done=profile.done + 1)
        _set(db, profile, status="completed", scanned_at=_utcnow())
        log.info("scan done %s repos=%s failed=%s", profile.login, profile.total, profile.failed)
    except gh.RateLimited as limit:
        db.rollback()
        log.warning("rate limited, retry in %ss", limit.wait)
        wait = min(limit.wait, 3500)
        _set(db, profile, status="waiting_rate_limit", error=None,
             resume_at=_utcnow() + timedelta(seconds=wait))
        raise self.retry(countdown=wait)
    except Exception as error:
        db.rollback()
        log.exception("scan failed")
        if profile:
            _set(db, profile, status="failed", error=str(error)[:255])
    finally:
        gh.user_token.set(None)
        db.close()

def _drop_stats(db, repo_id):
    db.query(RepoExtensionStat).filter_by(repo_id=repo_id).delete()
