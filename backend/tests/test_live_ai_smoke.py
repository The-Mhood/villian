"""Opt-in live provider smoke tests.

These tests are deliberately skipped in ordinary CI. They require explicit opt-in
and a model name so users control provider selection and credit spend.
"""
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("VILLIAN_LIVE_AI_SMOKE") != "1",
    reason="Set VILLIAN_LIVE_AI_SMOKE=1 to enable credentialed live provider smoke test",
)


def test_selected_remote_provider_returns_structured_text():
    from app.ai_provider import client, is_configured, selected_provider

    assert is_configured(), (
        f"{selected_provider()} provider key is missing. Configure its local environment key first."
    )
    model = os.getenv("VILLIAN_LIVE_SMOKE_MODEL", "").strip()
    assert model, "Set VILLIAN_LIVE_SMOKE_MODEL to a model supported by the selected provider."

    response = client().responses.create(
        model=model,
        input="Reply with exactly the token VILLIAN_SMOKE_OK and no other text.",
        max_output_tokens=24,
    )
    output = (getattr(response, "output_text", None) or "").strip()
    assert "VILLIAN_SMOKE_OK" in output, (
        f"Live provider responded, but output did not contain the expected token. "
        f"Response text: {output[:200]!r}"
    )
