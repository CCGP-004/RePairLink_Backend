# RePairLink Backend

FastAPI backend for **RePairLink**, a smart repair and service management platform. It connects customers with verified local repair providers (electricians, plumbers, AC technicians, vehicle mechanics, appliance repairers).

- **Customers** find providers near their live GPS position, or pick a town manually (e.g. Matale) to broaden the search. They then send Home Visit or Shop Visit requests, track their status in real time, rate completed jobs and report bad providers.
- **Service providers** manage their profile, services and price ranges, accept/reject/complete requests, and add an **inspection fee** when a job takes more than one day.
- **Admins** verify providers, moderate reports, answer inquiries, activate/deactivate accounts and see platform statistics. Every admin action is written to an audit log.

## Project documentation

This is the **main project repository**. The submission documents are in [`Documents/`](Documents/README.md):

- Approved project proposal
- Work Breakdown Structure
- Software Requirements Specification
- Database design (ER diagram)
- API documentation
- Test documentation
- User manual

| Repository | Link |
| --- | --- |
| Backend (this repository) | https://github.com/CCGP-004/RePairLink_Backend |
| Frontend (Angular) | https://github.com/CCGP-004/RePairLink_Frontend |

## Tech stack

| Layer | Choice |
| --- | --- |
| API | Python 3.12, FastAPI, Uvicorn |
| Real-time | FastAPI WebSockets (`/api/v1/ws`) |
| Database | PostgreSQL, SQLAlchemy 2 (async, asyncpg), Alembic migrations |
| Auth | JWT bearer tokens (PyJWT), bcrypt password hashing, role checks on every protected route |
| Tests | pytest, httpx, SQLite (no PostgreSQL needed to run the tests) |

## Getting started

Prerequisites: Python 3.12+ and Docker (for PostgreSQL), or an existing PostgreSQL server.

```bash
# 1. Virtual environment and dependencies
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt

# 2. Configuration
copy .env.example .env            # macOS/Linux: cp .env.example .env
#    then set SECRET_KEY:  python -c "import secrets; print(secrets.token_urlsafe(64))"

# 3. Database (PostgreSQL in Docker on host port 5440)
docker compose up -d db

# 4. Create the tables and load towns + service categories
alembic upgrade head
python -m app.scripts.seed

# 5. Create an admin account (admins cannot self-register)
python -m app.scripts.create_admin --email admin@example.com --name "Admin" --phone 0771234567

# 6. Run the API
uvicorn app.main:app --reload
```

Open <http://localhost:8000/docs> for the interactive API documentation (Swagger UI). Click **Authorize** and log in with an email and password to try protected endpoints.

To use a PostgreSQL server you already have instead of Docker, create a database and point `DATABASE_URL` in `.env` at it, for example `postgresql+asyncpg://user:password@localhost:5432/repairlink`.

### Running everything in Docker

```bash
docker compose up -d --build      # PostgreSQL + API on http://localhost:8000
```

The API container runs the migrations and the seed on start-up. Change the host ports with `DB_PORT` and `API_PORT` if they are taken.

## Configuration (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://repairlink:repairlink@localhost:5440/repairlink` | Async SQLAlchemy URL |
| `SECRET_KEY` | *(insecure placeholder)* | JWT signing key. Required (32+ chars) when `ENVIRONMENT=production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token lifetime |
| `CORS_ORIGINS` | `http://localhost:4200` | Comma-separated allowed frontend origins |
| `DEFAULT_SEARCH_RADIUS_KM` / `MAX_SEARCH_RADIUS_KM` | `15` / `100` | Provider search radius |
| `REQUIRE_PROVIDER_VERIFICATION` | `true` | Only admin-verified providers appear in search and can receive requests |

## Project structure

```
app/
  main.py               FastAPI app, CORS, health check
  core/                 settings (.env) and security (JWT, bcrypt)
  db/                   SQLAlchemy base and async session
  models/               database tables (one per ER-diagram entity)
  schemas/              Pydantic request/response models
  services/             geo (distance/radius), WebSocket manager, notifications, audit log
  api/deps.py           auth + role dependencies, pagination
  api/v1/               endpoints, grouped by feature
  scripts/              seed data and admin creation
alembic/                database migrations
tests/                  API tests
```

## Data model

The tables follow the ER diagram in the project proposal (Appendix A):

`users`, `towns`, `service_categories`, `service_providers`, `provider_services`, `service_requests`, `inspection_fees`, `reviews`, `reports`, `inquiries`, `admin_logs`, `notifications`.

A few columns were added to the diagram because the features need them:

