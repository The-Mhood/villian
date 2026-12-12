# Architecture

## Guiding design

Local-first desktop shell + typed workspace UI + local application service + media processing engine. The core domain must not depend on a cloud account, billing system, or remote database.

## Proposed layers

- **Workspace UI:** unified project workspace with preview, timeline/photo inspector, media bin, and agent chat.
- **Domain:** project, asset, edit state, video/photo blueprint schemas, operations, version snapshots, export profiles.
- **Application services:** project lifecycle, local import, reference analysis orchestration, VIRALIZE application, undo/redo, export orchestration.
- **Local persistence:** project manifest JSON, media and export directories; atomic manifest writes; schema version migrations.
- **Media engines:** FFmpeg for video decode/filter/encode and audio; image engine (Pillow/OpenCV as appropriate) for deterministic photo operations; segmentation/AI adapters for depth-aware edits.
- **AI provider adapters:** interface-driven analysis and transformation; provider selected based on current API capability, privacy, availability, and cost. Local deterministic operations should work without an AI key.
- **Worker:** long-running media tasks execute off UI thread with progress, cancellation, and clear failure states.

## Domain concepts

- `Project`: local id, title, schema version, created/updated timestamps, project paths.
- `Asset`: stable local id, media kind, original path, metadata, derived proxies/cache.
- `Reference`: URL or imported path, provenance/rights note, analyzed blueprint and confidence.
- `Blueprint`: shared metadata plus video-specific or photo-specific target properties.
- `EditState`: ordered edit operations and per-asset settings.
- `Snapshot`: immutable local recovery point for edit state and manifest before VIRALIZE or user-marked checkpoint.
- `RenderJob`: id, output destination, settings, progress, cancellation and result/error.

## VIRALIZE semantics

1. Validate blueprint and target media compatibility.
2. Snapshot current working state.
3. Derive a new authoritative edit state from blueprint + target asset(s); do not append blindly to the prior manual state (avoids stacking transforms on repeated VIRALIZE).
4. Preview and render using actual supported operations.
5. Store result and provenance; allow undo/revert to snapshot.
6. Subsequent manual or agent edits update the same workspace state.

## Storage layout (conceptual)

`Villian Projects/<project>/`
- `project.json` — versioned manifest/edit state
- `assets/originals/` — imported originals (never destructively changed)
- `assets/references/` — locally imported reference assets
- `assets/proxies/` — recreatable preview derivatives
- `snapshots/` — recoverable edit state checkpoints
- `renders/` — user exports
- `cache/` — disposable analysis and processing cache

## Engineering constraints

- Typed schemas at UI/service boundaries.
- Filesystem paths are validated and operations confined to project root.
- Atomic persistence and crash-safe snapshotting.
- Background work has progress/cancel/error reporting.
- No secrets in manifests, logs, or git.
- Test domain operations and persistence independently from AI providers; integration tests exercise real FFmpeg/image processing where installed.
- Keep interfaces modular for a later account/cloud/database phase, but do not implement that phase now.
## Reference-analysis provider boundary

The reference-analysis path has two distinct layers:

- Local measurement (`app/reference_analysis.py`) reports image dimensions/aspect, pixel-derived contrast/saturation, available EXIF values, and video container/stream duration/aspect metadata. It assigns conservative confidence and lists fields it cannot infer.
- Optional semantic vision (`app/ai_reference.py`) uses the OpenAI Responses API with Pydantic-validated structured output for the photo/video blueprint. Video input is a small evenly spaced sample of resized frames, not the complete video stream. Photo payloads are normalized/resized to bounded JPEG dimensions.

Remote vision is inactive unless `OPENAI_API_KEY` is configured in the local API environment and the user explicitly consents in the workspace for that analysis request. The model can be selected through `VILLIAN_VISION_MODEL`; defaults to `gpt-6.2-astra`. Provider provenance is persisted with each reference blueprint. Remote analysis never runs silently as a fallback. Original media remains in local project storage; the provider receives the submitted photo or selected frame samples only after consent.

