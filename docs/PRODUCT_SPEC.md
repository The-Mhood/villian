# Product Specification

## Current release boundary

Villian is a functional desktop-oriented local-first media editor. All project assets, references, edit decisions, history snapshots, and rendered outputs stay on the user's system by default. This release excludes user accounts, payments, subscriptions, remote project databases, and multi-user collaboration.

### Implemented baseline (current code state)
- Local project/media/reference persistence, structured reference blueprints, photo and video VIRALIZE endpoints, and recovery snapshot restore.
- Photo path: deterministic Pillow operations, optional consented GPT Image content-aware edits, and a bounded GPT-6.2 Astra quality-review/revision loop with local fallback.
- Video path: typed FFmpeg trim/crop/resize/color/frame-rate/audio-volume/fade operations, optional consented sampled-frame planning/review, and local fallback. Audio content remains local; the current QC only verifies audio-stream retention.
- Workspace inline source/render previews and manual sliders (exposure, contrast, saturation, sharpness, centered crop zoom; photo rotation; video trim, volume/fade). Manual changes reapply from a stable base rather than stacking and create recovery snapshots.

Not implemented yet: integrated agent chat, full photo/video timeline controls, advanced interactive framing/position/overlay controls, richer asynchronous progress/cancellation, desktop packaging, and social account features. These remain the target scope below rather than claims about the current build.

## Core experience

One workspace contains media preview, timeline/photo controls, a media bin, edit controls, and an integrated agent chat. Avoid separate editor pages or a prompt-only interface.

### Video reference workflow
1. User provides a supported reference URL or imports a reference file.
2. Analyzer extracts an observable Video Viral Blueprint: pacing/cuts, framing, lens-like look, focus/depth, motion, lighting, exposure, color, detail/quality, captions, transitions, and audio attributes when available.
3. User imports their own source video(s).
4. VIRALIZE applies the reference blueprint to the working edit, superseding the current manual edit configuration. Before doing so, preserve a local recoverable snapshot.
5. Render/export; user may continue direct timeline editing or agent-directed refinement in the same workspace.

### Photo reference workflow
1. User provides a supported reference URL or imports an image.
2. Analyzer extracts a Photo Viral Blueprint: composition/crop, perspective, focal-length/lens look, zoom, focus, depth of field/bokeh, subject separation, lighting, exposure, white balance, color grade, contrast, sharpness, texture, and resolution characteristics.
3. User imports photo(s), and VIRALIZE applies blueprint qualities using available image processing or AI transformation.
4. Output remains editable in the same workspace; manual changes persist and can be followed by agent refinements.

## Blueprint semantics

Blueprints capture measurable/observable creative characteristics, not proprietary platform ranking signals. Never promise virality. A blueprint should distinguish:
- target attributes and desired values/ranges;
- source-observed attributes;
- transformations supported deterministically;
- transformations requiring AI generation/inference;
- confidence and known limitations.

A simulated lens/focal length look is not equivalent to changing the physical lens used at capture. Likewise, inferred camera settings should be labeled estimates. If a source image lacks data needed for a faithful transformation (e.g. subject/background separation), attempt supported segmentation or generative methods and communicate quality limits.

## Workspace capabilities

### Shared
- Import/add/remove/reorder media; project save/open/rename/delete.
- Preview, playback, undo/redo, timeline zoom/snap where relevant.
- Agent chat can request edits, but direct editing remains first-class.
- Local version snapshots and reversible VIRALIZE operation.
- Export with settings appropriate to video or image.

### Video manual editing
- Trim, split, delete, reorder clips; add media.
- Audio insert/trim, volume, mute, fades.
- Text overlays with basic typography controls.
- Crop, resize, position; brightness/contrast/color controls.
- Playback and timeline controls.

### Photo manual editing
- Crop, rotate, resize, reposition, zoom.
- Exposure/brightness, contrast, highlights/shadows, white balance, saturation/color grading.
- Focus simulation, background blur/bokeh, subject separation where supported.
- Sharpen/detail and text/overlay basics.
- Lens-look presets/simulation; disclose limitations.

## Local persistence

Use filesystem-based project folders and a small local project manifest (JSON) rather than a general-purpose database. Store source/reference media, edit state, snapshots, cache, and exports in a clear project structure. Include safe writes, path validation, and project versioning/migration. Never overwrite originals by default.

## Privacy and integrations

- Local processing is preferred.
- If AI analysis/transformation requires a remote provider, make it opt-in/configurable, explain what file or derived data is sent, and keep credentials in environment variables or OS secure storage—not project files or source control.
- Reference URL acquisition can be restricted by platforms. Offer local import fallback and respect terms, rights, and access controls.

## MVP acceptance

A user can launch the app, create/open a local project, import a reference and their media, analyze the reference into a structured blueprint, apply supported transformations, manually refine, save/reopen, and export an actual result. Core actions must be wired and tests cover persistence, blueprint schema, editing state, and render pipeline. Unsupported provider features are clearly reported, not mocked.