# AuthFlow — FastAPI + React JWT Authentication

A focused authentication application with FastAPI, PostgreSQL, Redis, Celery email tasks, and a React + Redux + Vite frontend.

## Included functionality

- User registration and email verification
- JWT access tokens and HttpOnly refresh-token cookies
- Login, refresh, logout, forgot-password, and password-change flows
- Device/session tracking and remote logout notifications
- PostgreSQL schema containing exactly two tables: `users` and `devices`
- Redis-backed token/session state and Celery email worker

PDF keyword analysis, resume screening, their database tables, APIs, frontend pages, background jobs, tests, application log files, CI workflow, and Celery Beat have been removed.

## Run with Docker Compose

1. Keep the supplied `.env` file or copy `.env.example` to `.env` and fill in the values.
2. Start the services:

```bash
docker compose up --build -d
```

3. Frontend: `http://localhost:6001`
4. FastAPI docs: `http://localhost:6002/docs`
5. PostgreSQL is exposed on the configured host port (default `6003`).

The web container applies the retained Alembic migration before starting FastAPI. Redis is used by authentication and Celery. Celery Worker remains enabled for email and session-notification tasks; Celery Beat is not used.

## Database note

The retained initial migration creates only `users` and `devices`. If an existing PostgreSQL volume already contains the removed tables, this project will not automatically drop those legacy tables. Back up your data before manually removing legacy tables or resetting the volume.
