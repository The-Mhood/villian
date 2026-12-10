from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageStat

from app.media_utils import file_sha256
from app.schemas import PhotoBlueprint, PhotoEditPlan, PlannedPhotoOperation


def measure_photo(path: Path) -> dict[str, float]:
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        contrast = sum(ImageStat.Stat(rgb).stddev) / (3 * 255)
        saturation = ImageStat.Stat(rgb.convert("HSV")).mean[1] / 255
        sharpness = ImageStat.Stat(rgb.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0] / 255
        luminance = ImageStat.Stat(rgb.convert("L")).mean[0] / 255
    return {
        "contrast": round(contrast, 4),
        "saturation": round(saturation, 4),
        "sharpness": round(sharpness, 4),
        "mean_luminance": round(luminance, 4),
    }


def _bounded_ratio(target: float, source: float, low: float = 0.7, high: float = 1.3) -> float:
    if source <= 0.0001:
        return 1.0
    return min(high, max(low, target / source))


def build_local_photo_plan(source_path: Path, reference: PhotoBlueprint) -> PhotoEditPlan:
    source = measure_photo(source_path)
    operations: list[PlannedPhotoOperation] = []
    rationale = "Conservative match from measured reference/source pixel metrics."
    ref_values = {
        "contrast": reference.measured_contrast,
        "saturation": reference.measured_saturation,
        "sharpness": reference.measured_sharpness,
        "mean_luminance": reference.mean_luminance,
    }
    targetable = [key for key, value in ref_values.items() if value is not None]
    if not targetable:
        return PhotoEditPlan(
            summary="No comparable objective reference metrics are available; avoiding speculative edits.",
            operations=[],
            confidence=reference.confidence,
            limitations=["Local planner only uses comparable pixel measurements; semantic styling needs the AI planner."],
            provider="local-planner",
        )

    luminance_target = ref_values["mean_luminance"]
    if luminance_target is not None and source["mean_luminance"] > 0:
        stops = math.log2(max(0.0001, luminance_target) / source["mean_luminance"])
        stops = min(0.6, max(-0.6, stops))
        if abs(stops) >= 0.08:
            operations.append(PlannedPhotoOperation(
                operation="exposure",
                stops=round(stops, 3),
                rationale="Move average image luminance toward the reference while limiting exposure change.",
                confidence=reference.confidence,
            ))

    for field, op_name in (("contrast", "contrast"), ("saturation", "saturation"), ("sharpness", "sharpness")):
        target = ref_values[field]
        if target is None:
            continue
        factor = _bounded_ratio(target, source[field])
        if abs(factor - 1.0) >= 0.06:
            operations.append(PlannedPhotoOperation(
                operation=op_name,
                factor=round(factor, 3),
                rationale=f"Adjust measured {field} conservatively toward the reference metric.",
                confidence=reference.confidence,
            ))

    return PhotoEditPlan(
        summary="Apply bounded, measurement-driven adjustments while preserving the source composition.",
        operations=operations,
        confidence=reference.confidence,
        limitations=["Local matching uses pixel statistics; it cannot reproduce lighting setup, lens optics, depth of field, or semantic composition."],
        provider="local-planner",
    )


def validate_operation(operation: PlannedPhotoOperation) -> None:
    params = operation.parameters
    if operation.operation == "exposure":
        if set(params) != {"stops"} or not -1.0 <= params["stops"] <= 1.0:
            raise ValueError("Exposure operation requires stops between -1 and 1")
    elif operation.operation in {"contrast", "saturation", "sharpness"}:
        if set(params) != {"factor"} or not 0.5 <= params["factor"] <= 1.6:
            raise ValueError(f"{operation.operation} operation requires factor between 0.5 and 1.6")
    elif operation.operation == "crop":
        if set(params) != {"left", "top", "right", "bottom"}:
            raise ValueError("Crop operation requires normalized left, top, right and bottom")
        left, top, right, bottom = (params[key] for key in ("left", "top", "right", "bottom"))
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Crop bounds must be normalized and ordered")
        if (right - left) * (bottom - top) < 0.1:
            raise ValueError("Crop may not remove more than 90% of the source area")
    elif operation.operation == "rotate":
        if set(params) != {"degrees"} or not -15 <= params["degrees"] <= 15:
            raise ValueError("Rotate operation requires degrees between -15 and 15")
    elif operation.operation == "resize":
        if set(params) != {"width", "height"}:
            raise ValueError("Resize operation requires width and height")
        width, height = params["width"], params["height"]
        if not (1 <= width <= 8192 and 1 <= height <= 8192 and int(width) == width and int(height) == height):
            raise ValueError("Resize dimensions must be integer values from 1 to 8192")
    elif operation.operation == "generative_edit":
        prompt = params.get("prompt")
        if not isinstance(prompt, str) or not 20 <= len(prompt.strip()) <= 32000:
            raise ValueError("Generative edit requires a scoped prompt between 20 and 32000 characters")


