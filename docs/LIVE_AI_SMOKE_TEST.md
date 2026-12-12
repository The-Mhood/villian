# Live AI provider connectivity smoke test

This test is opt-in and skipped by standard CI. It sends one small text request to the selected provider and does not upload media.

## Configure

Copy `backend/.env.example` to `backend/.env`, then set the chosen provider and its key:

- OpenAI: `VILLIAN_AI_PROVIDER=openai`, `OPENAI_API_KEY=...`
- xAI: `VILLIAN_AI_PROVIDER=xai`, `XAI_API_KEY=...`

Set `VILLIAN_LIVE_SMOKE_MODEL` at test time to a low-cost text model available to your account. This avoids hard-coding a model name that may not be enabled on the account.

## Run

```bash
cd backend
source .venv/bin/activate
VILLIAN_LIVE_AI_SMOKE=1 VILLIAN_LIVE_SMOKE_MODEL='<supported-model-id>' pytest -q tests/test_live_ai_smoke.py
```

Expected: the provider returns the exact test token. This checks credential, endpoint, account access, and text response handling. It does not validate vision, AI editing, or video generation; run the separate synthetic vision test for the next step.
