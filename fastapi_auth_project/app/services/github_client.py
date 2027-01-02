import re
import time
from contextvars import ContextVar
from urllib.parse import quote
import requests
from app.config import settings

BASE = "https://api.github.com"
USERNAME_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")

user_token = ContextVar("user_token", default=None)  # set per scan task

class RateLimited(Exception):
    def __init__(self, wait: int):
        super().__init__(f"rate limited for {wait}s")
        self.wait = wait

class GithubError(Exception):
    pass

def _get(path, params=None):
    headers = {"Accept": "application/vnd.github+json"}
    own = user_token.get()
    token = own or settings.GITHUB_TOKEN
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(BASE + path, params=params, headers=headers, timeout=30)
    if r.status_code == 401 and own:  # revoked by the user: fall back to server token
        user_token.set(None)
        return _get(path, params)
    if r.status_code in (403, 429):
        if r.headers.get("Retry-After"):
            raise RateLimited(int(r.headers["Retry-After"]))
        if r.headers.get("X-RateLimit-Remaining") == "0":
            raise RateLimited(max(int(r.headers["X-RateLimit-Reset"]) - int(time.time()) + 2, 1))
        if r.status_code == 429 or "secondary rate limit" in r.text.lower():
            raise RateLimited(60)
    if r.status_code == 409:  # empty repository
        return {"tree": []}
    if r.status_code != 200:
        raise GithubError(f"GitHub HTTP {r.status_code}")
    return r.json()

def list_repos(login):
    repos, page = [], 1
    while True:
        batch = _get(f"/users/{login}/repos", {"type": "owner", "per_page": 100, "page": page})
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1

def list_files(login, repo, branch):
    root = f"/repos/{login}/{quote(repo)}/git/trees/"
    data = _get(root + quote(branch, safe=""), {"recursive": "1"})
    if not data.get("truncated"):
        return [(f["path"], f.get("size", 0)) for f in data["tree"] if f["type"] == "blob"]
    files, stack = [], [(branch, "")]  # truncated: walk folder by folder
    while stack:
        sha, prefix = stack.pop()
        for f in _get(root + quote(sha, safe=""))["tree"]:
            if f["type"] == "tree":
                stack.append((f["sha"], prefix + f["path"] + "/"))
            elif f["type"] == "blob":
                files.append((prefix + f["path"], f.get("size", 0)))
    return files
