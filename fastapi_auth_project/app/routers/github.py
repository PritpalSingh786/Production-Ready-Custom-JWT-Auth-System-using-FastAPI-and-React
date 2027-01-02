import secrets
from urllib.parse import urlencode
import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.auth.jwt_auth import AuthContext, get_current_auth
from app.config import settings
from app.database import get_db
from app.models.analysis import GithubConnection
from app.redis_client import redis_client
from app.services import github_oauth

router = APIRouter()


class CompleteIn(BaseModel):
    code: str
    state: str


@router.get("")
def status(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    row = db.query(GithubConnection).filter_by(user_id=auth.user.id).first()
    return {"enabled": bool(settings.GITHUB_CLIENT_ID), "login": row.login if row else None}


@router.post("/connect")
def connect(auth: AuthContext = Depends(get_current_auth)):
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(503, "GitHub connect is not configured")
    state = secrets.token_urlsafe(24)
    redis_client.setex(f"gh_state:{state}", 600, str(auth.user.id))
    query = urlencode({"client_id": settings.GITHUB_CLIENT_ID, "state": state,
                       "redirect_uri": f"{settings.DOMAIN_URL}/dashboard"})
    return {"url": f"https://github.com/login/oauth/authorize?{query}"}


# The browser returns to the dashboard, which posts code+state with the user's JWT,
# so a link made by someone else cannot attach a GitHub account to them.
@router.post("/complete")
def complete(body: CompleteIn, auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    key = f"gh_state:{body.state}"
    if redis_client.get(key) != str(auth.user.id):
        raise HTTPException(400, "Invalid or expired GitHub login, try again")
    redis_client.delete(key)
    try:
        token, login = github_oauth.exchange(body.code)
    except (ValueError, requests.RequestException):
        raise HTTPException(400, "GitHub login failed")
    row = db.query(GithubConnection).filter_by(user_id=auth.user.id).first()
    if not row:
        row = GithubConnection(user_id=auth.user.id)
        db.add(row)
    row.login, row.token_encrypted = login, github_oauth.encrypt(token)
    db.commit()
    return {"enabled": True, "login": login}


@router.delete("", status_code=204)
def disconnect(auth: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    db.query(GithubConnection).filter_by(user_id=auth.user.id).delete()
    db.commit()
