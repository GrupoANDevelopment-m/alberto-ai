"""Optional real Docker runtime validation for the NemoClaw sandbox."""
import os

import pytest


def test_nemoclaw_container_enforces_isolation_and_executes():
    if os.environ.get("ALBERTO_RUN_DOCKER_TESTS") != "1":
        pytest.skip("set ALBERTO_RUN_DOCKER_TESTS=1 on a Docker-enabled runner to run this integration test")
    docker = pytest.importorskip("docker")
    from alberto.sandbox.base import NemoClawSandbox

    NemoClawSandbox._docker_available = None
    try:
        client = docker.from_env(timeout=2)
        client.ping()
    except Exception as exc:
        pytest.skip(f"Docker daemon unavailable: {type(exc).__name__}")

    sandbox = NemoClawSandbox("alberto-ci-isolation-test")
    if getattr(sandbox, "_mode", None) != "docker":
        sandbox.cleanup()
        pytest.skip("NemoClaw Docker isolation unavailable; host fallback is not a security boundary")

    try:
        container = sandbox._container
        container.reload()
        attrs = container.attrs
        host = attrs.get("HostConfig", {})
        config = attrs.get("Config", {})

        assert host.get("NetworkMode") == "none"
        assert host.get("ReadonlyRootfs") is True
        assert "ALL" in (host.get("CapDrop") or [])
        assert host.get("PidsLimit") == 100
        assert 0 < host.get("Memory", 0) <= 256 * 1024 * 1024
        assert any("no-new-privileges" in item for item in (host.get("SecurityOpt") or []))
        assert config.get("User") == "1000:1000"

        result = sandbox.run(
            ["bash", "-lc", "python3 -c \"print('NEMOCLAW_ISOLATED_EXEC_OK')\""],
            cwd=sandbox.home(),
            timeout=15,
        )
        assert result.returncode == 0, result.stderr
        assert "NEMOCLAW_ISOLATED_EXEC_OK" in result.stdout
    finally:
        sandbox.cleanup()
