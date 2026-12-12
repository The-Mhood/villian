# Product Specification

## Current release boundary

Villian is a functional desktop-oriented local-first media editor. All project assets, references, edit decisions, history snapshots, and rendered outputs stay on the user's system by default. This release excludes user accounts, payments, subscriptions, remote project databases, and multi-user collaboration.

### Implemented baseline (current code state)
- Local project/media/reference persistence, structured reference blueprints, photo and video VIRALIZE endpoints, and recovery snapshot restore.
- Photo path: deterministic Pillow operations, optional consented GPT Image content-aware edits, and a bounded GPT-6.2 Astra quality-review/revision loop with local fallback.
- Video path: typed FFmpeg trim/crop/resize/color/frame-rate/audio-volume/fade operations, optional consented sampled-frame planning/review, and local fallback. Audio content remains local; the current QC only verifies audio-stream retention.
- Workspace inline source/render previews and manual sliders (exposure, contrast, saturation, sharpness, centered crop zoom; photo rotation; video trim, volume/fade). Manual changes reapply from a stable base rather than stacking and create recovery snapshots.

Implemented in the current workspace: a consent-gated targeted editing-agent panel with result preview and recovery restore; source-video timeline scrubber; and local multi-clip video timeline operations (insert, split at playhead, reorder, remove, save, and actual FFmpeg concat render, including mixed audio/silent segments via silence synthesis). Timeline renders report progress through asynchronous local jobs and can be cancelled; successful outputs are fully decoded and source originals are checked. Still not implemented: a multi-clip photo timeline, drag-and-drop video timeline, transitions, per-clip effects/audio controls, advanced interactive framing/position/overlay controls, desktop code signing/notarization, and social account features (outside this local-only release). A Tauri macOS packaging path now exists, with the desktop artifact currently unsigned/notarized.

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

## VIRALIZE compatibility gate (required before editing)

VIRALIZE is reference-guided editing, not a one-click universal style filter or a fixed template. Before it creates an edit plan or starts rendering, it must compare the reference blueprint with the user's source media and decide whether the source is a viable match for the reference's creative objective and structural requirements.

### Compatibility dimensions

The preflight evaluator must assess, at minimum:
- **Creative objective and content intent:** what the reference is trying to accomplish (e.g. talking-head explanation, interview/podcast excerpt, product showcase, outdoor action sequence, narrative scene) and whether the source has compatible subject matter and intent.
- **Duration and temporal structure:** reference duration, source duration, expected usable source duration after trims, cut/clip density, pacing, and whether requested sequences/timing can be assembled from available footage. A short source must not be approved for a substantially longer reference format merely because VIRALIZE can add transitions or duplicate footage. Example: a 30-second source is not sufficient for a 2-minute reference whose structure requires distinct timed clips and sustained content.
- **Scene/environment compatibility:** indoor/outdoor, setting, scene type, and required visual context. An indoor source is not a valid match for an outdoor reference when the outdoor environment is integral to the reference's objective; color grading alone cannot resolve that mismatch.
- **Subject/action coverage:** required subjects, actions, camera angles, beats, and scene changes versus what is present in the source. Determine which requirements are directly present, inferable, editable, or absent.
- **Audio/content structure:** speech/music/ambient sound needs, dialogue continuity, and required audio beats where relevant. Never claim audio matching from stream-presence checks alone.

### Decision and user feedback

