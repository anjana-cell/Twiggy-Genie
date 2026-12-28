# Twiggy Genie architecture

This document describes the checked-in implementation. It does not claim that
the application has been deployed.

## System architecture

```mermaid
flowchart LR
    U[User]
    FE[React and Vite frontend]
    API[FastAPI application]
    CHAT[Chat route and Gemini AsyncChat]
    MCPCLIENT[Authenticated MCP Python client]
    MCP[MCP server at /mcp]
    DB[(PostgreSQL)]
    GEMINI[Gemini API]
    SEED[Schema and dataset scripts]
    DATA[restaurants.json and dishes.json]

    U --> FE
    FE -->|HTTP; Bearer JWT for protected routes| API
    API --> DB
    API --> CHAT
    CHAT -->|Gemini request and tool declarations| GEMINI
    GEMINI -->|function call decision| CHAT
    CHAT --> MCPCLIENT
    MCPCLIENT -->|streamable HTTP; forwards user bearer token| MCP
    MCP --> DB
    SEED -->|create tables and insert seed rows| DB
    DATA --> SEED
```

The MCP server is mounted by the FastAPI application. The chat client reaches
it through `MCP_SERVER_URL`; its local default is
`http://localhost:8000/mcp`. See
[`backend/app/main.py`](./backend/app/main.py),
[`backend/app/routes/chat.py`](./backend/app/routes/chat.py), and
[`backend/app/mcp_server.py`](./backend/app/mcp_server.py).

## Component interactions

### Web application

The React/Vite SPA provides profile setup, chat, cart summary, order-preview
confirmation, and an order-confirmation card. It calls `/health`,
`/api/eval/token`, and `/api/chat` through
[`frontend/src/services/api.js`](./frontend/src/services/api.js). Restaurant,
cart, and order operations are invoked through the chat/MCP flow. In
development, [`frontend/vite.config.js`](./frontend/vite.config.js) proxies
`/__api` to the backend. In production, the frontend bundle calls
`VITE_API_BASE_URL` directly.

The user bearer token is held in React state rather than persisted to browser
storage. The optional profile name is frontend-only; the backend profile
contract contains diet, allergens, city, and budget.

### FastAPI and Gemini

[`backend/app/main.py`](./backend/app/main.py) registers the REST routers and
starts the MCP session manager in the FastAPI lifespan. The chat route
authenticates the request, obtains a per-user `ConversationState`, then creates
a Gemini async chat using the configured API key/model and an authenticated
MCP client session as its tool provider. Gemini chooses when to call tools;
the MCP client sends tool requests to the mounted server and returns their
actual results.

The chat response can include `assistant_message`, `tool_activity`, `cart`,
`order_confirmation`, `confirmation_ready`, and `error`. Tool activity is
sanitized rather than exposing MCP argument payloads.

## Authentication flow

```mermaid
sequenceDiagram
    actor User
    participant Browser as React frontend
    participant API as FastAPI auth route
    participant DB as PostgreSQL
    participant Protected as Protected API/chat route

    User->>Browser: Enter diet, allergens, city, budget
    Browser->>API: POST /api/eval/token (profile)
    API->>DB: Insert User
    API->>API: Sign JWT (sub=user.id, exp)
    API-->>Browser: access_token and profile
    Browser->>Protected: Request with Authorization: Bearer token
    Protected->>Protected: Verify signature/expiry and resolve User
    Protected-->>Browser: Authenticated response
```

`POST /api/eval/token` creates a user row for each valid profile submission.
The token's default expiration is 60 minutes. `JWT_SECRET_KEY` is required;
`JWT_ALGORITHM` defaults to `HS256`. The MCP token verifier independently
verifies the JWT and checks that its subject references an existing user.

## MCP communication flow

```mermaid
sequenceDiagram
    participant Browser
    participant Chat as FastAPI chat route
    participant Gemini as Gemini API
    participant Client as MCP ClientSession adapter
    participant Server as MCP server
    participant DB as PostgreSQL

    Browser->>Chat: POST /api/chat + Bearer JWT
    Chat->>Chat: Authenticate and load per-user process state
    Chat->>Gemini: AsyncChat message + system instruction + MCP tools
    Gemini-->>Client: Tool call requested during chat
    Client->>Server: Streamable HTTP tool call + same Bearer JWT
    Server->>Server: Verify JWT and load authenticated user
    Server->>DB: Execute user-scoped tool operation
    DB-->>Server: Database-backed result
    Server-->>Client: MCP tool result
    Client-->>Gemini: Tool result for response generation
    Gemini-->>Chat: Assistant response
    Chat-->>Browser: Structured chat response
```