The semantic vision pass is an analyzer, not the VIRALIZE editing agent. The photo/video VIRALIZE endpoints now consume the blueprint and source-media profile through bounded planners and typed tool executors. Photo edits use Pillow and selectively route content-aware edits to `VILLIAN_IMAGE_EDIT_MODEL` (default `gpt-image-2.6-sunburst`); video edits use allowlisted FFmpeg filters. Optional GPT-6.2 Astra quality reviewers can request one targeted revision; a failed revision falls back to local deterministic operations. Originals are immutable, edit state is replaced only after a recovery snapshot, and snapshot restore is available in the workspace. Live provider requests and actual FFmpeg local encoding still require user-side smoke testing; generative video and full-featured timeline editing remain out of scope for this implementation pass; the first multi-clip video timeline slice (insert, split, reorder, remove, and concatenated export with progress/cancellation) is implemented.



## Manual edit state semantics

Basic manual photo/video controls send complete typed operation lists to local manual-edit endpoints. The first manual pass chooses the current VIRALIZE output as a stable base when the selected source matches, otherwise it uses the immutable source asset. Subsequent manual slider applies reuse that same base and replace the manual plan, so adjustments do not accumulate unintentionally. Each apply snapshots the prior edit state; the output render remains a separate file and the source asset is never overwritten.


## VIRALIZE preflight compatibility service

A compatibility evaluator runs between reference blueprint/source profiling and creative planning. It emits a typed outcome (compatible, compatible_with_limitations, or rejected), requirement findings, evidence, confidence/unknowns, and user-actionable remediation. It evaluates creative objective, usable duration and temporal beats, scene/environment (including indoor/outdoor), subject/action coverage, and relevant audio/content structure. Capture quality is assessed separately as an enhancement path, not a compatibility gate.

The evaluator must be deterministic where metadata/blueprint evidence permits, conservative when attributes are unknown, and configurable rather than relying on a universal duration ratio. A rejected outcome short-circuits plan creation/rendering and leaves the existing edit state untouched. The UI displays the unmet reference requirements and what source media would satisfy them.

A generative coverage planner can suggest creating a missing beat/angle only if the configured provider supports it and the user consents. Generated segments require provenance and continuity/identity review; identity fidelity must never be promised. Generation is not a bypass for fundamental objective, duration, or scene incompatibility. If the required continuity cannot be validated, the insertion (or request) is rejected.


## Reference requirements presentation and assist-first decisions

After blueprint analysis completes, a requirements projection service derives a per-reference checklist and presents it in a persistent workspace side panel before VIRALIZE. It groups attributes by recommended/helpful/essential, provides tolerable ranges and rationale, marks whether each attribute is already present, can be enhanced/adapted, or requires additional source footage, and exposes confidence/unknown values. The checklist is recomputed for the selected source asset.

Compatibility outcomes should favor ready or ready-with-adaptations. The preflight engine should use adaptive edit strategies for ordinary mismatches (duration trimming/pacing, setting where nonessential, capture quality, framing, lighting, sound, and nonessential beats) and only soft-stop for genuinely essential missing content. Hard rejection is reserved for fundamental infeasibility, and the UI must give specific remediation. This assist-first policy is a domain rule enforced in the service and covered by tests, not merely UI copy.


## Full-fidelity reference execution and generated coverage

Extend the video blueprint/planning domain to represent reference-informed shot grammar and quality dimensions, including shot scale/angle/perspective, camera movement, focus/depth, subject/action beats, spatial and temporal continuity, framing, lighting/shadows, motion/physics, color/texture, edit rhythm/transitions, captions, and audio layers/synchronization. For each dimension preserve its source evidence, confidence, and state (observed, inferred, transformable, generatable, unknown, unsupported); distinguish planner intent from verified render result.

A generated coverage adapter may produce missing angles/inserts only when provider capability, user consent, and applicable permissions exist. The generated-shot validator should assess realism and integration across temporal stability, motion/physics, perspective, camera characteristics, lighting direction/shadows, exposure, color/texture/detail, scene continuity, subject/identity continuity, and audio sync. Do not assert exact identity fidelity. Preserve provenance per generated segment and surface its disclosure in the workspace/export metadata where supported. Prefer real source coverage and deterministic enhancement when adequate. If a generated essential beat fails confidence thresholds, omit it and surface a clear limitation/remedy instead of presenting it as authentic footage. Keep these checks modular and provider-agnostic; absence of a capable video-generation provider must be explicit, never simulated.


