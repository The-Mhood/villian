# Villian

Villian is a local-first viral media analysis and editing application for video and photography. It analyzes reference media, extracts an observable style blueprint, and applies that blueprint to user-owned media through deterministic editing and optional AI-assisted transformations.

## Product principles

- Local-first: projects, source files, references, edit state, and exports are stored on the user's machine.
- No accounts, payments, subscription logic, or general-purpose database in the current release.
- Video and photo workflows share a blueprint model while using media-specific analysis and render pipelines.
- Reference blueprint application (VIRALIZE) is authoritative: it replaces the current edit configuration. Preserve a recoverable version snapshot before applying it.
- Manual edits made afterward persist in the workspace; agent-assisted changes are applied to the same edit state.
- Real processing and truthful capability reporting; no fake results or guaranteed virality claims.
- Cloud AI usage, if any, must be explicit and disclose what media is transmitted.

## Development

The app is being bootstrapped. See `docs/PRODUCT_SPEC.md` and `docs/ARCHITECTURE.md` for scope and implementation direction. Setup commands will be added with the runnable scaffold.
