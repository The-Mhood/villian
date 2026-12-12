import pytest

from app import ai_provider


def test_openai_is_default_provider_and_uses_local_key(monkeypatch):
    monkeypatch.delenv("VILLIAN_AI_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "local-openai-key")
    monkeypatch.delenv("XAI_API_KEY", raising=False)

    assert ai_provider.selected_provider() == "openai"
    assert ai_provider.is_configured() is True
    assert ai_provider.model_for("VISION", "gpt-6.2-astra") == "gpt-6.2-astra"


def test_xai_provider_uses_xai_key_and_model_override(monkeypatch):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "local-xai-key")
    monkeypatch.setenv("VILLIAN_XAI_AGENT_MODEL", "grok-4.7")

    assert ai_provider.selected_provider() == "xai"
    assert ai_provider.is_configured() is True
    assert ai_provider.model_for("AGENT", "gpt-6.2-astra") == "grok-4.7"


def test_selected_provider_does_not_silently_fall_back_when_key_is_missing(monkeypatch):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")

    assert ai_provider.is_configured() is False
    with pytest.raises(RuntimeError, match="XAI_API_KEY"):
        ai_provider.client()


def test_xai_client_uses_compatible_endpoint(monkeypatch):
    captured = {}
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "local-xai-key")

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(ai_provider, "OpenAI", FakeOpenAI)
    ai_provider.client()

    assert captured == {"api_key": "local-xai-key", "base_url": "https://api.x.ai/v1"}


def test_invalid_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "unsupported")
    with pytest.raises(ValueError, match="openai.*xai"):
        ai_provider.selected_provider()


@pytest.mark.parametrize(
    ("role", "env_name", "expected"),
    [
        ("VISION", "VILLIAN_XAI_VISION_MODEL", "xai-vision-model"),
        ("AGENT", "VILLIAN_XAI_AGENT_MODEL", "xai-agent-model"),
        ("QC", "VILLIAN_XAI_QC_MODEL", "xai-qc-model"),
    ],
)
def test_xai_model_override_is_provider_specific(monkeypatch, role, env_name, expected):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "local-xai-key")
    monkeypatch.setenv(env_name, expected)

    assert ai_provider.model_for(role, "openai-default-model") == expected


@pytest.mark.parametrize("role", ["VISION", "AGENT", "QC"])
def test_xai_model_role_has_provider_default_when_override_is_blank(monkeypatch, role):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "local-xai-key")
    monkeypatch.delenv(f"VILLIAN_XAI_{role}_MODEL", raising=False)

    assert ai_provider.model_for(role, "openai-default-model") == "grok-4.7"


def test_configuration_summary_reports_active_xai_models_without_credentials(monkeypatch):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "secret-test-key")
    monkeypatch.setenv("VILLIAN_XAI_VISION_MODEL", "vision-test-model")
    monkeypatch.setenv("VILLIAN_XAI_AGENT_MODEL", "agent-test-model")
    monkeypatch.setenv("VILLIAN_XAI_QC_MODEL", "qc-test-model")

    summary = ai_provider.configuration_summary()

    assert summary["provider"] == "xai"
    assert summary["configured"] is True
    assert summary["models"] == {
        "vision": "vision-test-model",
        "agent": "agent-test-model",
        "quality_control": "qc-test-model",
    }
    assert summary["credentials_exposed"] is False
    assert "secret-test-key" not in repr(summary)
