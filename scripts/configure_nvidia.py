"""Configure Alberto AI's NVIDIA primary and fallback model routes.

Only environment-variable names are written to model_config.json. API key values
remain in the process environment and are never serialized or printed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from alberto.model_router import ModelConfig, ModelSpec
from alberto.sandbox import LocalSandbox


PRIMARY_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
FALLBACK_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com"


def build_model_config(*, fallback_credential_env: str | None = None) -> ModelConfig:
    primary = ModelSpec(
        provider="nvidia",
        model_id=PRIMARY_MODEL,
        base_url=NVIDIA_BASE_URL,
        credential_env="NVIDIA_API_KEY",
    )
    fallback = ModelSpec(
        provider="nvidia",
        model_id=FALLBACK_MODEL,
        base_url=NVIDIA_BASE_URL,
        credential_env=fallback_credential_env or "NVIDIA_API_KEY",
    )
    return ModelConfig(
        tasks={task: primary for task in ("chat", "reasoning", "code")},
        fallback_chain=[fallback],
    )


def configure() -> Path:
    if not os.environ.get("NVIDIA_API_KEY"):
        raise RuntimeError("NVIDIA_API_KEY is not set; configure it in the environment first.")

    fallback_env = (
        "NVIDIA_API_KEY_FALLBACK"
        if os.environ.get("NVIDIA_API_KEY_FALLBACK")
        else "NVIDIA_API_KEY"
    )
    sandbox = LocalSandbox()
    config_path = sandbox.home() / ".mimo" / "model_config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_model_config(fallback_credential_env=fallback_env).to_dict()

    temporary_path = config_path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(config_path)

    print(f"Model configuration saved to: {config_path}")
    print(f"Primary model: {PRIMARY_MODEL}")
    print(f"Fallback model: {FALLBACK_MODEL}")
    print("Tasks configured: chat, reasoning, code")
    print("Credentials are referenced by environment-variable name only; key values were not saved.")
    return config_path


def main() -> int:
    try:
        configure()
    except Exception as exc:
        print(f"Configuration failed: {type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
