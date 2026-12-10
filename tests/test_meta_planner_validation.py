"""Production-oriented contract tests for the deterministic meta planner."""
import pytest

from alberto.runtime.meta_controller import MetaController, Plan, SubTask


def test_plan_validation_rejects_unknown_dependencies():
    plan = Plan("goal", [SubTask("a", "first", depends_on=["missing"])])
    with pytest.raises(ValueError, match="unknown dependencies"):
        MetaController._validate_plan(plan)


def test_plan_validation_rejects_dependency_cycles():
    plan = Plan("goal", [
        SubTask("a", "first", depends_on=["b"]),
        SubTask("b", "second", depends_on=["a"]),
    ])
    with pytest.raises(ValueError, match="cycle"):
        MetaController._validate_plan(plan)


def test_plan_validation_rejects_duplicate_ids():
    plan = Plan("goal", [
        SubTask("same", "first"),
        SubTask("same", "second"),
    ])
    with pytest.raises(ValueError, match="duplicate subtask IDs"):
        MetaController._validate_plan(plan)


def test_plan_objective_builds_explicit_sequential_dependencies(monkeypatch):
    controller = object.__new__(MetaController)
    controller.skill_manager = type("Skills", (), {"search": lambda *a, **k: [], "recommend": lambda *a, **k: []})()
    controller.plans = {}
    controller._on_event = None
    controller._record_plan = lambda plan: None

    plan = controller.plan_objective("criar API e depois testar API")

    assert [task.description for task in plan.subtasks] == ["criar API", "testar API"]
    assert plan.subtasks[0].depends_on == []
    assert plan.subtasks[1].depends_on == ["st-1"]


def test_execute_respects_dependency_order_even_when_list_is_unsorted(monkeypatch):
    controller = object.__new__(MetaController)
    controller._on_event = None
    controller._record_plan = lambda plan: None
    executed = []

    def execute_subtask(plan, task):
        executed.append(task.id)
        task.status = "done"

    controller._execute_subtask = execute_subtask
    plan = Plan("goal", [
        SubTask("b", "second", depends_on=["a"]),
        SubTask("a", "first"),
    ])

    result = controller.execute(plan)

    assert executed == ["a", "b"]
    assert result.status == "done"


def test_execute_blocks_dependents_after_upstream_failure():
    controller = object.__new__(MetaController)
    controller._on_event = None
    controller._record_plan = lambda plan: None
    executed = []

    def execute_subtask(plan, task):
        executed.append(task.id)
        task.status = "failed"

    controller._execute_subtask = execute_subtask
    plan = Plan("goal", [
        SubTask("a", "first"),
        SubTask("b", "second", depends_on=["a"]),
    ])

    result = controller.execute(plan)

    assert executed == ["a"]
    assert result.subtasks[1].status == "blocked"
    assert result.status == "failed"


def test_plan_objective_rejects_empty_and_oversized_input():
    controller = object.__new__(MetaController)
    controller.skill_manager = type("Skills", (), {"search": lambda *a, **k: [], "recommend": lambda *a, **k: []})()
    controller.plans = {}
    controller._on_event = None
    controller._record_plan = lambda plan: None

    with pytest.raises(ValueError, match="must not be empty"):
        controller.plan_objective("   ")
    with pytest.raises(ValueError, match="12000-character"):
        controller.plan_objective("x" * 12001)
