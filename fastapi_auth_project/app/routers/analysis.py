from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.auth.jwt_auth import AuthContext, get_current_auth
from app.config import settings
from app.database import get_db
from app.logging_config import get_logger
from app.models.analysis import GithubConnection, GithubProfile, RepoExtensionStat, Repository, UserAnalysis
from app.redis_client import redis_client
from app.services import analyzer
from app.services.github_client import USERNAME_RE
from app.tasks.analysis_tasks import _iso, scan_profile

router = APIRouter()
log = get_logger("api", "app.log")
ACTIVE = ("queued", "scanning", "waiting_rate_limit")

class AnalysisIn(BaseModel):
    username: str = Field(max_length=39)

def _out(a, p):
    return {"id": str(a.id), "profile_id": str(p.id), "login": p.login, "status": p.status,
            "done": p.done, "total": p.total, "failed": p.failed, "error": p.error,
            "repo_total": p.repo_total, "forks": p.forks,
            "resume_at": _iso(p.resume_at) if p.status == "waiting_rate_limit" else None}

def _mine(db, auth):
    return (db.query(UserAnalysis, GithubProfile)
            .join(GithubProfile, GithubProfile.id == UserAnalysis.profile_id)
            .filter(UserAnalysis.user_id == auth.user.id))

def _one(db, auth, analysis_id):
    found = _mine(db, auth).filter(UserAnalysis.id == analysis_id).first()
    if not found:
        raise HTTPException(404, "Analysis not found")
    return found

def _rows(db, *filters):
    q = (db.query(GithubProfile.login, RepoExtensionStat.extension,
                  RepoExtensionStat.file_count, RepoExtensionStat.size_bytes)
         .join(Repository, Repository.profile_id == GithubProfile.id)
         .join(RepoExtensionStat, RepoExtensionStat.repo_id == Repository.id))
    return [tuple(r) for r in q.filter(*filters)]

def _quota(db, user_id):
    now = datetime.now(timezone.utc)
    connected = db.query(GithubConnection).filter_by(user_id=user_id).first() is not None
    limit = settings.DAILY_SCAN_LIMIT_CONNECTED if connected else settings.DAILY_SCAN_LIMIT
    reset = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return f"scan_quota:{user_id}:{now:%Y%m%d}", limit, reset

def _needs_scan(p):
    age = datetime.now(timezone.utc) - p.updated_at.replace(tzinfo=p.updated_at.tzinfo or timezone.utc)
    if p.status in ACTIVE:
        return age > timedelta(hours=2)  # stuck job
    if p.status == "completed" and not p.repo_total:  # scanned before counts existed
        return True
    return p.status == "failed" or age > timedelta(minutes=settings.SCAN_CACHE_MINUTES)

@router.post("", status_code=202)
def create(body: AnalysisIn, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    login = body.username.strip().lower()
    if not USERNAME_RE.match(login):
        raise HTTPException(422, "Invalid GitHub username")
    profile = db.query(GithubProfile).filter_by(login=login).with_for_update().first()
    scan = profile is None or _needs_scan(profile)
    if scan:
        running = _mine(db, auth).filter(GithubProfile.status.in_(ACTIVE)).count()
        if running >= settings.MAX_ACTIVE_SCANS:
            raise HTTPException(429, "Wait for your running scans to finish")
        key, limit, _ = _quota(db, auth.user.id)
        used = redis_client.incr(key)
        redis_client.expire(key, 86400)
        if used > limit:
            raise HTTPException(429, "Daily scan limit reached")
    try:
        if profile is None:
            profile = GithubProfile(login=login)
            db.add(profile)
            db.flush()
        elif scan:
            profile.status, profile.done, profile.error = "queued", 0, None
        mine = db.query(UserAnalysis).filter_by(user_id=auth.user.id, profile_id=profile.id).first()
        if not mine:
            mine = UserAnalysis(user_id=auth.user.id, profile_id=profile.id)
            db.add(mine)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Same request already in progress, try again")
    if scan:
        try:
            scan_profile.delay(str(profile.id), str(auth.user.id))
        except Exception:
            log.exception("queue unavailable")
            profile.status, profile.error = "failed", "Queue unavailable"
            db.commit()
            raise HTTPException(503, "Queue unavailable")
    log.info("analysis user=%s login=%s new_scan=%s", auth.user.id, login, scan)
    return _out(mine, profile)

@router.get("")
def history(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    return [_out(a, p) for a, p in _mine(db, auth).order_by(UserAnalysis.created_at.desc())]

@router.get("/global")
def overall(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    return analyzer.global_report(_rows(db, GithubProfile.scanned_at.isnot(None)))

@router.get("/limits")
def limits(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    key, limit, reset = _quota(db, auth.user.id)
    used = min(int(redis_client.get(key) or 0), limit)
    return {"used": used, "limit": limit, "remaining": limit - used, "resets_at": reset.isoformat()}

@router.get("/compare")
def compare(a: UUID, b: UUID, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    out = []
    for analysis_id in (a, b):
        _, p = _one(db, auth, analysis_id)
        out.append({"login": p.login, "own_repos": p.total,
                    **analyzer.profile_report(_rows(db, GithubProfile.id == p.id))})
    return out

@router.get("/{analysis_id}")
def detail(analysis_id: UUID, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    a, p = _one(db, auth, analysis_id)
    ids = [x.profile_id for x, _ in _mine(db, auth)]
    return {**_out(a, p),
            "report": analyzer.profile_report(_rows(db, GithubProfile.id == p.id)),
            "similar": analyzer.similar(_rows(db, GithubProfile.id.in_(ids)), p.login)}

@router.delete("/{analysis_id}", status_code=204)
def remove(analysis_id: UUID, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    a, _ = _one(db, auth, analysis_id)
    db.delete(a)
    db.commit()
