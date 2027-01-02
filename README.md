# GitHub Analyzer with JWT Authentication

## 1. Project Overview & Purpose

A full-stack web application. A signed-in user enters a GitHub username, the app scans that account's public repositories in the background and shows live progress, language statistics and comparisons.

**Purpose**
- Find **which programming language appears most** in public GitHub code across the scanned profiles.
- Help developers use that as one signal when deciding **which language to learn for the future**.
- Show what an individual developer's public repositories are made of, and compare developers.

**How to read the result:** the **Final analysis** section on the dashboard ranks languages by their average share of code files per scanned profile. It describes current usage in the profiles scanned so far, not job-market demand or a forecast. Scan many profiles of different kinds, and check job listings and industry surveys before choosing a language.

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Redux Toolkit, Vite, Nginx |
| Backend | FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL 16 |
| Queue, pub/sub, token state | Redis 7 |
| Background jobs | Celery |
| Real time | Socket.IO |
| Data analysis | pandas, NumPy |
| DevOps | Docker Compose, GitHub Actions |

## 3. Project Structure

```
.
├── docker-compose.yml
├── postmanCollection.json
├── .github/workflows/ci.yml
├── fastapi_auth_project/
│   ├── app/
│   │   ├── main.py, config.py, database.py, celery_app.py, socketio_server.py
│   │   ├── auth/        # request authentication
│   │   ├── routers/     # users, analysis, github
│   │   ├── services/    # GitHub client, OAuth, analyzer
│   │   ├── tasks/       # scan and email jobs
│   │   ├── models/      # database tables
│   │   ├── schemas/     # request and response models
│   │   └── utils/       # JWT, CSRF, email, temporary tokens
│   ├── migrations/      # Alembic
│   ├── templates/       # email verification and password pages
│   └── tests/
└── frontend/src/
    ├── app/             # Axios client and Redux store
    ├── features/        # auth and analysis
    ├── pages/           # Login, Register, ForgotPassword, Dashboard
    ├── components/
    └── hooks/           # Socket.IO
```

## 4. Project Architecture & Workflow

```mermaid
flowchart LR
  B[Browser: React] -->|HTTP /api| N[Nginx]
  N --> A[FastAPI]
  A --> P[(PostgreSQL)]
  A -->|task| R[(Redis)]
  R --> W[Celery worker]
  W --> G[GitHub API]
  W --> P
  W -->|progress| R
  R --> A
  A -->|Socket.IO| B
```

1. The user signs in and receives tokens.
2. The user submits a GitHub username.
3. The API saves the request and queues a task.
4. The worker scans the repositories and saves results.
5. Progress reaches the browser over Socket.IO.
6. The dashboard loads the report.

## 5. System Design

```mermaid
erDiagram
  users ||--o{ devices : has
  users ||--o{ user_analyses : owns
  github_profiles ||--o{ user_analyses : followed_by
  github_profiles ||--o{ repositories : has
  repositories ||--o{ repo_extension_stats : has
  users ||--o| github_connections : links
```

| Decision | Reason |
|---|---|
| GitHub data is shared between users | the same profile is not scanned and stored twice |
| `user_analyses` joins users and profiles | each user sees only their own list |
| Scans run in Celery | the API responds immediately |
| Incremental scanning | only repositories with new pushes are scanned |
| Daily and concurrent scan limits | protect the GitHub quota |
| Rate-limited tasks are retried later | workers are not blocked |

## 6. Packages Used

**Backend**

| Package | Purpose |
|---|---|
| fastapi, uvicorn, python-multipart | API server |
| sqlalchemy, psycopg2-binary, alembic | database and migrations |
| pydantic, pydantic-settings, email-validator, python-dotenv | validation and settings |
| PyJWT, python-jose, bcrypt, itsdangerous, cryptography | tokens, password hashing, encryption |
| redis, celery | queue and background jobs |
| python-socketio | live updates |
| aiosmtplib, jinja2 | emails and HTML pages |
| slowapi | request rate limiting |
| requests, httpx | HTTP clients |
| pandas, numpy | analysis |
| pytest, fakeredis | testing |

**Frontend:** react, react-dom, react-router-dom, @reduxjs/toolkit, react-redux, axios, socket.io-client, lucide-react, vite, @vitejs/plugin-react

## 7. API Documentation

**Collection file:** `postmanCollection.json` (import it into Postman)

