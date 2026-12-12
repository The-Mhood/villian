# Milestone 4 — VIRALIZE Agent Engine Design

This milestone implements a bounded, tool-using editing agent. The reference vision analyzer from Milestone 3 supplies a blueprint; it is not itself the editing agent.

## Agent topology

The first implementation uses one orchestrator with specialized roles implemented as prompt/configuration + typed functions. Roles do not require separate model instances by default.

1. **Orchestrator** — owns the run lifecycle, loads project/reference/source context, selects steps, enforces budgets and routes calls.
2. **Media profiler** — extracts source media metadata and a target compatibility profile.
3. **Creative planner** — maps the reference blueprint onto the source profile and returns a typed edit plan with per-operation rationale, confidence, and constraints.
4. **Tool executor** — validates and executes supported deterministic operations; delegates only explicitly selected generative operations to provider adapters.
5. **Quality evaluator** — compares result metrics and preview against plan constraints; requests narrowly scoped revisions, not whole-output regeneration.

## Bounded execution contract

- One VIRALIZE run has a stable ID, explicit state, progress events, cancellation, and persisted error detail.
- Plan operations are validated against a strict allowlist and media kind. The model cannot pass shell commands, arbitrary file paths, or raw FFmpeg filter strings.
- Initial revision loop is bounded to one targeted revision (two plan attempts total). No open-ended autonomous execution.
- Model-generated values are suggestions; deterministic constraints clamp/validate values and report unsupported edits.
- User media originals are immutable. Create a recovery snapshot before replacing working edit state.
- Repeated VIRALIZE derives a fresh authoritative state from the blueprint/source rather than appending transforms to the prior VIRALIZE state.
- Every applied operation stores source, parameters, result, provider, and any user-approved generation provenance.

## Initial tool scope

### Photo
- Deterministic: crop/resize, rotation, exposure/brightness, contrast, saturation, white balance where supported, sharpening, overlays.
- Selective AI: object/scene edits, subject/background separation, or content synthesis only when the planner flags a concrete requirement and the user has enabled a provider.
- Quality gates: output dimensions/aspect, source identity preservation, face/subject region integrity when measurable, clipping, artifact/edge checks, and plan adherence.

### Video
- Deterministic: probe, trim/split/reorder, crop/scale, color adjustments, basic text/caption overlays, audio trim/volume/fades, export.
- Selective AI: generative video/image edits remain provider adapters, not a default operation.
- Quality gates: frame rate/duration/aspect, no accidental black/frozen segments, audio continuity, transition/cut plan checks, and visual consistency on sampled frames.

## First release boundaries

- No social account integrations, publishing/scheduling, account analytics, or subscription logic in this milestone.
- No generic “prompt to video” default.
- Provider calls require explicit disclosure/consent and secrets from environment or OS secure storage.
- Each action must be inspectable and reversible; agent chat edits only a targeted part of the edit state.

## Acceptance criteria

- VIRALIZE creates a recovery snapshot and a validated typed plan.
- At least one real deterministic photo operation executes end-to-end and produces a preview/output file.
- Video path has real media probing and at least a basic supported filter/export path.
- Unsupported/generative steps are reported accurately rather than mocked.
- Tests cover planning schema, allowlist enforcement, snapshot/revert, operation application, error handling, and output persistence.
- The workflow has bounded revisions and leaves the project consistent on cancellation/failure.



## Current implementation status (December 2026)

Photo and video VIRALIZE paths are implemented and covered by backend tests:

- Photo: local objective metrics inform a conservative planner; consented OpenAI planning can choose typed deterministic operations or one narrowly scoped GPT Image edit. Pillow applies deterministic operations without changing the original.
- Video: a consented multimodal planner interprets sampled source frames and returns typed FFmpeg operations (trim, crop/resize, exposure/color/sharpness, frame rate, audio volume/fades). Audio content remains local; audio stream presence is measured.
- Both modes save a recovery snapshot before edit-state replacement and expose a workspace restore action.
- Independent OpenAI quality reviewers assess photo realism/identity/plan adherence and video visual/motion/plan adherence. Each can request one targeted revision; if the revised candidate still fails, Villian falls back to conservative local operations instead of shipping the rejected AI candidate.
- Output checks include full decode, source-file integrity, output resolution/duration/frame rate, audio presence, luminance and clipping metrics where applicable.

Validation caveat: CI exercises the photo transformations with Pillow, but the OpenAI planner/reviewer/image-edit calls are mocked. Video integration tests mock FFmpeg/ffprobe subprocess execution; actual local encoding and live provider calls still need a Mac smoke test with the locally configured API key.

Video generation is now wired through a provider-neutral adapter contract with a Higgsfield Seedance 2.5 implementation for consented text-to-video and single-image-to-video jobs. Submission, signed image upload, async status polling, and output URL mapping are covered by mocked adapter tests; xAI Imagine remains an explicit alternate provider. CI validates adapter contracts but does not spend provider credits. Live API calls, generated asset download and local timeline insertion still require a Mac smoke test with locally configured credentials. Remaining engine follow-ups include richer per-shot continuity/realism validation and broader timeline editing integration.


## Multi-clip timeline implementation slice

The workspace now supports inserting source segments, splitting a selected segment at its playhead, moving segments up/down, removing segments, saving the ordered sequence into the local project manifest, and rendering a concatenated MP4 with FFmpeg. The render path validates source-local ranges, normalizes clips to the first clip's output canvas and frame rate, verifies full output decode/duration, checks source-original integrity, and snapshots the previous edit state. Backend tests cover request validation, asset resolution/order, filter graph generation, persistence, and integrity checks.

Current renderer normalizes audio-bearing clips to stereo 48 kHz and synthesizes matching silence for silent clips when the sequence contains audio, so mixed audio layouts are supported. All-silent sequences remain audio-free. Drag-and-drop reordering is implemented in the workspace and persists the ordered sequence locally. Per-clip audio volume, audio fade-in/fade-out, and video fade-to-black are now implemented as persisted timeline controls. The fade-to-black creates a simple visual transition into the next clip (or end card); Hard cuts and clip-to-clip video/audio crossfades are now supported, with bounded transition durations. Per-clip color/effects and a real local FFmpeg smoke test on the target Mac remain follow-up tasks.


## Render job progress and cancellation

Timeline rendering is submitted as an asynchronous local API job. The in-memory job record reports queued/running/cancelling/completed/failed/cancelled states, stage, progress percentage, message, result, and error. FFmpeg emits progress records while rendering and while full output decode is verified; the user may cancel during either process. The process is terminated, partial temporary output is removed, and the project edit state is only committed after successful output verification and a concurrent-edit check. Recent job history is bounded and process-local; no database/account integration is required. Tests cover asynchronous completion, cancel request handling, cancellation cleanup, and project-state preservation.
