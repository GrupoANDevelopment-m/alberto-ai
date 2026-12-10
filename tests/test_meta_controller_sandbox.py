"""Regression tests for MetaController skill execution isolation."""
import subprocess
from pathlib import Path

from alberto.runtime import skill_engine
from alberto.runtime.meta_controller import MetaController, SubTask


class FakeIsolatedSandbox:
    execution_isolated = True

    def __init__(self, result=None, error=None):
        self.result = result or subprocess.CompletedProcess(["python"], 0, "safe-output", "")
        self.error = error
        self.calls = []

    def home(self):
        return Path("/isolated/home")

    def run(self, cmd, *, cwd=None, timeout=60):
        self.calls.append((cmd, cwd, timeout))
        if self.error:
            raise self.error
        return self.result


def _skill_file(tmp_path, content=None):
    if content is None:
        content = "```" + "python\nprint('safe')\n" + "```"
    path = tmp_path / "SKILL.md"
    path.write_text(content, encoding="utf-8")
    return path


def test_run_skill_denies_missing_sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    result = skill_engine.run_skill("sample", [])
    assert result["ok"] is False
    assert "sandbox required" in result["error"]


def test_run_skill_denies_host_backed_sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    class HostSandbox(FakeIsolatedSandbox):
        execution_isolated = False
    result = skill_engine.run_skill("sample", [], sandbox=HostSandbox())
    assert result["ok"] is False
    assert "OS-isolated" in result["error"]


def test_run_skill_uses_sandbox_and_bounds_output(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    sandbox = FakeIsolatedSandbox(subprocess.CompletedProcess(["python"], 0, "x" * 6000, ""))
    result = skill_engine.run_skill("sample", [], sandbox=sandbox, timeout=999)
    assert result["ok"] is True
    assert len(result["stdout"]) == 4000
    assert sandbox.calls[0][1] == sandbox.home()
    assert sandbox.calls[0][2] == 300


def test_run_skill_reports_sandbox_denial(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    sandbox = FakeIsolatedSandbox(subprocess.CompletedProcess(["python"], 13, "", "policy denied"))
    result = skill_engine.run_skill("sample", [], sandbox=sandbox)
    assert result["ok"] is False
    assert result["exit_code"] == 13
    assert result["stderr"] == "policy denied"


def test_run_skill_handles_sandbox_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    result = skill_engine.run_skill("sample", [], sandbox=FakeIsolatedSandbox(error=TimeoutError()))
    assert result["ok"] is False
    assert result["error"] == "sandbox execution failed: TimeoutError"


def test_run_skill_rejects_malformed_skill(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path, "no code block"))
    result = skill_engine.run_skill("sample", [], sandbox=FakeIsolatedSandbox())
    assert result["ok"] is False
    assert result["error"] == "no executable block in skill"


def test_meta_controller_delegates_to_sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    sandbox = FakeIsolatedSandbox()
    controller = object.__new__(MetaController)
    controller.alberto = type("AlbertoStub", (), {"sandbox": FakeIsolatedSandbox(error=AssertionError("persistent sandbox must not be used")), "skill_sandbox": sandbox})()
    success, output, error = controller._try_skill(SubTask(id="1", description="run", skill="sample"))
    assert success is True
    assert output == "safe-output"
    assert error == ""
    assert len(sandbox.calls) == 1


def test_meta_controller_does_not_auto_mutate_skills():
    controller = object.__new__(MetaController)
    controller.allow_automatic_skill_mutation = False
    assert controller.allow_automatic_skill_mutation is False

def test_meta_controller_prefers_dedicated_skill_sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(skill_engine, "find_skill", lambda name: _skill_file(tmp_path))
    isolated = FakeIsolatedSandbox()
    persistent = FakeIsolatedSandbox(error=AssertionError("persistent data sandbox used"))
    controller = object.__new__(MetaController)
    controller.alberto = type("AlbertoStub", (), {
        "sandbox": persistent,
        "skill_sandbox": isolated,
    })()
    success, output, error = controller._try_skill(
        SubTask(id="2", description="run", skill="sample")
    )
    assert success is True
    assert output == "safe-output"
    assert len(isolated.calls) == 1
    assert persistent.calls == []
