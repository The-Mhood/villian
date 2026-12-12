# Live AI provider smoke test

This test is intentionally opt-in: CI and normal pytest runs do not call remote AI services or spend credits.

## Setup

Configure the selected provider in `backend/.env` (never commit keys):

- OpenAI: `VILLIAN_AI_PROVIDER=openai` and `OPENAI_API_KEY=...`
- xAI: `VILLIAN_AI_PROVIDER=xai` and `XAI_API_KEY=...`

Choose a small, inexpensive text-capable model supported by that provider, then set its name for the smoke test. The model is explicitly supplied rather than assuming a model ID is available to the account.

## Run

From the repository root:

```bash
cd backend
source .venv/bin/activate
VILLIAN_LIVE_AI_SMOKE=1 VILLIAN_LIVE_SMOKE_MODEL='<your-supported-model>' pytest -q tests/test_live_ai_smoke.py
```

The smoke test sends one short text request and verifies the provider returns the expected token. It does not upload user media. This is a connectivity/credential check only; it does not verify image vision, editing, or video generation.

For those workflows, use the mocked unit/API suites first, then run focused live media tests only when you are ready to spend credits and explicitly consent to uploading the selected media.
