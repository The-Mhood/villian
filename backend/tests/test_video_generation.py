from app.video_generation import (
    GenerationJobStatus,
    PlaceholderVideoGenerationProvider,
    VideoGenerationRequest,
)


def test_placeholder_provider_reports_capabilities_without_claiming_generation():
    provider = PlaceholderVideoGenerationProvider()
    capabilities = provider.capabilities

    assert capabilities.provider_id == "placeholder"
    assert capabilities.configured is False
    assert capabilities.supports_video_to_video is False


def test_placeholder_submission_is_explicit_and_does_not_fake_an_asset():
    provider = PlaceholderVideoGenerationProvider()
    request = VideoGenerationRequest(
        prompt="A cinematic close-up, gentle camera push-in, natural lighting.",
        duration_seconds=5,
        aspect_ratio="9:16",
        shot_index=1,
        continuity_context="Keep wardrobe, face, and background consistent with the preceding shot.",
    )

    result = provider.submit(request)

    assert result.status == GenerationJobStatus.NOT_CONFIGURED
    assert result.is_placeholder is True
    assert result.job_id is None
    assert result.output_asset_id is None
    assert "placeholder" in result.message.lower()


def test_higgsfield_is_default_video_provider_when_local_credential_is_configured(monkeypatch):
    monkeypatch.setenv("HF_API_KEY", "key-id:key-secret")
    monkeypatch.delenv("VILLIAN_VIDEO_GENERATION_PROVIDER", raising=False)
    from app.video_generation import get_video_generation_provider

    provider = get_video_generation_provider()
    assert provider.capabilities.provider_id == "higgsfield"
    assert provider.capabilities.configured is True


def test_higgsfield_default_provider_reports_offline_without_local_credentials(monkeypatch):
    monkeypatch.delenv("HF_API_KEY", raising=False)
    monkeypatch.delenv("HF_API_KEY_ID", raising=False)
    monkeypatch.delenv("HF_API_KEY_SECRET", raising=False)
    monkeypatch.delenv("VILLIAN_VIDEO_GENERATION_PROVIDER", raising=False)
    from app.video_generation import get_video_generation_provider

    provider = get_video_generation_provider()
    assert provider.capabilities.provider_id == "placeholder"
    assert provider.capabilities.configured is False



def test_xai_video_provider_is_selected_only_when_explicit_and_configured(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    monkeypatch.setenv("VILLIAN_VIDEO_GENERATION_PROVIDER", "xai")
    from app.video_generation import get_video_generation_provider

    provider = get_video_generation_provider()

    assert provider.capabilities.provider_id == "xai-imagine"
    assert provider.capabilities.configured is True
    assert provider.capabilities.supports_text_to_video is True


def test_xai_video_provider_falls_back_to_placeholder_without_key(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("VILLIAN_VIDEO_GENERATION_PROVIDER", "xai")
    from app.video_generation import get_video_generation_provider

    provider = get_video_generation_provider()

    assert provider.capabilities.provider_id == "placeholder"
    assert provider.capabilities.configured is False


def test_unknown_video_provider_choice_fails_fast(monkeypatch):
    monkeypatch.setenv("VILLIAN_VIDEO_GENERATION_PROVIDER", "not-a-provider")
    from app.video_generation import get_video_generation_provider

    import pytest
    with pytest.raises(ValueError, match="must be"):
        get_video_generation_provider()
