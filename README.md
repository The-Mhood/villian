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

Requirements: Node.js 24+, Python 3.12+. FFmpeg/ffprobe are required for video-reference analysis and video VIRALIZE rendering.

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

Open http://localhost:3000. Project data defaults to `~/Villian Projects`; set `VILLIAN_HOME` in the API process environment to use another local directory. The workspace supports project create/open/rename, importing source media/reference files, and local reference measurements. Imported originals are stored under each project's `assets/` folder and metadata/blueprints are saved in the versioned `project.json` manifest. Supported import extensions are MP4, MOV, M4V, WebM, MKV, AVI for video and JPG/JPEG, PNG, WebP, TIFF, BMP, HEIC for photos; each upload is limited to 2 GB.\n\n### Optional AI reference interpretation\n\nThe analyzer can optionally use OpenAI vision analysis for semantic photo/video blueprint interpretation. Copy `backend/.env.example` to `backend/.env` and set `OPENAI_API_KEY` there (the `.env` file is gitignored; never commit or paste the key into chat). `VILLIAN_VISION_MODEL` optionally overrides the default model (`gpt-6.2-astra`). The backend loads this local file at startup. The UI requires explicit consent before sending an imported reference photo or sampled video frames to OpenAI. Without consent or without a configured key, the local objective-measurement path is used. Video AI sampling requires FFmpeg and ffprobe.\n\nFor photo VIRALIZE, the same local API key enables the optional creative planner and quality reviewer. `VILLIAN_AGENT_MODEL` and `VILLIAN_QC_MODEL` optionally override their model selections. `VILLIAN_IMAGE_EDIT_MODEL` optionally selects the image-edit model (default `gpt-image-2.6-sunburst`), and it is invoked only if the planner calls for a narrowly scoped generative edit. The photo and video planners are limited to typed, allowlisted operations; the reviewer can request one targeted revision, and a failed review falls back to conservative local edits. The consent checkbox explains when the source/intermediate photo is sent to OpenAI's image-edit model. The sample local config is `backend/.env.example`. Video generation uses the local Higgsfield API credential (`HF_API_KEY`, or `HF_API_KEY_ID` + `HF_API_KEY_SECRET`) by default; configure the model route with `VILLIAN_HIGGSFIELD_VIDEO_MODEL`. Text-to-video and image-to-video jobs are submitted asynchronously, then downloaded into local project assets. The legacy xAI video adapter remains available by explicitly setting `VILLIAN_VIDEO_GENERATION_PROVIDER=xai`.\n\n\nVideo VIRALIZE uses FFmpeg for trim, crop/resize, exposure/color/sharpness, frame-rate and audio-level/fade operations. Its optional multimodal planner/reviewer receives sampled frames only after explicit consent; audio content stays local. The video pipeline also saves a recovery snapshot.\n\nThe workspace now also has inline original/render previews and manual sliders for photo/video (exposure, contrast, saturation, sharpness, centered crop zoom; photo rotation; video trim, audio volume/fade). Manual edits reapply from a stable base and save recovery snapshots. Reference URLs are currently saved as project records only; direct platform retrieval is not implemented. Photo and video VIRALIZE engines plus these basic manual controls are implemented. The workspace includes a consent-gated targeted editing-agent panel and a source-video timeline scrubber with trim-range visualization. The local multi-clip timeline now supports inserting source segments, splitting at a segment playhead, reordering, removing, saving the sequence in the local project manifest, and rendering a concatenated MP4 with source-integrity and full-decode checks. Timeline render currently requires clips to share the same audio-presence layout and normalizes output to the first clip's canvas and frame rate. Drag-and-drop editing, transitions, per-clip effects/volume controls, advanced interactive framing, desktop packaging remains upcoming; social account management is outside the current local-only release.

## Documentation

- `docs/VISUAL_IDENTITY.md` — crimson-led brand system and Jade Dream usage rules
- `docs/PRODUCT_SPEC.md` — product scope and user flows
- `docs/ARCHITECTURE.md` — local-first architecture and VIRALIZE semantics\n- `docs/MILESTONE_4_AGENT_ENGINE.md` — bounded multi-agent editing architecture and acceptance criteria
- `AGENTS.md` — engineering guidelines


Timeline rendering now runs as a local background job with stage/progress polling and a Cancel action. The job registry and its bounded recent history are in the local API process memory only; project files remain in the local manifest/folders, and no user account or general-purpose database is introduced. Cancellation terminates the active FFmpeg process, removes partial render output, and leaves the project's edit state unchanged.


## macOS Desktop App

Villian now has a Tauri v2 desktop packaging path for Apple Silicon Macs. It builds a local FastAPI/Python sidecar with PyInstaller and serves the Next.js static frontend in a native window.

See [docs/DESKTOP_MACOS.md](docs/DESKTOP_MACOS.md) for prerequisites, `npm run desktop:dev`, `npm run desktop:build`, local API-key configuration, and current distribution caveats. The desktop build currently expects FFmpeg/ffprobe installed via Homebrew; the generated DMG is not signed or notarized yet.
