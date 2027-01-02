import os
os.environ.update(SECRET_KEY="test-secret-key-for-pytest-only-123456", DATABASE_URL="sqlite:///./test.db",
                  REDIS_URL="redis://localhost:6379/9", CSRF_SECRET_KEY="test-csrf-secret-for-pytest-only-123456", EMAIL_HOST_USER="a@b.com", EMAIL_HOST_PASSWORD="x")

import fakeredis
import redis

_server = fakeredis.FakeServer()
redis.Redis.from_url = classmethod(
    lambda cls, url, **kw: fakeredis.FakeRedis(server=_server, decode_responses=kw.get("decode_responses", False)))
