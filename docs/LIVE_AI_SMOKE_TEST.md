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


## Provider-routing regression batch (no API credits)

Before enabling live tests, run the selected-provider regression batch. It uses mocked provider clients and should not consume API credits:

```bash
cd backend
source .venv/bin/activate
pytest -q tests/test_ai_provider.py tests/test_ai_reference_provider_routing.py tests/test_reference_analysis.py tests/test_video_agent.py tests/test_video_compatibility.py
```

This batch verifies provider selection, xAI model overrides for vision/agent/QC, safe diagnostics, video reference analysis routing, and local reference/compatibility behavior. The capabilities endpoint also reports the active provider and model IDs without exposing credential values:

```bash
curl -s http://127.0.0.1:8000/api/capabilities
```


## Milestone: xAI video-generation adapter contract

The xAI Imagine adapter now has a focused mocked test suite covering:
- capability reporting and missing credentials
- text-to-video submission payload and continuity/negative prompt composition
- image-to-video data URL forwarding and input validation
- request ID response validation
- provider job status mapping (queued/running/succeeded/failed/expired/moderation)
- invalid job IDs and missing output URLs
- active provider selection and fallback behavior

Run this checkpoint locally without live API calls:

```bash
cd backend
source .venv/bin/activate
pytest -q tests/test_xai_video_generation_adapter.py tests/test_video_generation.py
```

This tests the adapter contract with mocked HTTP responses; it does not claim that a real xAI generation job has been submitted or completed. The live test is a separate explicit checkpoint after adapter regression results are reviewed.


## Opt-in live synthetic video AI checkpoint

The live media smoke file now exercises synthetic photo blueprint extraction plus structured photo edit planning, and video-reference blueprint extraction plus structured video edit planning on a tiny generated synthetic clip. It contains no personal/user media. This can consume provider credits and must be enabled explicitly.

```bash
cd backend
source .venv/bin/activate
VILLIAN_LIVE_AI_MEDIA_SMOKE=1 pytest -q tests/test_live_ai_media_smoke.py
```

The enabled file executes both synthetic photo blueprint extraction and synthetic video blueprint + edit-plan generation. Use this only after the mocked provider-routing and video adapter regression batch is green.
