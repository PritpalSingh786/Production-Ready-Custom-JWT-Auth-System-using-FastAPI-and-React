from urllib.parse import parse_qs

import jwt
import socketio

from app.config import settings


# The Redis manager allows Celery workers to publish remote-logout events to
# the Socket.IO process. Keep the browser origins explicit for credential-safe CORS.
allowed_origins = list(
    {
        settings.FRONTEND_URL.rstrip("/"),
        settings.DOMAIN_URL.rstrip("/"),
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }
)

redis_manager = socketio.AsyncRedisManager(settings.REDIS_URL)
sio = socketio.AsyncServer(
    async_mode="asgi",
    client_manager=redis_manager,
    cors_allowed_origins=allowed_origins,
    logger=False,
    engineio_logger=False,
)


def _extract_token(environ: dict, auth: dict | None) -> str | None:
    # Socket.IO v4 sends the token in the connect auth payload. Query-string
    # support is retained for compatible clients and diagnostics.
    if isinstance(auth, dict) and auth.get("token"):
        return auth["token"]

    query_string = environ.get("QUERY_STRING", "") or ""
    return parse_qs(query_string).get("token", [None])[0]


@sio.event
async def connect(sid, environ, auth):
    token = _extract_token(environ, auth)
    if not token:
        return False

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            audience=settings.JWT_AUDIENCE,
            issuer=settings.JWT_ISSUER,
            options={"require": ["exp", "iat", "jti", "type"]},
        )
        if payload.get("type") != "access":
            return False
    except jwt.PyJWTError:
        return False

    user_id = payload.get("user_id")
    device_id = payload.get("device_id")
    if not user_id or not device_id:
        return False

    room = f"user_{user_id}_{device_id}"
    await sio.enter_room(sid, room)
    await sio.enter_room(sid, f"analysis_{user_id}")
    await sio.save_session(
        sid,
        {
            "user_id": str(user_id),
            "device_id": str(device_id),
            "platform": payload.get("platform"),
            "room": room,
        },
    )
    await sio.emit(
        "message",
        {"type": "CONNECTED", "message": "Socket.IO connected successfully"},
        to=sid,
    )
    return True


@sio.event
async def disconnect(sid):
    try:
        session = await sio.get_session(sid)
        room = session.get("room")
        if room:
            await sio.leave_room(sid, room)
    except Exception:
        pass