| Table | Added column | Why |
| --- | --- | --- |
| `service_providers` | `address`, `review_count`, `created_at`/`updated_at` | Shop address for shop visits; number of reviews shown next to the rating |
| `service_requests` | `address`, `rejection_reason` | Customer's address/landmark for home visits; reason shown when a provider declines |
| `reports` | `resolution_note`, `updated_at` | Admin's note when resolving a report |
| `inquiries` | `admin_response`, `updated_at` | Admin's reply to the user |
| `admin_logs` | `details` | Extra context for an audit entry |
| `notifications` | `type` | Machine-readable event (`request.accepted`, …) so the frontend can react |
| `service_categories` | `description` | Shown in the category picker |

Request status flow: `pending → accepted → completed`, or `pending → rejected`.

## API overview

All endpoints are under `/api/v1`. The full, always-current reference is at `/docs`.

| Area | Endpoints |
| --- | --- |
| Auth (UC01) | `POST /auth/register`, `POST /auth/login` (JSON), `POST /auth/token` (form), `GET /auth/me` |
| Profile | `PATCH /users/me`, `POST /users/me/change-password` |
| Locations | `GET /locations/towns?q=`, `GET /locations/towns/nearest?lat=&lng=`, admin `POST/PATCH/DELETE /locations/towns` |
| Categories | `GET /categories`, admin `POST/PATCH/DELETE /categories` |
| Providers | `GET /providers/search`, `GET /providers/{id}`, `GET /providers/{id}/reviews`, provider `GET/PUT /providers/me`, `POST/PATCH/DELETE /providers/me/services` |
| Requests (UC02–UC05, UC07) | `POST /requests`, `GET /requests`, `GET /requests/{id}`, provider `POST /requests/{id}/accept`, `/reject`, `/complete`, `POST/GET /requests/{id}/inspection-fees`, customer `POST /requests/{id}/review` |
| Reports & inquiries | `POST /reports`, `GET /reports/mine`, `POST /inquiries`, `GET /inquiries/mine` |
| Notifications | `GET /notifications`, `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all` |
| Admin (UC06) | `GET /admin/stats`, `GET /admin/users`, `PATCH /admin/users/{id}/status`, `GET /admin/providers`, `PATCH /admin/providers/{id}/verification`, `GET/PATCH /admin/reports`, `GET/PATCH /admin/inquiries`, `GET /admin/logs` |

List endpoints return `{ "items": [...], "total", "limit", "offset" }` and accept `?limit=&offset=`.

### Location search

The frontend gets the customer's coordinates from the browser's Geolocation API (`navigator.geolocation`), so no paid maps API is needed.

- **Live GPS:** `GET /providers/search?lat=7.52&lng=80.66&category_id=2&fulfillment_mode=home_visit` returns providers within the radius, sorted by distance and then rating, with `distance_km` on each result.
- **Manual town override:** `GET /providers/search?town_id=<Matale>` searches around the town centre. It always includes providers registered in that town, even when their workshop is outside the radius. A town wins over GPS coordinates when both are sent.
- `GET /locations/towns/nearest?lat=&lng=` turns GPS coordinates into the closest town, for example to show "near Matale".

### Real-time notifications (WebSocket)

Connect after login:

```ts
const ws = new WebSocket(`ws://localhost:8000/api/v1/ws?token=${accessToken}`);
ws.onmessage = (e) => {
  const { event, data } = JSON.parse(e.data);
  // event: "connected" | "notification" | "request.status_changed"
  //        | "request.inspection_fee_added" | "pong"
};
setInterval(() => ws.send(JSON.stringify({ type: 'ping' })), 30000); // keep-alive
```

| Event | Sent to | Data |
| --- | --- | --- |
| `notification` | the notified user | a stored notification (also listed by `GET /notifications`) |
| `request.status_changed` | customer and provider | `{request_id, status, updated_at}` |
| `request.inspection_fee_added` | customer | the new inspection fee |

Notifications are stored first and pushed only after the database commit. A user who was offline still sees them through `GET /notifications`. The socket closes with code `1008` if the token is invalid or the account is deactivated. Use `wss://` in production.

The connection registry is in memory, so run **one** API process. To scale to several workers or servers, add a pub/sub broker such as Redis behind `app/services/ws_manager.py`.

## Tests and linting

```bash
pytest                 # 41 API tests, each on a fresh SQLite database
ruff check . && ruff format --check .
```

After changing a model, create a migration with `alembic revision --autogenerate -m "describe change"`, review it, then run `alembic upgrade head`.

## Out of scope (per the proposal)

- Native mobile apps (the frontend is a responsive web app).
- Payment processing: inspection fees are recorded, but customers pay providers directly.
