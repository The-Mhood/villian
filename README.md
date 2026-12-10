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

Requirements: Node.js 24+, Python 3.12+. FFmpeg/ffprobe are needed for AI video-reference sampling and later video editing.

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

Open http://localhost:3000. Project data defaults to `~/Villian Projects`; set `VILLIAN_HOME` in the API process environment to use another local directory. The workspace supports project create/open/rename, importing source media/reference files, and local reference measurements. Imported originals are stored under each project's `assets/` folder and metadata/blueprints are saved in the versioned `project.json` manifest. Supported import extensions are MP4, MOV, M4V, WebM, MKV, AVI for video and JPG/JPEG, PNG, WebP, TIFF, BMP, HEIC for photos; each upload is limited to 2 GB.\n\n### Optional AI reference interpretation\n\nThe analyzer can optionally use OpenAI vision analysis for semantic photo/video blueprint interpretation. Configure `OPENAI_API_KEY` in the local API process environment (never in the project manifest or source code); `VILLIAN_VISION_MODEL` optionally overrides the default model (`gpt-6-astra`). The UI requires an explicit consent checkbox before sending the imported photo or sampled video frames to OpenAI. Without consent or without a configured key, the local objective-measurement path is used. Video AI sampling requires FFmpeg and ffprobe.\n\nReference URLs are currently saved as project records only; direct platform retrieval is not implemented. VIRALIZE rendering and full timeline editing remain upcoming milestones.

## Documentation

- `docs/PRODUCT_SPEC.md` — product scope and user flows
- `docs/ARCHITECTURE.md` — local-first architecture and VIRALIZE semantics\n- `docs/MILESTONE_4_AGENT_ENGINE.md` — bounded multi-agent editing architecture and acceptance criteria
- `AGENTS.md` — engineering guidelines
