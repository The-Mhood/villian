from __future__ import annotations

import base64
import os
from io import BytesIO
from pathlib import Path

from PIL import Image
from openai import OpenAI


class NamedBytesIO(BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


def _prepare_source(path: Path) -> tuple[NamedBytesIO, tuple[int, int], bool]:
    with Image.open(path) as image:
        original_size = image.size
        has_alpha = image.mode in {"RGBA", "LA"} or "transparency" in image.info
        image = image.convert("RGBA" if has_alpha else "RGB")
        image.thumbnail((4096, 4096))
        buffer = BytesIO()
        if has_alpha:
            image.save(buffer, format="PNG", optimize=True)
            data = buffer.getvalue()
            if len(data) >= 50 * 1024 * 1024:
                image.thumbnail((3072, 3072))
                buffer = BytesIO()
                image.save(buffer, format="PNG", optimize=True)
                data = buffer.getvalue()
            name = "villian-source.png"
        else:
            image.save(buffer, format="JPEG", quality=90, optimize=True)
            data = buffer.getvalue()
            if len(data) >= 50 * 1024 * 1024:
                image.thumbnail((3072, 3072))
                buffer = BytesIO()
                image.save(buffer, format="JPEG", quality=82, optimize=True)
                data = buffer.getvalue()
            name = "villian-source.jpg"
    if len(data) >= 50 * 1024 * 1024:
        raise ValueError("Prepared image exceeds the image-edit API size limit")
    return NamedBytesIO(data, name), original_size, has_alpha

def generate_or_edit_photo(source_path: Path, prompt: str, output_path: Path) -> str:
    """Use the selected image-edit API only for an explicit generative plan operation."""
    if len(prompt.strip()) < 20 or len(prompt) > 32000:
        raise ValueError("Generative edit prompt must contain 20 to 32000 characters")

    source_file, original_size, has_alpha = _prepare_source(source_path)
    provider = os.getenv("VILLIAN_IMAGE_EDIT_PROVIDER", os.getenv("VILLIAN_AI_PROVIDER", "openai")).strip().lower()
    suffix = output_path.suffix.lower()
    output_format = "jpeg" if suffix in {".jpg", ".jpeg"} else "webp" if suffix == ".webp" else "png"
    safe_prompt = (
        "Edit the provided source photo with the single narrowly-scoped change described below. "
        "Keep the original subject identity, pose, facial features, clothing, scene geometry, camera perspective, "
        "lighting, and all unaffected regions consistent. Photorealistic output; no extra props, beauty filters, "
        "fake blur, dramatic restyling, or unrelated changes.\n\nRequested change: " + prompt.strip()
    )

    if provider == "xai":
        import httpx

        api_key = os.getenv("XAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("xAI generative photo editing requires XAI_API_KEY configured locally")
        model = os.getenv("VILLIAN_XAI_IMAGE_EDIT_MODEL", "grok-imagine-image-2.0")
        image_data_url = f"data:image/{'png' if has_alpha else 'jpeg'};base64," + base64.b64encode(source_file.getvalue()).decode("ascii")
        response = httpx.post(
            os.getenv("VILLIAN_XAI_BASE_URL", "https://api.x.ai/v1").rstrip("/") + "/images/edits",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "prompt": safe_prompt,
                "image": {"url": image_data_url, "type": "image_url"},
                "resolution": os.getenv("VILLIAN_XAI_IMAGE_RESOLUTION", "2k"),
                "response_format": "b64_json",
                "n": 1,
            },
            timeout=120,
        )
        response.raise_for_status()
        data = response.json().get("data") or []
        encoded = data[0].get("b64_json") if data and isinstance(data[0], dict) else None
        if not encoded:
            raise RuntimeError("xAI image-edit provider returned no base64 image data")
        image_bytes = base64.b64decode(encoded)
    elif provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OpenAI generative photo editing requires OPENAI_API_KEY configured locally")
        model = os.getenv("VILLIAN_IMAGE_EDIT_MODEL", "gpt-image-2.6-sunburst")
        client = OpenAI(api_key=api_key)
        request: dict[str, object] = {
            "model": model,
            "image": source_file,
            "prompt": safe_prompt,
            "quality": "high",
            "complexity": "medium",
            "size": "auto",
            "output_format": output_format,
            "n": 1,
        }
        if output_format in {"jpeg", "webp"}:
            request["output_compression"] = 95
        response = client.images.edit(**request)
        if not response.data or not response.data[0].b64_json:
            raise RuntimeError("OpenAI image-edit provider returned no image data")
        image_bytes = base64.b64decode(response.data[0].b64_json)
    else:
        raise ValueError("VILLIAN_IMAGE_EDIT_PROVIDER must be 'openai' or 'xai'")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(BytesIO(image_bytes)) as generated:
        generated.load()
        if generated.size != original_size:
            generated = generated.resize(original_size, Image.Resampling.LANCZOS)
        if output_format == "jpeg":
            generated = generated.convert("RGB")
        generated.save(output_path, format={"jpeg": "JPEG", "webp": "WEBP", "png": "PNG"}[output_format])
    return model
