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
    """Use the configured GPT Image edit model only for an explicit generative plan operation."""
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        raise RuntimeError("Generative photo editing requires an OpenAI API key configured locally")
    if len(prompt.strip()) < 20 or len(prompt) > 32000:
        raise ValueError("Generative edit prompt must contain 20 to 32000 characters")

    source_file, original_size, has_alpha = _prepare_source(source_path)
    model = os.getenv("VILLIAN_IMAGE_EDIT_MODEL", "gpt-image-2.6-sunburst")
    suffix = output_path.suffix.lower()
    output_format = "jpeg" if suffix in {".jpg", ".jpeg"} else "webp" if suffix == ".webp" else "png"
    safe_prompt = (
        "Edit the provided source photo with the single narrowly-scoped change described below. "
        "Keep the original subject identity, pose, facial features, clothing, scene geometry, camera perspective, "
        "lighting, and all unaffected regions consistent. Photorealistic output; no extra props, beauty filters, "
        "fake blur, dramatic restyling, or unrelated changes.\n\nRequested change: " + prompt.strip()
    )
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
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
        raise RuntimeError("Image-edit provider returned no image data")
    image_bytes = base64.b64decode(response.data[0].b64_json)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(BytesIO(image_bytes)) as generated:
        generated.load()
        if generated.size != original_size:
            generated = generated.resize(original_size, Image.Resampling.LANCZOS)
        if output_format == "jpeg":
            generated = generated.convert("RGB")
        generated.save(output_path, format={"jpeg": "JPEG", "webp": "WEBP", "png": "PNG"}[output_format])
    return model
