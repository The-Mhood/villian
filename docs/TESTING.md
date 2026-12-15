# Villian test workflow

## Test layers

- **Unit tests (backend):** run from `backend/` with `pytest`. These validate typed schemas, provider selection, planning constraints, media utilities, and deterministic editing logic. Provider requests are mocked so tests do not spend credits.
- **API integration tests (backend):** also run through `pytest` using FastAPI's TestClient. They exercise project persistence, media import/serving, consent and provider configuration boundaries, generation-job state, and API-to-service wiring.
- **Browser end-to-end test:** run from the repository root with `npm run e2e`. Playwright starts the local FastAPI service and Next.js development server, verifies API health, loads the workspace, and checks project create/read/delete persistence through the browser and API.
- **Live AI smoke tests:** these must be opt-in and run against credentials stored only in `backend/.env`. They are separated from CI because they can transfer user media and spend provider credits. Do not paste keys into test arguments or commit them.

## Run the full local test pass

From the repository root:

```bash
npm install
npx playwright install chromium
```

Prepare the backend environment:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Run backend tests:

```bash
cd backend
pytest
```

Run browser E2E from the repository root:

```bash
npm run e2e
```

Playwright starts FastAPI on `127.0.0.1:8010` and Next.js on `127.0.0.1:3010` (separate ports to avoid colliding with other local apps). The backend CORS allowlist includes the E2E frontend origin. The E2E service uses `VILLIAN_E2E_HOME` if set, otherwise `/tmp/villian-e2e-projects`; it is intended for test data, not real project assets. If the servers are already running on these dedicated ports, the local Playwright configuration can reuse them.

## CI

GitHub Actions installs Python backend requirements and Chromium, then runs frontend typecheck/lint, browser E2E, and the production build alongside backend pytest. No live AI provider key is required by CI.
