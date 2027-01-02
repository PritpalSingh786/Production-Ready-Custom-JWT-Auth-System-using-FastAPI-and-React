from types import SimpleNamespace
import uuid
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models.user import User
from app.models.analysis import GithubProfile, Repository
from app.routers import analysis as api
from app.services import analyzer, github_client as gh
from app.tasks import analysis_tasks as tasks

REPOS = [{"id": 1, "name": "a", "fork": False, "pushed_at": "t1", "default_branch": "main"},
         {"id": 2, "name": "copy", "fork": True, "pushed_at": "t1", "default_branch": "main"}]
FILES = [("app.py", 10), ("web/x.jsx", 30), ("node_modules/y.js", 999)]

class FakeRedis(dict):
    def incr(self, key):
        self[key] = self.get(key, 0) + 1
        return self[key]
    def expire(self, *_):
        pass

@pytest.fixture
def env(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    calls = []
    monkeypatch.setattr(tasks, "SessionLocal", Session)
    monkeypatch.setattr(tasks, "notify", lambda *a: None)
    monkeypatch.setattr(gh, "list_repos", lambda login: REPOS)
    monkeypatch.setattr(gh, "list_files", lambda *a: calls.append(a) or FILES)
    monkeypatch.setattr(api, "redis_client", FakeRedis())
    monkeypatch.setattr(api.scan_profile, "delay", lambda *a: None)
    db = Session()
    users = [User(user_id=n, email=f"{n}@x.com", hashed_password="x") for n in ("one", "two")]
    db.add_all(users)
    db.commit()
    return db, [SimpleNamespace(user=u) for u in users], calls

def start(db, auth, name="Octo"):
    return api.create(api.AnalysisIn(username=name), auth, db)

def test_vendor_files_are_ignored():
    assert analyzer.extension_stats(FILES) == {".py": [1, 10], ".jsx": [1, 30]}

def test_scan_report_and_no_rescan(env):
    db, (one, _), calls = env
    out = start(db, one)
    tasks.scan_profile.run(out["profile_id"])
    tasks.scan_profile.run(out["profile_id"])
    db.expire_all()
    assert len(calls) == 1  # fork skipped, unchanged repo not rescanned
    detail = api.detail(uuid.UUID(out["id"]), one, db)
    assert detail["status"] == "completed"
    assert (detail["repo_total"], detail["forks"], detail["total"], detail["failed"]) == (2, 1, 1, 0)
    assert detail["report"]["languages"] == {"JavaScript": 50.0, "Python": 50.0}
    assert api.overall(one, db)["profiles"] == 1

def test_users_are_separate_but_data_is_shared(env):
    db, (one, two), _ = env
    a = start(db, one)
    with pytest.raises(HTTPException) as e:
        api.detail(uuid.UUID(a["id"]), two, db)
    assert e.value.status_code == 404
    b = start(db, two, "octo")
    assert a["profile_id"] == b["profile_id"] and a["id"] != b["id"]
    api.remove(uuid.UUID(b["id"]), two, db)
    assert db.query(GithubProfile).count() == 1 and len(api.history(one, db)) == 1

def test_invalid_name_and_scan_limits(env, monkeypatch):
    db, (one, _), _ = env
    with pytest.raises(HTTPException) as e:
        start(db, one, "bad/name")
    assert e.value.status_code == 422
    start(db, one, "a1")
    start(db, one, "a2")
    with pytest.raises(HTTPException) as e:
        start(db, one, "a3")
    assert e.value.status_code == 429

def test_rate_limit_waits_and_retries(env, monkeypatch):
    db, (one, _), _ = env
    out = start(db, one)
    def limited(*_):
        raise gh.RateLimited(30)
    monkeypatch.setattr(gh, "list_repos", limited)
    with pytest.raises(Exception):
        tasks.scan_profile.run(out["profile_id"])
    db.expire_all()
    assert db.query(GithubProfile).one().status == "waiting_rate_limit"
    assert db.query(Repository).count() == 0

def test_limits_and_compare(env):
    db, (one, two), _ = env
    a, b = start(db, one, "a1"), start(db, one, "a2")
    for item in (a, b):
        tasks.scan_profile.run(item["profile_id"])
    assert api.limits(one, db)["remaining"] == 18
    result = api.compare(uuid.UUID(a["id"]), uuid.UUID(b["id"]), one, db)
    assert [r["login"] for r in result] == ["a1", "a2"]
    with pytest.raises(HTTPException):
        api.compare(uuid.UUID(a["id"]), uuid.UUID(b["id"]), two, db)
