# Twiggy Genie

Twiggy Genie is a conversational food-ordering application. A React client
collects a food profile and sends authenticated chat requests to a FastAPI
backend. The backend uses Gemini with authenticated MCP tools backed by
PostgreSQL to search restaurants and menus, manage a cart, preview orders, and
place, track, or cancel eligible orders.

This repository contains application code and a sample dataset. It does not
contain a production deployment configuration or evidence of a completed
deployment.

## Problem statement

People need help finding dishes that fit their dietary preferences, allergies,
city, and budget, then completing an order without relying on fabricated menu
details or bypassing order confirmation. Twiggy Genie provides a natural-
language interface over restaurant/menu data and backend-validated cart and
order operations.

## Features and implementation status

| Area | Implemented behavior |
|---|---|
| Food profile | Collects diet, allergens, city, and budget. An optional name is used by the frontend greeting; it is not stored in the backend user model or sent to the token endpoint. |
| Chat | Sends messages to Gemini through `google-genai`; function calls use an authenticated MCP client. Assistant markdown and sanitized tool activity are rendered in the frontend. |
| Restaurant/menu discovery | Restaurant list and menu endpoints are available; MCP search defaults to the authenticated user's city. |
| Dietary guardrails | Chat instructions and MCP add/preview/place operations validate diet and listed allergens. Restaurant availability and budget are checked by backend order operations. |
| Cart | Backend add, view, and remove-item endpoints; frontend displays backend-provided items, subtotal, budget, and remaining budget. |
| Order flow | Creates a time-limited preview; the chat path requires an explicit affirmative message before MCP placement. The frontend displays the actual order ID after successful placement and can request tracking of the latest order. |
| Tracking and cancellation | Authenticated order lookup and cancellation of eligible placed orders; chat supports requests to track or cancel the latest eligible order. |
| MCP | Eight backend-registered tools are listed below. |

These are implemented code paths, not a claim that external restaurants,
payments, delivery providers, or a production database have been connected in
this deployment.

## Technology stack

### Backend

- Python 3.10+ syntax; no Python runtime version file is checked in.
- FastAPI and Uvicorn.
- SQLAlchemy with PostgreSQL via `psycopg`.
- Pydantic request/response validation.
- PyJWT bearer tokens.
- MCP Python SDK (`mcp`) and `httpx2` streamable-HTTP client.
- Gemini through `google-genai`.

The pinned Python package list is in [`requirements.txt`](./requirements.txt).
Those pins reflect the versions requested for this submission and observed in
the local virtual environment; the repository previously had no Python
dependency manifest.

### Frontend

- React 19, Vite 8, and `react-markdown`.
- Oxlint for linting.
- Exact frontend dependency resolutions are in
  [`frontend/package-lock.json`](./frontend/package-lock.json); declared ranges
  and npm scripts are in [`frontend/package.json`](./frontend/package.json).

## Architecture

```text
Browser (React/Vite)
  ├─ health, profile/token, and chat HTTP requests
  └─ Bearer JWT for protected requests
          │
          ▼
FastAPI application (backend/app/main.py)
  ├─ REST routers: auth, restaurants, cart, orders, chat
  ├─ Gemini async chat and MCP client (backend/app/routes/chat.py)
  │      └─ restaurant, cart, and order actions via MCP
  └─ mounted authenticated streamable-HTTP MCP server (/mcp)
          │                                      │
          ▼                                      ▼
PostgreSQL (SQLAlchemy models)               Gemini API
          ▲                                      │
          └──── authenticated MCP tool calls ◀───┘
```

The chat route forwards the authenticated user's bearer token to the MCP
server. Gemini receives the registered MCP client as its tool provider; the
Python client performs the tool calls and returns real backend results. The
backend implementation is in [`backend/app/main.py`](./backend/app/main.py),
[`backend/app/routes/chat.py`](./backend/app/routes/chat.py), and
[`backend/app/mcp_server.py`](./backend/app/mcp_server.py).

## MCP tools

Exactly these eight tools are registered in
[`backend/app/mcp_server.py`](./backend/app/mcp_server.py):

1. `search_restaurants` — filters restaurants by city, cuisine, and minimum
   rating; defaults the city to the authenticated user's city.
2. `get_menu` — retrieves a restaurant's dishes and their dietary, allergen,
   price, rating, and preparation details.
3. `add_to_cart` — adds or increments a dish after availability, diet,
   allergen, quantity, and budget checks.
4. `view_cart` — returns the authenticated user's cart, subtotal, budget, and
   remaining budget.
5. `preview_order` — validates the cart and returns an order preview with a
   five-minute confirmation window.
