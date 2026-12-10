from pathlib import Path

from scripts import configure_nvidia


class FakeSandbox:
    def __init__(self, home):
        self._home = home

    def home(self):
        return self._home


def test_build_model_config_sets_three_tasks_and_fallback():
    config = configure_nvidia.build_model_config(
        fallback_credential_env="NVIDIA_API_KEY_FALLBACK"
    )
    assert set(config.tasks) == {"chat", "reasoning", "code"}
    assert all(spec.model_id == configure_nvidia.PRIMARY_MODEL for spec in config.tasks.values())
    assert len(config.fallback_chain) == 1
    assert config.fallback_chain[0].model_id == configure_nvidia.FALLBACK_MODEL
    assert config.fallback_chain[0].credential_env == "NVIDIA_API_KEY_FALLBACK"


def test_configure_persists_only_credential_names(monkeypatch, tmp_path):
    monkeypatch.setenv("NVIDIA_API_KEY", "primary-secret-value")
    monkeypatch.setenv("NVIDIA_API_KEY_FALLBACK", "fallback-secret-value")
    monkeypatch.setattr(
        configure_nvidia,
        "LocalSandbox",
        lambda: FakeSandbox(tmp_path),
    )

    path = configure_nvidia.configure()
    payload = path.read_text(encoding="utf-8")

    assert path == tmp_path / ".mimo" / "model_config.json"
    assert "primary-secret-value" not in payload
    assert "fallback-secret-value" not in payload
    assert '"credential_env": "NVIDIA_API_KEY"' in payload
    assert '"credential_env": "NVIDIA_API_KEY_FALLBACK"' in payload
    assert configure_nvidia.PRIMARY_MODEL in payload
    assert configure_nvidia.FALLBACK_MODEL in payload


def test_configure_requires_primary_key(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    try:
        configure_nvidia.configure()
    except RuntimeError as exc:
        assert "NVIDIA_API_KEY is not set" in str(exc)
    else:
        raise AssertionError("configuration must refuse missing primary credential")