The evaluator returns a typed decision: **compatible**, **compatible with limitations**, or **rejected**. A rejection happens before rendering and must explain, in plain language:
1. which requirements the reference entails;
2. which source-media properties fail or are missing;
3. what the user needs to provide or change (e.g. longer footage, an outdoor source, footage with the needed action/subject, or a source aligned to the reference's purpose).

Do not silently proceed with an incompatible source, fabricate a successful match, or present a generic error. Limitations and confidence must be visible in the workspace. User-facing requirements should be specific and actionable, not merely a score.

### Generative coverage and identity constraints

Generative scene/shot insertion may be proposed when a reference contains a needed beat or angle absent from the supplied footage, but it is not an automatic loophole for failed compatibility. It requires a capable configured provider, explicit user consent, a clearly identified generated segment, and review of continuity with the source (including subject identity when a real person is depicted). The system must not promise that a generated shot will depict the exact same person faithfully. If identity/scene continuity cannot meet the required confidence or quality threshold, reject that insertion or the overall VIRALIZE request and explain the unmet requirement. Preserve source footage and disclose generated content/provenance.

### Camera quality is not a compatibility rejection dimension

Low capture quality (resolution, noise, exposure, focus) is a quality-enhancement concern, not a reason by itself to reject an otherwise compatible source. VIRALIZE should apply available enhancement and disclose limitations. This does not mean enhancement can recover details that were never captured or guarantee professional-quality output.

### Engineering requirements

- Implement preflight as a distinct, testable service/schema boundary before planning and rendering.
- Compatibility decisions must be grounded in measured media metadata and blueprint attributes; use confidence/unknown values when analysis cannot establish a property.
- Keep thresholds configurable and explain them; avoid a single duration-ratio rule that rejects valid shorter edits or approves impossible longer ones.
- Rejected preflight requests must not create render outputs or replace edit state. Preserve the user's current state.
- Cover duration insufficiency, objective mismatch, indoor/outdoor mismatch, unknown metadata, limitation decisions, and generated-coverage/identity constraints with tests.


## Reference requirements side panel and assist-first policy

Immediately after reference analysis (whether the reference was imported as a file or provided by a URL and acquired through a supported path), the workspace presents a persistent side panel titled “What your video needs” (or equivalent). This panel translates the blueprint into understandable, practical source-video expectations before the user begins VIRALIZE. It is not a hidden validator shown only after failure.

Requirements are advisory by default and should be permissive. Give ranges rather than exact matching where reasonable (e.g. a ~60-second reference might recommend roughly 50–60 seconds of source footage, adjusted for expected trims and pacing). Express requirements as tiers such as recommended, helpful, and essential. State why each item matters and what flexibility exists. Include relevant expectations for duration/usable footage, creative objective/content, environment, subject/action beats, and audio structure. Do not demand that users reproduce the reference's capture quality, camera, lighting, movement skill, or production polish; those are core areas VIRALIZE should help improve.

Assist-first decision policy:
- Prefer proceeding with limitations and an explicit explanation over rejection when the source can reasonably be adapted.
- Do not reject solely for imperfect duration, indoor/outdoor mismatch, camera quality, framing, lighting, audio quality, or missing nonessential beats. Explore trimming, pacing adaptation, audio enhancement, reframing, grading, transitions, or consented generative coverage as applicable.
- Reserve rejection for fundamental incompatibility where the intended outcome cannot responsibly be produced (e.g. source is extremely short relative to a reference requiring sustained distinct content, unrelated objective/subject with no meaningful adaptation, or essential scene/action cannot be supplied or generated with adequate confidence).
- Requirements should be tolerant, configurable, and evidence-based. Explain unknowns and avoid false precision. Use “recommended” instead of “must” unless genuinely essential.
- A user can inspect the side panel before VIRALIZE and see which properties Villian can create/enhance versus which need to exist in the source. Re-evaluate on selected source media and update the checklist accordingly.

The compatibility result should communicate readiness as a helpful state (ready, ready with adaptations, or needs source footage) and include concrete options. “Needs source footage” is a soft stop only for essential missing content; provide actionable guidance rather than repeatedly rejecting. Users retain control over proceeding where feasible, with honest warnings about expected quality/continuity.


## Full-fidelity reference recreation and generated camera coverage

Villian's target is the complete creative experience of a reference, not only its broad edit structure. The analyzed blueprint and VIRALIZE plan should account for camera coverage and shot grammar (wide/medium/close-up, over-the-shoulder, angles, perspective, camera movement, focus/depth), action and performance beats, motion, scene/environment, lighting and shadows, framing/composition, color and texture, cut timing/rhythm, transitions, captions/graphics, and audio (dialogue, music, ambience, timing, and synchronization) whenever observable and relevant. Each attribute must be marked observed, inferred, transformable, generatable, unknown, or unsupported, with confidence and provenance; never claim an attribute was matched when it was not measured or reviewed.

When source footage lacks a useful angle, insert, or coverage beat, Villian may propose consented generation through an available provider. Generated material must be treated as an in-scene shot—not a visibly pasted AI cutaway—and undergo consistency checks for photorealism, temporal stability, natural motion/physics, perspective, camera/lens look, exposure, lighting direction and shadow behavior, color grade, texture/detail, environment, subject appearance, action continuity, and audio synchronization. Generated camera angles should plausibly capture the same moment/action from a coherent viewpoint. Maintain identity continuity only where the provider, permissions, and evidence support it; do not promise exact likeness or fabricate identity certainty. If realism or continuity confidence is inadequate for an essential beat, do not insert it as if authentic: disclose the limitation and offer a source-footage remedy or alternate edit. Generated segments must be disclosed and traceable in project provenance. The system should prefer authentic source material and non-generative enhancement when they can achieve the creative objective, and should not generate gratuitous coverage.

This holistic quality mandate is assist-first: enhance imperfect capture (camera quality, framing, lighting, motion, and sound) where feasible; do not use those weaknesses alone as compatibility rejection reasons. A reference-derived requirements panel should communicate what the user supplies versus what Villian can improve, adapt, or generate. Output is judged against reference-informed creative intent and honest quality/continuity limits—not a promise of virality or pixel-identical recreation.


## Implementation status: requirements panel and conservative duration preflight

The video requirements endpoint now returns an advisory checklist and a compatibility preflight. The preflight uses measured source duration against reference target duration: below 83% is an adaptive recommendation; below 35% for references at least 60 seconds is a fundamental-duration soft stop with remedy; otherwise duration is broadly sufficient. This is a first conservative heuristic, not full semantic compatibility. VIRALIZE enforces that soft stop and passes adaptation guidance to its planner for the adaptive case. The workspace disables its VIRALIZE action when the current reference/source pair is marked soft-stop.

Consent-based reference vision blueprint fields now include creative objective, scene setting, content beats, subject actions, camera angles, camera movements, and visual-realism notes. These are reference observations. When the user explicitly consents to remote analysis, Villian also analyzes the source footage and requests a structured blueprint-level semantic comparison. High-confidence fundamental objective/essential-requirement mismatches can soft-stop; ordinary mismatches remain adaptive. Without consent, semantic source matching remains labeled unassessed. Shot-level alignment and detailed camera coverage validation remain future work. Actual provider-backed realistic video generation, generated-angle insertion, and integrated realism/continuity validation remain future work.


### Timestamped shot-level reference coverage

Consent-based video vision now receives ordered sampled frames with their sample timestamps and is prompted to emit shot-level observations (shot scale, camera angle/movement, visible action, scene, lighting, composition, continuity notes, and confidence). These are sampled observations rather than exact cut boundaries. The requirements panel projects them as timestamped camera-coverage guidance; no claim is made that generated coverage is already available.