6. `place_order` — verifies confirmation ownership, expiry, reuse, cart
   snapshot, current dish restrictions, and budget before creating an order.
7. `track_order` — returns an order only when it belongs to the authenticated
   user.
8. `cancel_order` — cancels an owned order only while its status is `placed`;
   it can resolve the user's latest eligible placed order.

## API endpoints

The route definitions are in [`backend/app/main.py`](./backend/app/main.py)
and [`backend/app/routes/`](./backend/app/routes/).

| Method | Path | Access / purpose |
|---|---|---|
| `GET` | `/` | API welcome/status response |
| `GET` | `/health` | Executes a database `SELECT 1`; reports database connectivity |
| `POST` | `/api/eval/token` | Creates a user profile and returns a bearer JWT |
| `GET` | `/api/eval/me` | Returns the authenticated user's profile |
| `GET` | `/api/restaurants/` | Lists restaurants; optional `city`, `cuisine`, and `min_rating` query parameters |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Retrieves a restaurant menu |
| `POST` | `/api/cart/add` | Adds a dish to the authenticated user's cart |
| `GET` | `/api/cart/` | Reads the authenticated user's cart |
| `DELETE` | `/api/cart/items/{dish_id}` | Removes a dish from the authenticated user's cart |
| `POST` | `/api/orders/preview` | Generates an authenticated order preview |
| `POST` | `/api/orders/place` | Places an order using a confirmation ID |
| `GET` | `/api/orders/{order_id}` | Tracks an order belonging to the authenticated user |
| `POST` | `/api/orders/{order_id}/cancel` | Cancels an eligible owned order |
| `POST` | `/api/chat` | Sends an authenticated message to Gemini/MCP |
| MCP HTTP | `/mcp` | Authenticated streamable-HTTP MCP endpoint |

The cart, order, profile, and chat endpoints use bearer authentication.
Restaurant list/menu routes are not protected by `get_current_user` in their
current implementations.

## Authentication and security

- `POST /api/eval/token` accepts `diet`, `allergens`, `city`, and `budget`;
  it inserts a user record and signs a JWT with `sub` and `exp`. It is a
  profile-based session endpoint, not a username/password login system.
- JWTs expire after `JWT_EXPIRY_MINUTES` (default 60). `JWT_SECRET_KEY` is
  required; `JWT_ALGORITHM` defaults to `HS256`.
- Protected REST handlers resolve the user from the verified JWT. The MCP
  token verifier verifies the JWT and checks that its user still exists.
- MCP order and cart tools scope records to the authenticated user.
- Order previews are tied to the user, store a cart snapshot, expire after
  five minutes, and are one-use. The chat path gates `place_order` on an
  explicit affirmative confirmation after preview. The REST `/place` route
  independently validates the confirmation but does not itself inspect a
  prior chat message.
- Chat instructions treat retrieved menu/restaurant text as untrusted data,
  require menu checks before dish recommendations, and prohibit inventing
  order or confirmation details. The frontend does not contain a Gemini API
  key; its bearer token is held in React application state.
- Keep JWT and Gemini secrets in deployment environment variables; never
  commit them or place them in `VITE_` variables.

## Order confirmation workflow

1. The user asks to preview the current cart.
2. The backend revalidates the cart and restrictions, stores a snapshot, and
   returns a confirmation ID expiring in five minutes.
3. The chat backend stores that ID in state associated with the authenticated
   user's process-local conversation. It formats the preview for the user and
   does not expose the confirmation ID in assistant text or tool activity.
4. The frontend confirmation button sends `yes` to `POST /api/chat`; it does
   not call the placement endpoint directly.
5. The chat layer allows `place_order` only for an active preview and explicit
   affirmative message. MCP rechecks ownership, expiry, reuse, cart snapshot,
   dietary/allergen constraints, restaurant availability, and budget.
6. On success, the actual order ID is returned separately for the frontend
   confirmation card. Tracking and cancellation remain user-scoped; only
   placed orders can be cancelled.

## Dietary and allergen guardrails

