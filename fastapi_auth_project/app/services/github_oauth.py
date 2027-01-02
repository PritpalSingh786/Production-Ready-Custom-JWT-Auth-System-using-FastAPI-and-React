import base64
import hashlib
import requests
from cryptography.fernet import Fernet, InvalidToken
from app.config import settings
from app.models.analysis import GithubConnection


def _fernet():
    key = hashlib.sha256(("github-token:" + settings.SECRET_KEY).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(token):
    return _fernet().encrypt(token.encode()).decode()


def user_token(db, user_id):
    row = db.query(GithubConnection).filter_by(user_id=user_id).first()
    if not row:
        return None
    try:
        return _fernet().decrypt(row.token_encrypted.encode()).decode()
    except InvalidToken:  # SECRET_KEY changed: user must reconnect
        return None


def exchange(code):
    """code -> (access token, github login). No scope is requested: public data only."""
    r = requests.post("https://github.com/login/oauth/access_token", timeout=30,
                      headers={"Accept": "application/json"},
                      data={"client_id": settings.GITHUB_CLIENT_ID,
                            "client_secret": settings.GITHUB_CLIENT_SECRET, "code": code})
    token = r.json().get("access_token")
    if not token:
        raise ValueError("GitHub rejected the code")
    me = requests.get("https://api.github.com/user", timeout=30,
                      headers={"Authorization": f"Bearer {token}"})
    me.raise_for_status()
    return token, me.json()["login"]
