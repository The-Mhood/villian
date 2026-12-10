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