The profile diet choices are `veg`, `jain`, `eggetarian`, and `nonveg`.
Allergen selections are stored on the user profile. The chat system instruction requires menu-grounded recommendations, tells the
model not to assert safety when data is insufficient, and treats
restaurant/menu content as untrusted. MCP cart/order operations and order
preview/placement independently validate restrictions, so Gemini's statement
alone does not authorize an unsafe order. The direct REST `POST /api/cart/add`
path has a diet-validation difference for eggetarian users; see
[Current limitations](#current-limitations).

## Dataset

[`data/twiggy_genie_v1/README.md`](./data/twiggy_genie_v1/README.md) describes
the included dataset as **120 restaurants** across six cities and **3,000
dishes** (25 per restaurant), with JSON and CSV files. It also describes 40
sample intents in `intents.json`. No claim is made here that all 40 intents
have been evaluated; no automated 25-intent evaluation runner was found.
Restaurant and dish seed data is loaded from the JSON files by
[`scripts/seed_database.py`](./scripts/seed_database.py).

## Installation and local setup

### 1. Configure the environment

Copy the example and fill in real values locally; the checked-in example
contains placeholders only.

PowerShell:

```powershell
Copy-Item .env.example .env
```

Configure PostgreSQL, JWT, Gemini, and MCP values as described in
[Environment configuration](#environment-configuration). The backend uses
`python-dotenv` to load the root `.env`.

### 2. Install Python dependencies

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS/Linux, activate with `source .venv/bin/activate` instead.

### 3. Create and seed the database

After PostgreSQL is available and the database variables are configured:

```powershell
python scripts/create_tables.py
python scripts/seed_database.py
```

The API does not automatically create tables or seed data at startup. The
scripts use `Base.metadata.create_all` and PostgreSQL conflict-safe inserts;
they are not a migration framework.

### 4. Start the backend

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Verify database connectivity at `http://localhost:8000/health`.

### 5. Start the frontend

Set `VITE_API_BASE_URL` in the frontend build environment or copy the existing
frontend example into the frontend directory. Vite does not automatically load
the root `.env`.

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).
The development proxy targets `VITE_API_BASE_URL` or defaults to
`http://localhost:8000`. See [`frontend/README.md`](./frontend/README.md).

## Environment configuration

| Variable | Required? | Consumer / behavior |
|---|---|---|
| `DATABASE_URL` | Required on Render; optional locally | PostgreSQL connection URL. Takes precedence over `DB_*`; normalized to the `postgresql+psycopg` driver. Provider query options such as `sslmode=require` are preserved. |
| `DB_USER` | Required locally if `DATABASE_URL` is unset | Local PostgreSQL user |
| `DB_PASSWORD` | Required locally if `DATABASE_URL` is unset | Local PostgreSQL password |
| `DB_HOST` | Required locally if `DATABASE_URL` is unset | Local PostgreSQL host |
| `DB_PORT` | No | Local PostgreSQL port; defaults to `5432` |
| `DB_NAME` | Required locally if `DATABASE_URL` is unset | Local PostgreSQL database name |
| `JWT_SECRET_KEY` | Yes | JWT signing and verification |
| `JWT_ALGORITHM` | No | Defaults to `HS256` |
| `JWT_EXPIRY_MINUTES` | No | Defaults to `60` |
| `GEMINI_API_KEY` | Required for chat | Gemini API key |
| `GEMINI_MODEL` | Required for chat | Model name passed to `google-genai` |
| `MCP_SERVER_URL` | No locally; configure in deployment | MCP client target; defaults to `http://127.0.0.1:8000/mcp` |
| `MCP_ISSUER_URL` | Optional | Overrides MCP auth metadata issuer; defaults to the origin of `MCP_SERVER_URL` |
| `MCP_RESOURCE_SERVER_URL` | Optional | Overrides MCP auth metadata resource; defaults to `MCP_SERVER_URL` |
| `FRONTEND_ORIGIN` | Required on Render; optional locally | Exact Vercel frontend origin allowed by backend CORS; defaults to `http://localhost:5173` |
| `VITE_API_BASE_URL` | Set for production frontend build | API origin embedded in the frontend bundle; fallback is `http://localhost:8000` |
| `PORT` | Platform-provided in deployment | Read by the Uvicorn start command, not directly by the app |

Configuration notes:

- `DATABASE_URL` takes precedence when non-empty and is required on Render.
  Local component settings remain supported only for local development.
- The Vite proxy is for development. Production builds call
  `VITE_API_BASE_URL` directly.
- Backend CORS allows only the exact `FRONTEND_ORIGIN` value; wildcard origins
  and origins containing paths are rejected. Set the Vercel site origin in the
  Render backend environment.
- MCP auth issuer and resource metadata derive from `MCP_SERVER_URL`, with
  optional explicit overrides. Do not include credentials in these URLs.
- MCP Streamable HTTP DNS-rebinding protection remains enabled. Its host
  allowlist includes the hostname from `MCP_SERVER_URL` and loopback hosts for
  local development; its browser-origin allowlist includes `FRONTEND_ORIGIN`
  and local development origins.

## Generate a test session token

There are no shared test credentials. This PowerShell example creates a new
user record and session using the supplied profile; each call to the endpoint
creates another user.

```powershell
$profile = @{
  diet = "veg"
  allergens = @()
  city = "Bengaluru"
  budget = 1000
} | ConvertTo-Json

$session = Invoke-RestMethod `
  -Uri "http://localhost:8000/api/eval/token" `
  -Method Post `
  -ContentType "application/json" `
  -Body $profile

$token = $session.access_token
$headers = @{ Authorization = "Bearer $token" }

Invoke-RestMethod -Uri "http://localhost:8000/api/eval/me" -Headers $headers
```

To try chat with the returned token:

```powershell
$message = @{ message = "Find a vegetarian lunch and check the menu first." } |
  ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://localhost:8000/api/chat" `
  -Method Post `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $message
```

Do not paste real tokens into source files, issue reports, or logs.

## Tests and verification

Backend unit tests use `unittest`:

```powershell
$env:PYTHONPATH = "backend"
python -m unittest discover -s tests -v
```

Frontend checks:

```powershell
Set-Location frontend
npm run lint
npm test
npm run build
```

**Actual local results observed in this workspace:**

- Backend: 38 tests passed.
- Frontend: `npm run lint` passed; `npm test` passed (1 test); `npm run build`
  passed.

These are local test/build results, not a hosted CI or production deployment
result. [`tests/test_mcp_order_flow.py`](./tests/test_mcp_order_flow.py) is an
interactive integration script that prompts for a token and order
confirmation; it is not a unit test run by `unittest discover`. The other
MCP/Gemini scripts under `scripts/` also expect a running backend and
credentials supplied at runtime.

## AI usage log

At runtime, `backend/app/routes/chat.py` uses `google-genai` with the configured
`GEMINI_MODEL`, and provides the authenticated MCP session for tool calling.
The MCP tools return backend/database results; the application does not
generate mock restaurant, menu, cart, or order results.

The repository does not implement a durable AI prompt/response audit log,
token/cost accounting, or an evaluation-metrics dashboard. Chat history and
latest-order state are currently held in process memory; see
[ARCHITECTURE.md](./ARCHITECTURE.md).

## Deployment instructions and status

Deployment is **not claimed complete**: the repository has no Render manifest,
Dockerfile, or Python lockfile beyond the pinned requirements.

For a Render backend, Neon database, and Vercel frontend deployment:

1. Create a Neon PostgreSQL database and set its provider-supplied connection
   URL as Render's `DATABASE_URL`. Keep any provider query options such as
   `sslmode=require`. The backend rejects a Render deployment without
   `DATABASE_URL`; the five `DB_*` connection components are for local
   development only.
2. Install backend packages with `pip install -r requirements.txt`.
3. Before serving traffic, initialize the schema and dataset against the
   configured database:

   ```sh
   python scripts/create_tables.py
   python scripts/seed_database.py
   ```

   The seed command now exits unsuccessfully if seeding fails.
4. Configure Render environment variables for `JWT_SECRET_KEY`,
   `GEMINI_API_KEY`, `GEMINI_MODEL`, and `MCP_SERVER_URL`. Set
   `MCP_SERVER_URL` to the public backend URL ending in `/mcp`; MCP issuer and
   resource metadata derive from it unless their optional override variables
   are set. Set `FRONTEND_ORIGIN` to the exact deployed Vercel origin, with no
   path or trailing slash.
5. Use a start command that binds all interfaces and the platform port:

   ```sh
   uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port "$PORT"
   ```

6. Configure the Vercel project to build from `frontend`, using
   `npm ci && npm run build` and `dist` as the output directory. Set
   `VITE_API_BASE_URL` to the Render backend origin at build time. Do not put
   backend secrets in `VITE_` variables.

Validate `/health`, authentication, Gemini connectivity, authenticated MCP
calls, and the full order lifecycle in the deployment environment. No live
deployment has been verified.

## Current limitations

- Chat history, confirmation state, and latest-order state are process-local;
  they are lost on restart and not shared across multiple workers or instances.
- No migration system exists; fresh deployments must run `create_tables.py`
  and `seed_database.py` before serving traffic.
- Render/Vercel configuration and a live deployment have not been verified.
- Schema setup is `create_all`, not migrations. Seeding must be run separately.
- The API creates a new user for each profile token request; there is no
  password/account login or durable user session management.
- The sample dataset is static. No live restaurant catalog, payment provider,
  or fulfillment/delivery integration is present in the inspected code.
- The direct REST `POST /api/cart/add` validation does not reject non-vegetarian
  dishes for eggetarian users, although the MCP cart and order paths do.
- The 40 sample intent scenarios have not been claimed as evaluated, and no
  evaluation metrics are published.
