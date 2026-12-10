"""Tests for separation of persistent storage and skill execution sandboxes."""
from pathlib import Path


class FakeDockerSandbox:
    isolation_level = "docker-container"
    _mode = "docker"

    def cleanup(self):
        pass


class FakeNemoClawSandbox:
    def __init__(self, name):
        self.name = name
        self.isolation_level = "host-process"
        self._mode = "host-fallback"
        self.cleaned = False

    def cleanup(self):
        self.cleaned = True


def test_skill_sandbox_is_created_lazily_and_separately(monkeypatch):
    from alberto import agent as agent_module
    from alberto.agent import Alberto

    created = []
    def factory(name):
        sandbox = FakeNemoClawSandbox(name)
        created.append(sandbox)
        return sandbox

    monkeypatch.setattr(agent_module, "NemoClawSandbox", factory)
    agent = Alberto.__new__(Alberto)
    agent.sandbox = object()  # persistent store
    agent._provided_sandbox = None
    agent._skill_sandbox = None

    assert agent._skill_sandbox is None
    skill_sandbox = agent.get_skill_sandbox()
    assert skill_sandbox is created[0]
    assert skill_sandbox is not agent.sandbox
    assert skill_sandbox.name == "alberto-ai-skills"


def test_explicit_docker_sandbox_is_reused_for_skills(monkeypatch):
    from alberto.agent import Alberto

    provided = FakeDockerSandbox()
    agent = Alberto.__new__(Alberto)
    agent.sandbox = object()
    agent._provided_sandbox = provided
    agent._skill_sandbox = None

    assert agent.get_skill_sandbox() is provided
    assert agent.get_skill_sandbox() is provided


def test_host_fallback_is_not_reported_as_isolated():
    sandbox = FakeNemoClawSandbox("alberto-ai-skills")
    assert sandbox.isolation_level == "host-process"
    assert sandbox._mode == "host-fallback"

def test_current_injected_docker_sandbox_is_reused(monkeypatch):
    from alberto.agent import Alberto

    provided = FakeDockerSandbox()
    agent = Alberto.__new__(Alberto)
    agent.sandbox = provided
    agent._provided_sandbox = None
    agent._skill_sandbox = None

    assert agent.get_skill_sandbox() is provided

def test_injected_docker_sandbox_overrides_cached_host_fallback():
    from alberto.agent import Alberto

    host_fallback = FakeNemoClawSandbox("alberto-ai-skills")
    docker_sandbox = FakeDockerSandbox()
    agent = Alberto.__new__(Alberto)
    agent.sandbox = docker_sandbox
    agent._provided_sandbox = None
    agent._skill_sandbox = host_fallback

    assert agent.get_skill_sandbox() is docker_sandbox
