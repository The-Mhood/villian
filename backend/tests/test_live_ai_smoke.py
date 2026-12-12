"""Opt-in live provider smoke test. No user media is uploaded."""
import os

import pytest
from dotenv import load_dotenv

load_dotenv()

pytestmark = pytest.mark.skipif(
    os.getenv("VILLIAN_LIVE_AI_SMOKE") != "1",
    reason="Set VILLIAN_LIVE_AI_SMOKE=1 to enable live provider connectivity test",
)


def test_selected_remote_provider_returns_expected_text():
    from app.ai_provider import client, is_configured, selected_provider

    assert is_configured(), f"Configure the selected {selected_provider()} provider key in backend/.env."
    model = os.getenv("VILLIAN_LIVE_SMOKE_MODEL", "").strip()
    assert model, "Set VILLIAN_LIVE_SMOKE_MODEL to a text-capable model supported by the selected provider."

    response = client().responses.create(
        model=model,
        input="Reply with exactly the token VILLIAN_SMOKE_OK and no other text.",
        max_output_tokens=24,
    )
    output = (getattr(response, "output_text", None) or "").strip()
    assert "VILLIAN_SMOKE_OK" in output, f"Unexpected provider response: {output[:200]!r}"
