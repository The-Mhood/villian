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
