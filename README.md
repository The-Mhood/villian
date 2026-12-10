# Villian

Villian is a local-first viral media analysis and editing application for video and photography. It analyzes reference media, extracts an observable style blueprint, and applies that blueprint to user-owned media through deterministic editing and optional AI-assisted transformations.

## Current release boundary

- Local projects and files only.
- No user accounts, payment options, subscriptions, or general-purpose database.
- Shared viral blueprint foundation for video and photography.
- Video and photo-specific editing/render paths.
- VIRALIZE applies blueprint as the authoritative edit state after creating a recovery snapshot.
- Original files remain untouched by default.

## Run locally (development)

Requirements: Node.js 24+, Python 3.12+, FFmpeg/ffprobe (media engine integration is in progress).

Terminal 1 — local API:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 — workspace:

```bash
npm install
npm run dev
```

Open http://localhost:3000. Project data defaults to `~/Villian Projects`; set `VILLIAN_HOME` to use another local directory. The initial workspace UI is being connected to the project API and media processing services in ongoing implementation batches.

## Documentation

- `docs/PRODUCT_SPEC.md` — product scope and user flows
- `docs/ARCHITECTURE.md` — local-first architecture and VIRALIZE semantics
- `AGENTS.md` — engineering guidelines
