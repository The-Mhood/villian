import base64
from io import BytesIO

from PIL import Image

from app.image_generation import generate_or_edit_photo


def test_xai_image_edit_uses_local_source_data_url_and_saves_output(tmp_path, monkeypatch):
    source_path = tmp_path / "source.png"
    Image.new("RGB", (120, 80), (90, 120, 150)).save(source_path, format="PNG")
    generated_buffer = BytesIO()
    Image.new("RGB", (120, 80), (150, 120, 90)).save(generated_buffer, format="JPEG")
    generated_b64 = base64.b64encode(generated_buffer.getvalue()).decode("ascii")
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": [{"b64_json": generated_b64}]}

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse()

    monkeypatch.setenv("VILLIAN_IMAGE_EDIT_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    monkeypatch.setenv("VILLIAN_XAI_IMAGE_EDIT_MODEL", "grok-imagine-image-2.0")
    monkeypatch.setattr("httpx.post", fake_post)

    output_path = tmp_path / "edited.jpg"
    model = generate_or_edit_photo(source_path, "Replace the background with a warm sunset gradient.", output_path)

    assert model == "grok-imagine-image-2.0"
    assert captured["url"] == "https://api.x.ai/v1/images/edits"
    assert captured["headers"]["Authorization"] == "Bearer test-xai-key"
    assert captured["json"]["model"] == "grok-imagine-image-2.0"
    assert captured["json"]["image"]["url"].startswith("data:image/jpeg;base64,")
    assert captured["json"]["response_format"] == "b64_json"
    with Image.open(output_path) as saved:
        assert saved.size == (120, 80)


def test_xai_image_edit_requires_its_local_key(tmp_path, monkeypatch):
    source_path = tmp_path / "source.png"
    Image.new("RGB", (64, 64), (90, 120, 150)).save(source_path, format="PNG")
    monkeypatch.setenv("VILLIAN_IMAGE_EDIT_PROVIDER", "xai")
    monkeypatch.delenv("XAI_API_KEY", raising=False)

    try:
        generate_or_edit_photo(source_path, "Replace the background with a warm sunset gradient.", tmp_path / "edited.png")
    except RuntimeError as exc:
        assert "XAI_API_KEY" in str(exc)
    else:
        raise AssertionError("The xAI image edit should require a local API key")