def apply_photo_plan(source_path: Path, output_path: Path, plan: PhotoEditPlan) -> dict[str, bool | float | str]:
    for operation in plan.operations:
        validate_operation(operation)

    original_hash = file_sha256(source_path)
    with Image.open(source_path) as opened:
        image = opened.copy()
    has_alpha = image.mode in {"RGBA", "LA"} or "transparency" in image.info
    if image.mode not in {"RGB", "RGBA"}:
        image = image.convert("RGBA" if has_alpha else "RGB")

    for operation in plan.operations:
        params = operation.parameters
        name = operation.operation
        if name == "generative_edit":
            raise ValueError("Generative edits must be executed through the configured image-edit provider")
        if name == "crop":
            width, height = image.size
            box = (
                round(params["left"] * width),
                round(params["top"] * height),
                round(params["right"] * width),
                round(params["bottom"] * height),
            )
            cropped = image.crop(box)
            source_ratio = width / height
            crop_ratio = cropped.width / cropped.height if cropped.height else 0
            # Center zoom crops preserve the source aspect ratio; upscale back to the original canvas size.
            if crop_ratio and abs(crop_ratio / source_ratio - 1) <= 0.005:
                image = cropped.resize((width, height), Image.Resampling.LANCZOS)
            else:
                image = cropped
        elif name == "rotate":
            image = image.rotate(params["degrees"], resample=Image.Resampling.BICUBIC, expand=True)
        elif name == "resize":
            image = image.resize((int(params["width"]), int(params["height"])), Image.Resampling.LANCZOS)
        else:
            alpha = image.getchannel("A") if image.mode == "RGBA" else None
            rgb = image.convert("RGB")
            if name == "exposure":
                rgb = ImageEnhance.Brightness(rgb).enhance(2 ** params["stops"])
            elif name == "contrast":
                rgb = ImageEnhance.Contrast(rgb).enhance(params["factor"])
            elif name == "saturation":
                rgb = ImageEnhance.Color(rgb).enhance(params["factor"])
            elif name == "sharpness":
                rgb = ImageEnhance.Sharpness(rgb).enhance(params["factor"])
            image = rgb.convert("RGBA") if alpha is not None else rgb
            if alpha is not None:
                image.putalpha(alpha)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_format = {
        ".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".tif": "TIFF", ".tiff": "TIFF",
    }.get(output_path.suffix.lower(), "JPEG")
    if save_format == "JPEG" and image.mode == "RGBA":
        image = image.convert("RGB")
    save_options = {"quality": 95} if save_format == "JPEG" else {}
    image.save(output_path, format=save_format, **save_options)

    return evaluate_photo_output(source_path, output_path)


def evaluate_photo_output(source_path: Path, output_path: Path) -> dict[str, bool | float | str]:
    original_hash = file_sha256(source_path)
    with Image.open(output_path) as rendered:
        rendered.load()
        output_width, output_height = rendered.size
        luminance = ImageStat.Stat(rendered.convert("L")).mean[0] / 255
        histogram = rendered.convert("RGB").histogram()
        total_channel_values = output_width * output_height * 3
        clipped_channel_values = sum(histogram[channel * 256] + histogram[channel * 256 + 255] for channel in range(3))
        clipping_ratio = clipped_channel_values / total_channel_values
    original_preserved = file_sha256(source_path) == original_hash
    return {
        "output_decodes": True,
        "source_original_preserved": original_preserved,
        "output_resolution": f"{output_width}x{output_height}",
        "output_file_bytes": output_path.stat().st_size,
        "mean_luminance": round(luminance, 4),
        "clipping_ratio": round(clipping_ratio, 5),
        "no_extreme_clipping": clipping_ratio <= 0.03,
    }
