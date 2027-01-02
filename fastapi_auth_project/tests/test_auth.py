import os
import re
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.database import Base, get_db
from app.limiter import limiter
from app.main import app
from app.redis_client import redis_client
from app.routers import github, users
from app.services import github_oauth
from app.models.analysis import GithubConnection

PASSWORD = "Str0ng!Passw0rd"


# The auth code needs PostgreSQL. Tables live in a temporary schema that is dropped afterwards.
URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set TEST_DATABASE_URL to run auth tests")


@pytest.fixture
def ctx(monkeypatch):
    schema = f"test_{uuid.uuid4().hex}"
    admin = create_engine(URL)
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(URL, connect_args={"options": f"-csearch_path={schema}"})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    mails = []
    monkeypatch.setattr(limiter, "enabled", False)
    for name in ("send_email_task", "send_forgot_password_email_task", "send_new_login_alert_task",
                 "send_password_changed_email_task", "logout_all_devices_task"):
        monkeypatch.setattr(getattr(users, name), "delay", lambda *a, **k: mails.append(a))
    app.dependency_overrides[get_db] = override
    redis_client.flushall()
    yield TestClient(app, base_url="https://testserver"), mails, Session
    app.dependency_overrides.clear()
    engine.dispose()
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    admin.dispose()


def register(client, mails, name="tester"):
    body = {"user_id": name, "email": f"{name}@example.com", "password": PASSWORD}
    assert client.post("/api/users/register/", json=body).status_code == 201
    link = re.search(r"/api/users/verify-email/\?\S+", str(mails[-1])).group().split("\\n")[0].rstrip("',)]")
    assert client.get(link).status_code == 200


def login(client, name="tester", password=PASSWORD):
    return client.post("/api/users/login/", json={"userId": name, "password": password, "platform": "web"})


def bearer(client, name="tester"):
    return {"Authorization": f"Bearer {login(client, name).json()['access']}"}


def test_unverified_user_cannot_login(ctx):
    client, _, _ = ctx
    client.post("/api/users/register/",
                json={"user_id": "newbie", "email": "n@example.com", "password": PASSWORD})
    assert login(client, "newbie").status_code >= 400


def test_duplicate_register_and_wrong_password(ctx):
    client, mails, _ = ctx
    register(client, mails)
    body = {"user_id": "tester", "email": "other@example.com", "password": PASSWORD}
    assert client.post("/api/users/register/", json=body).status_code == 400
    assert login(client, password="wrong-password").status_code >= 400


def test_login_access_refresh_logout(ctx):
    client, mails, _ = ctx
    register(client, mails)
    headers = bearer(client)
    assert client.get("/api/users/authenticated/", headers=headers).status_code == 200
    assert client.get("/api/users/authenticated/").status_code == 401
    assert client.post("/api/users/token/refresh/", json={"platform": "web"}).status_code >= 400  # no CSRF
    csrf = {"X-CSRF-Token": client.get("/api/users/csrf/").json()["csrf_token"]}
    refreshed = client.post("/api/users/token/refresh/", json={"platform": "web"}, headers=csrf)
    assert refreshed.status_code == 200
    headers = {"Authorization": f"Bearer {refreshed.json()['access']}"}
    out = client.post("/api/users/logout/", json={"platform": "web"}, headers={**headers, **csrf})
    assert out.status_code == 200
    assert client.post("/api/users/token/refresh/", json={"platform": "web"}, headers=csrf).status_code >= 400


def test_github_connect_is_bound_to_user(ctx, monkeypatch):
    client, mails, Session = ctx
    monkeypatch.setattr(github.settings, "GITHUB_CLIENT_ID", "cid")
    monkeypatch.setattr(github_oauth, "exchange", lambda code: ("gho_secret", "octo"))
    register(client, mails, "alice")
    register(client, mails, "mallory")
    alice, mallory = bearer(client, "alice"), bearer(client, "mallory")
    url = client.post("/api/github/connect", headers=alice).json()["url"]
    body = {"code": "c", "state": url.split("state=")[1].split("&")[0]}
    assert client.post("/api/github/complete", json=body, headers=mallory).status_code == 400
    assert client.post("/api/github/complete", json=body, headers=alice).json()["login"] == "octo"
    assert client.post("/api/github/complete", json=body, headers=alice).status_code == 400  # single use
    assert "gho_secret" not in Session().query(GithubConnection).one().token_encrypted
    assert client.get("/api/analyses/limits", headers=alice).json()["limit"] == 100
    assert client.delete("/api/github", headers=alice).status_code == 204
    assert client.get("/api/github", headers=alice).json()["login"] is None
