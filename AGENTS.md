# Villian Engineering Guidelines

## Goal
Deliver a usable local-first video/photo viralization editor, with the GitHub repository as source of truth.

## Rules
- Own architecture, implementation, integration, and review; use compact implementation batches.
- Research current APIs/platform constraints before selecting providers or relying on external services.
- Do not implement accounts, payments, subscription logic, or a general-purpose remote database in the current phase.
- Local filesystem project manifests are acceptable; use versioned JSON and safe atomic writes.
- No fake functionality or silent mock behavior. Label prototype-only/unavailable operations.
- Preserve original media. VIRALIZE supersedes working edit state but first creates a recoverable snapshot; repeated VIRALIZE must not stack duplicate transformations.
- Video and photo blueprints include media-quality attributes such as lens-look, framing, focus/depth, lighting, color, and sharpness, not only effects or timeline structure.
- Remote AI calls must disclose data transfer and be configurable; keep secrets in environment variables/secure storage.
- Use typed interfaces, useful tests, readable code, and update setup/user docs.
- Never force-push. Avoid destructive repository changes. Do not claim tests passed unless executed.
- Keep user updates concise and milestone/blocker driven. User runs the app on their Mac and reports test results; provide exact setup/run instructions.

## Done means
Feature implemented, relevant tests run, docs updated, no secrets included, and changes committed/pushed when repository access permits. State clearly what was tested and what remains for local verification.