Base URL: `http://localhost:6002`

| Method | URL | Purpose | Auth |
|---|---|---|---|
| GET | `/api/users/csrf/` | Get CSRF token | No |
| POST | `/api/users/register/` | Create account | No |
| GET | `/api/users/verify-email/` | Verify email | Link token |
| POST | `/api/users/login/` | Sign in | No |
| GET | `/api/users/authenticated/` | Current user | Access token |
| POST | `/api/users/token/refresh/` | Rotate tokens | Refresh token + CSRF |
| POST | `/api/users/logout/` | Sign out | Refresh token + CSRF |
| POST | `/api/users/forgot-password/` | Send reset link | No |
| POST | `/api/users/password-change/` | Reset password | Reset token |
| POST | `/api/users/secure-password-change/` | Change password from alert | Secure token |
| POST | `/api/analyses` | Start a scan | Access token |
| GET | `/api/analyses` | My analyses | Access token |
| GET | `/api/analyses/{id}` | Report | Access token |
| DELETE | `/api/analyses/{id}` | Remove analysis | Access token |
| GET | `/api/analyses/limits` | Scans left | Access token |
| GET | `/api/analyses/compare?a={id}&b={id}` | Compare two profiles | Access token |
| GET | `/api/analyses/global` | Overall report | Access token |
| GET | `/api/github` | Connection status | Access token |
| POST | `/api/github/connect` | Start OAuth | Access token |
| POST | `/api/github/complete` | Finish OAuth | Access token |
| DELETE | `/api/github` | Disconnect | Access token |

Interactive docs, if enabled: `http://localhost:6002/docs`

## 8. Frontend–Backend Workflow & Functional Testing

### How they communicate
The frontend sends JSON over HTTP with Axios. The access token goes in the `Authorization` header, and the refresh token travels in an HttpOnly cookie. Long scans report progress over Socket.IO.

### Frontend workflow
1. A page collects input and dispatches a Redux thunk.
2. The request interceptor adds the access token.
3. The slice stores the response and the UI updates.
4. On `401`, the interceptor refreshes the token once and repeats the request.

### Backend workflow
1. FastAPI validates the request body.
2. `get_current_auth` checks the token.
3. The router reads or writes the database.
4. Slow work is queued in Celery.

### API request and response flow

```mermaid
sequenceDiagram
  participant U as Browser
  participant A as FastAPI
  participant D as PostgreSQL
  participant W as Celery
  U->>A: POST /api/analyses {username}
  A->>D: save analysis
  A->>W: queue scan
  A-->>U: 202 queued
  W->>D: save results
  W-->>U: analysis_progress (Redis, Socket.IO)
  U->>A: GET /api/analyses/{id}
  A-->>U: report
```

Example response:
```json
{"id": "…", "login": "octocat", "status": "queued", "done": 0, "total": 0, "failed": 0}
```

### Database interaction
| Action | Tables |
|---|---|
| Register, login | `users`, `devices` |
| Start scan | `github_profiles`, `user_analyses` |
| Scanning | `repositories`, `repo_extension_stats` |
| Connect GitHub | `github_connections` |

### Step-by-step functional testing

| # | Step | Expected result |
|---|---|---|
| 1 | Register a new user | `201`, verification email sent |
| 2 | Sign in before verifying | Rejected |
| 3 | Open the verification link | Account verified |
| 4 | Sign in | Dashboard opens |
| 5 | Enter a GitHub username, click **Analyze** | Loader and progress bar appear, input clears |
| 6 | Wait for the scan | Status `completed`, repository counts shown |
| 7 | Click the username | Languages and extensions shown |
| 8 | Scan a second profile, then compare | Side-by-side table, and **Final analysis** ranks languages across both |
| 9 | Check the limit line | Scans left and reset countdown |
| 10 | Enter an invalid name such as `bad/name` | `Invalid GitHub username` |
| 11 | Click **Remove** | Analysis leaves your list |
| 12 | Open the app at mobile width | No sideways scrolling |
| 13 | Sign out, then call a protected API with the old token | `401` |

## 9. File Cleanup Process

**Automatic**
- Log files rotate at 5 MB, keeping 3 old copies.
- Redis deletes expired tokens by itself.
- Repositories deleted on GitHub are removed at the next scan.