## Implemented compatibility preflight boundary

The requirements API composes reference-derived guidance with a source ffprobe profile and a conservative evaluator. The initial evaluator uses only duration metadata: ratio <0.35 for target duration >=60s yields a soft stop, ratio <0.83 yields adapt, and sufficient ratio yields proceed; absent profile yields needs_source_measurement. The VIRALIZE route runs the evaluator immediately before processing, rejects only the soft-stop state with HTTP 409 and a remedy, and attaches adaptive guidance to blueprint limitations. UI state is keyed by both selected reference and selected source so stale results are not presented as current.

Video vision schema/prompt was expanded to request objective, scene setting, ordered content beats, visible subject actions, camera angles/scales, camera movement, and visual-realism observations from sampled reference frames. These dimensions are projected into the panel. With explicit consent, the requirements endpoint analyzes source frames and calls a structured AI blueprint comparator; high-confidence fundamental mismatch can yield soft_stop, adapt/uncertain recommendations stay assist-first. Without consent, semantic source matching is explicitly unassessed. Fine-grained shot-level alignment and camera coverage validation remain unimplemented. Provider-specific video generation and its realism/identity/continuity validator are still not wired into execution.


## Semantic preflight cache integrity

A consented semantic review is stored locally on the analyzed reference record, keyed by the selected source asset ID and a SHA-256 fingerprint of the parsed reference blueprint. VIRALIZE reuses the cache only when both keys still match; otherwise it re-runs consented source analysis and comparison. This keeps the backend decision authoritative and avoids trusting a UI-only soft-stop state. Cache content is a structured compatibility review, not source media.


### Shot-sequence analysis representation

The video vision sampler returns each extracted frame with its sample timestamp. The blueprint's optional shot_sequence records per-sample shot scale, camera angle/movement, visible action, scene setting, lighting, composition/continuity notes, and confidence. Sample times label observations, not inferred cut starts. The checklist formats these records into human-readable camera coverage expectations. This improves the reference's shot grammar representation but does not yet provide source shot-by-shot alignment or a provider-backed generated-shot render path.


## Provider-neutral video generation contract and Higgsfield adapter

`app/video_generation.py` defines typed generation request/job/capability models and the provider protocol. The Higgsfield adapter (`app/higgsfield_video_generation.py`) now implements asynchronous Seedance 2.5 text-to-video and single-image-to-video submission, signed reference-image upload, status polling, terminal-state mapping, and secure output URL handoff for local asset download. The provider reports unsupported video-to-video, multi-reference, and camera-control capabilities explicitly; no output is fabricated.

The adapter is selected as the default only when a local Higgsfield credential is configured (`HF_API_KEY`, or `HF_API_KEY_ID` plus `HF_API_KEY_SECRET`); otherwise the offline placeholder remains active. xAI Imagine remains an explicit alternate provider. Credentials stay in local environment configuration, and UI submission requires consent because provider calls incur charges. Contract tests mock remote HTTP calls; live account/model availability, real upload/generation, download, and packaged desktop behavior still require local smoke testing. Provider pricing/model support may change and should be rechecked against the account catalog before release.

The video edit planner now consumes the reference blueprint's ordered `shot_sequence` and timestamped source-frame samples. Its prompt treats reference samples as camera/beat coverage guidance, explicitly distinguishes these deterministic edit operations from generation, and records limitations when the source cannot provide missing coverage. This is planner context only: actual shot generation, source/reference temporal alignment, and final continuity validation remain future work.


## Desktop packaging

The desktop wrapper is Tauri v2. The Next.js frontend is emitted as a static export into `out/`; Tauri launches a PyInstaller-built local FastAPI sidecar on loopback port 8000 and waits for `/api/health` before the workspace is shown. The sidecar process is terminated when the desktop app exits. Local project data remains filesystem manifests/folders. FFmpeg/ffprobe are currently host dependencies discovered from standard Homebrew paths or explicit local env settings; they are not redistributed in the DMG.
