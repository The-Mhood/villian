# Live synthetic-media AI integration smoke test

This test exercises the selected provider's actual image-vision endpoint and structured output parsing using a locally generated synthetic illustration. It does not use or upload a user's photo. It is opt-in because it sends a remote request and may consume API credits.

## Configure

Set the chosen provider and key in `backend/.env` as described in `LIVE_AI_SMOKE_TEST.md`. If the account uses a model ID different from the defaults in `.env.example`, override the role-specific model name:

- OpenAI: `VILLIAN_VISION_MODEL`
- xAI: `VILLIAN_XAI_VISION_MODEL`

Use a vision-capable model ID available to the account.

## Run

```bash
cd backend
source .venv/bin/activate
VILLIAN_LIVE_AI_MEDIA_SMOKE=1 pytest -q tests/test_live_ai_media_smoke.py
```

Expected: a valid typed photo blueprint is returned with a non-empty composition summary and confidence. A failure helps distinguish key/model/account access issues from schema-parsing problems. This is a vision integration check, not yet the full AI-directed VIRALIZE/edit/QC loop.