**Manual, before sharing or pushing the project**
1. Stop the app: `docker compose down`
2. Delete Python cache: `find . -name "__pycache__" -type d -exec rm -rf {} +`
3. Delete frontend build files: `rm -rf frontend/node_modules frontend/dist`
4. Delete logs: `rm -rf fastapi_auth_project/logs`
5. Delete data dumps and backups: `rm -f fastapi_auth_project/dump.rdb backup.sql`
6. Check that no secret file is staged: `git status` (`.env` must not appear)

`docker compose down -v` also deletes the database and Redis volumes. Use it only if you want to erase all data.

## 10. Caching

| What | Where | How long | Why |
|---|---|---|---|
| Scan results | PostgreSQL | fresh for 60 minutes | avoid repeat GitHub calls |
| Unchanged repositories | PostgreSQL (`pushed_at`) | until the next push | scan only what changed |
| Daily scan count | Redis | 1 day | enforce limits |
| OAuth state | Redis | 10 minutes | protect the login flow |

API responses themselves are not cached.

## 11. WebSockets and Token Security

### WebSocket flow

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Socket.IO server
  participant R as Redis
  participant W as Celery
  B->>S: connect with access token
  S->>S: verify token, join user room
  W->>R: publish progress
  R->>S: deliver
  S-->>B: analysis_progress
```

The socket is also used to log out other devices.

### Token rotation
A refresh token works once. Using it blacklists it and issues a new access and refresh token. An atomic Redis `SET NX` stops two requests from using the same token.

### Token blacklisting
Logout stores each token's ID (`jti`) in Redis until the token would have expired.

### Token versioning
Each token carries `ver`. A password change increases the number in Redis, so all older tokens are rejected.

### Token revocation
| Event | Method | Effect |
|---|---|---|
| Refresh | Blacklist | old refresh token stops working |
| Logout | Blacklist | this session ends |
| Password change | Version | all sessions end |

**Known gap:** the socket connection checks signature and expiry, but not the blacklist or version.

## 12. Demo Video Link

[Watch the demo](ADD_VIDEO_LINK_HERE)

## 13. Future Scope

- Admin panel: manage users, view scans and limits, block abuse
- Language demand trends: store monthly snapshots and show which languages are rising or falling
- Combine GitHub data with job-listing data to estimate demand
- Token checks on the Socket.IO connection and refresh-token reuse detection
- Parallel repository scanning
- Cached overall report
- Export reports as PDF or CSV
- Commit activity and contribution analysis
- Tests for password reset, WebSocket and the frontend

## 14. Installation & Setup

Requirements: Git, Docker and Docker Compose.

```bash
git clone <repository-url>
cd <repository-folder>
cp .env.example .env
```

Fill in `.env`: application and CSRF secrets, PostgreSQL, Redis and email settings.

| Variable | Note |
|---|---|
| `GITHUB_TOKEN` | Recommended. Without it GitHub allows 60 requests per hour |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | Optional, for Connect GitHub |
| `DOMAIN_URL` | `http://localhost:6001` locally |

For Connect GitHub, create an OAuth App with redirect URI `http://localhost:6001/dashboard` and turn off **Expire user access tokens**.

## 15. How to Run the Project and Tests

**Run**
```bash
docker compose up -d --build
docker compose ps
```
App: http://localhost:6001 · API: http://localhost:6002 · pgAdmin: http://localhost:6005

**Stop**
```bash
docker compose down
```

**Test**
```bash
docker compose exec web sh -c 'pip install -r requirements-dev.txt && TEST_DATABASE_URL="$DATABASE_URL" pytest -v'
```
There are 10 tests (4 authentication, 6 analyzer). Authentication tests use a temporary schema. Use a development database only.

GitHub Actions also runs the tests and builds the frontend on every push and pull request.

## 16. Logs: Configuration and Location

Configuration is in `app/logging_config.py` (level `INFO`, 5 MB per file, 3 backups).

| File | Contents |
|---|---|
| `fastapi_auth_project/logs/app.log` | requests and analyses |
| `fastapi_auth_project/logs/celery.log` | scans |

```bash
tail -f fastapi_auth_project/logs/app.log
docker compose logs -f web
docker compose logs -f celery_worker
```

To change the level or size, edit `get_logger()` and restart `web` and `celery_worker`.

## 17. Author / Contact

**Pritpal Singh**
- GitHub: https://github.com/PritpalSingh786
- Email: ADD_YOUR_EMAIL
- LinkedIn: ADD_YOUR_LINKEDIN