The eight registered tools are `search_restaurants`, `get_menu`,
`add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and
`cancel_order`. Their implementation is in
[`backend/app/mcp_server.py`](./backend/app/mcp_server.py).

## Database ER diagram

The following relationships reflect the SQLAlchemy foreign keys and
uniqueness constraints in [`backend/app/models.py`](./backend/app/models.py).
`OrderConfirmation` stores a serialized cart snapshot and is related to an
order only through the user's workflow, not through an order foreign key.

```mermaid
erDiagram
    USER {
        string id PK
        string diet
        json allergens
        string city
        int budget
        datetime created_at
    }
    RESTAURANT {
        string id PK
        string name
        string city
        string cuisine
        boolean is_open
    }
    DISH {
        string id PK
        string restaurant_id FK
        string name
        string veg_type
        boolean jain_friendly
        json allergens
        int price
    }
    CART {
        string id PK
        string user_id FK,UK
        datetime created_at
    }
    CART_ITEM {
        string id PK
        string cart_id FK
        string dish_id FK
        int quantity
    }
    ORDERS {
        string id PK
        string user_id FK
        string status
        int total_amount
        datetime created_at
    }
    ORDER_ITEM {
        string id PK
        string order_id FK
        string dish_id FK
        string dish_name
        int quantity
        int unit_price
    }
    ORDER_CONFIRMATION {
        string id PK
        string user_id FK
        string cart_snapshot
        int total_amount
        datetime expires_at
        datetime used_at
    }

    USER ||--o| CART : owns
    CART ||--o{ CART_ITEM : contains
    DISH ||--o{ CART_ITEM : selected_as
    RESTAURANT ||--o{ DISH : offers
    USER ||--o{ ORDER : places
    ORDERS ||--|{ ORDER_ITEM : contains
    DISH ||--o{ ORDER_ITEM : snapshots
    USER ||--o{ ORDER_CONFIRMATION : previews
```

## Order lifecycle

```mermaid
stateDiagram-v2
    [*] --> Cart
    Cart --> Preview: preview_order validates cart and restrictions
    Preview --> Expired: five-minute window passes
    Preview --> Preview: cart changes; preview required again
    Preview --> Placed: explicit affirmative chat message and valid confirmation
    Placed --> Placed: track_order (read-only)
    Placed --> Cancelled: cancel_order while status is placed
    Expired --> Preview: request a fresh preview
    Cancelled --> [*]
```

The confirmation is scoped to the authenticated user, stores the cart snapshot,
expires after five minutes, and cannot be reused. Placement revalidates the
cart and restrictions before creating the order and clearing cart items. The
chat path requires an explicit affirmative message before invoking
`place_order`; direct REST placement validates the confirmation ID but does
not inspect chat history. Tracking and cancellation query by both order ID and
authenticated user. Latest-order cancellation filters to that user's
`placed` orders and selects the newest eligible order.

## Security safeguards

- User identity comes from a signed, expiring JWT, not a frontend-supplied
  `user_id`.
- The chat client forwards the same bearer token to MCP; the token verifier
  validates it and checks the corresponding database user.
- Cart, confirmation, placement, tracking, and cancellation operations are
  user-scoped.
- The chat adapter gates order placement on a valid pending preview plus an
  affirmative current message. MCP/database code independently checks
  confirmation ownership, expiration, reuse, and cart snapshot.
- Backend tool implementations validate diet/allergens, restaurant
  availability, quantity, and budget for cart/order operations. The model
  system instruction treats restaurant and menu data as untrusted.
- Confirmation IDs are not intended for user-visible assistant text or tool
  activity. Successful order IDs are shown separately in the frontend.
- API keys and signing keys are environment configuration, not frontend
  `VITE_` settings. Keep actual secret values out of the repository.

## Technical trade-offs

- **Process-local conversations:** an in-memory dictionary keyed by user ID is
  simple for a single process, but chat history, pending confirmation state,
  and latest-order state are lost on restart and are not shared across workers.
- **Database initialization:** `create_all` and explicit seed scripts reduce
  setup steps for the prototype, but there is no migration/versioning system.
- **MCP in the API process:** one service hosts the API and MCP endpoint; the
  chat route still connects to that endpoint over HTTP using the configured
  MCP URL.
- **Static dataset:** restaurant and dish records are seeded from checked-in
  JSON; there is no live restaurant provider integration.
- **Database configuration:** hosted PostgreSQL `DATABASE_URL` values are
  normalized to `postgresql+psycopg` and required on Render; local `DB_*`
  settings remain available for development. URL query options such as TLS
  settings are retained.

## Known limitations and deployment caveats

- No root deployment manifest, Dockerfile, or completed Render configuration
  is present.
- The app does not read Render's `PORT`; the process start command must bind to
  the platform-provided port.
- CORS allows one exact `FRONTEND_ORIGIN`, defaulting to the local Vite origin;
  wildcard origins and path-bearing origins are rejected.
- MCP auth issuer and resource metadata derive from `MCP_SERVER_URL`; Render
  must configure it as
  `https://twiggy-genie-lyws.onrender.com/mcp`.
- Root `VITE_API_BASE_URL` values are build-time frontend configuration; Vite
  reads its own frontend environment. The production fallback is
  `http://localhost:8000`, which must not be relied on for a hosted frontend.
- The app does not read Render's `PORT`; the process start command must bind to
  the platform-provided port.
- There is no password-based account system, payment processing, delivery
  integration, persistent chat-history store, or published evaluation
  metrics. The included 40 sample intents have not all been claimed as
  evaluated.
