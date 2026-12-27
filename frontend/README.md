# Twiggy Genie frontend

React and Vite frontend for the Twiggy Genie food-ordering assistant.

## Run locally

Install the frontend dependencies and start the development server:

```powershell
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).
The development server proxies API requests to `http://localhost:8000`.

The backend must be running with its database and Gemini configuration:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

## API URL

Copy `.env.example` to `.env` to override the API base URL:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

In development, Vite proxies requests through the configured URL to avoid
browser CORS issues. Production builds call the configured URL directly, so
the deployed backend must allow the frontend origin.

No API key or backend secret belongs in a `VITE_` variable. The user bearer
token is kept only in the running React application state.

## Build and preview

```powershell
npm run build
npm run preview
```

The profile form creates a session through `POST /api/eval/token`. Chat,
restaurant/menu lookup, cart, preview, and order actions are handled by the
authenticated backend; the frontend does not contain sample restaurant or
order data.
