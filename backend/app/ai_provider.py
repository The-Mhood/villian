"""Local provider selection for Villian's remote AI tasks.

Provider credentials are read from the user's local environment only. This module
never stores keys or silently switches providers when a selected key is missing.
"""
from __future__ import annotations

import os
from openai import OpenAI

_PROVIDER_NAMES = {"openai": "OpenAI", "xai": "xAI"}


def selected_provider() -> str:
    value = os.getenv("VILLIAN_AI_PROVIDER", "openai").strip().lower()
    if value not in _PROVIDER_NAMES:
        raise ValueError("VILLIAN_AI_PROVIDER must be 'openai' or 'xai'")
    return value


def is_configured() -> bool:
    provider = selected_provider()
    key_name = "XAI_API_KEY" if provider == "xai" else "OPENAI_API_KEY"
    return bool(os.getenv(key_name, "").strip())


def client() -> OpenAI:
    provider = selected_provider()
    key_name = "XAI_API_KEY" if provider == "xai" else "OPENAI_API_KEY"
    api_key = os.getenv(key_name, "").strip()
    if not api_key:
        raise RuntimeError(f"{_PROVIDER_NAMES[provider]} is selected but {key_name} is not configured locally")
    if provider == "xai":
        return OpenAI(api_key=api_key, base_url=os.getenv("VILLIAN_XAI_BASE_URL", "https://api.x.ai/v1"))
    return OpenAI(api_key=api_key)


def model_for(role: str, openai_default: str) -> str:
    normalized_role = role.strip().upper()
    if normalized_role not in {"VISION", "AGENT", "QC"}:
        raise ValueError("AI model role must be VISION, AGENT, or QC")
    provider = selected_provider()
    if provider == "xai":
        return os.getenv(f"VILLIAN_XAI_{normalized_role}_MODEL", "grok-4.7").strip() or "grok-4.7"
    return os.getenv(f"VILLIAN_{normalized_role}_MODEL", openai_default).strip() or openai_default



def configuration_summary() -> dict[str, object]:
    """Expose non-secret provider/model configuration for local diagnostics."""
    provider = selected_provider()
    return {
        "provider": provider,
        "configured": is_configured(),
        "models": {
            "vision": model_for("VISION", "gpt-6.2-astra"),
            "agent": model_for("AGENT", "gpt-6.2-astra"),
            "quality_control": model_for("QC", "gpt-6.2-astra"),
        },
        "endpoint": os.getenv("VILLIAN_XAI_BASE_URL", "https://api.x.ai/v1") if provider == "xai" else "https://api.openai.com/v1",
        "credentials_exposed": False,
    }
