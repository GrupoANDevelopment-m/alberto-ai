"""Meta Controller — Alberto's "executive function".

This is the layer that turns Alberto from "an agent with skills" into
"a platform that knows which skills to use when".

Cycle:
  1. OBJECTIVE: accept a high-level goal
  2. PLANNING: decompose into subtasks, pick initial skills
  3. EXECUTION: run subtasks via Skill Manager
  4. MONITOR: detect errors, obstacles
  5. RESEARCH: if blocked, search the web/local skills for solutions
  6. LEARN: extract lesson learned
  7. CREATE SKILL: if obstacle is novel, create a new skill
  8. EVOLVE: if a skill failed, evolve it (add improvements)
  9. UPDATE MEMORY: persist knowledge
  10. CONTINUE: re-evaluate, repeat

The MetaController orchestrates all of this.
"""
from __future__ import annotations
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


@dataclass
class SubTask:
    """A unit of work within a Plan."""
    id: str
    description: str
    skill: Optional[str] = None  # chosen skill
    depends_on: List[str] = field(default_factory=list)
    status: str = "pending"  # pending | running | done | failed | blocked
    output: Any = None
    error: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3
    started_at: Optional[float] = None
    finished_at: Optional[float] = None


@dataclass
class Plan:
    """Decomposed objective."""
    objective: str
    subtasks: List[SubTask] = field(default_factory=list)
    status: str = "planning"  # planning | executing | blocked | done | failed
    iterations: int = 0
    context: Dict[str, Any] = field(default_factory=dict)


class SkillManager:
    """Manages the skill catalog: load, search, recommend, evolve.

    Builds a semantic-ish index from skill metadata (name + description + tags)
    and tracks per-skill statistics: success_count, fail_count, avg_time, last_used.
    """
    def __init__(self, alberto):
        self.alberto = alberto
        self.index = {}  # name -> metadata + stats
        self._load_all()
        self._stats_path = alberto.sandbox.home() / ".mimo" / "skill_stats.json"
        self._load_stats()

    def _load_all(self) -> None:
        from alberto.upstream_bridge import list_upstream_skills
        for s in list_upstream_skills():
            self.index[s["name"]] = {
                "name": s["name"],
                "description": s.get("description", ""),
                "category": s.get("category", ""),
                "tags": s.get("tags", []),
                "path": s.get("path", ""),
                "version": s.get("version", "0.0.0"),
                "stats": {
                    "success": 0, "fail": 0,
                    "total_time": 0.0, "last_used": None,
                }
            }

    def _load_stats(self) -> None:
        if self._stats_path.exists():
            try:
                stats = json.loads(self._stats_path.read_text())
                for name, s in stats.items():
                    if name in self.index:
                        self.index[name]["stats"].update(s)
                    else:
                        # Auto-register dynamic skill from stats
                        self.index[name] = {
                            "name": name, "description": "(dynamic)",
                            "category": "dynamic", "tags": [], "path": "",
                            "version": "0.0.0", "stats": dict(s),
                        }
            except Exception:
                pass
        else:
            self._stats_path.parent.mkdir(parents=True, exist_ok=True)
            self._save_stats()

    def _save_stats(self) -> None:
        data = {n: m["stats"] for n, m in self.index.items()}
        self._stats_path.write_text(json.dumps(data, indent=2))

    def total(self) -> int:
        return len(self.index)

    def list_skills(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        skills = list(self.index.values())
        if category:
            skills = [s for s in skills if s["category"] == category]
        return skills

    def search(self, query: str, *, limit: int = 10,
               min_score: float = 0.0) -> List[Dict[str, Any]]:
        """Find best-matching skills for a query.

        Scoring: word overlap on name/description/tags + category bonus.
        """
        q_words = set(re.findall(r"\w+", query.lower()))
        scored = []
        for s in self.index.values():
            text = (s["name"] + " " + s["description"] + " " +
                    " ".join(s["tags"]) + " " + s["category"]).lower()
            score = sum(1 for w in q_words if w in text) / max(len(q_words), 1)
            # Bonus for category match
            if s["category"].lower() in query.lower():
                score += 0.2
            # Penalty for skills that have failed a lot
            stats = s["stats"]
            if stats["fail"] > 0 and stats["success"] == 0:
                score -= 0.3
            if score >= min_score:
                scored.append({"skill": s, "score": round(score, 3)})
        scored.sort(key=lambda x: -x["score"])
        return scored[:limit]

    def recommend(self, task_description: str, *, top: int = 3) -> List[Dict[str, Any]]:
        """Recommend the top-N skills for a task. Considers success rate."""
        candidates = self.search(task_description, limit=top * 3)
        # Re-rank by score + success_rate
        for c in candidates:
            stats = c["skill"]["stats"]
            total = stats["success"] + stats["fail"]
            if total > 0:
                success_rate = stats["success"] / total
                c["score"] = c["score"] * 0.7 + success_rate * 0.3
        candidates.sort(key=lambda x: -x["score"])
        return candidates[:top]

    def record_outcome(self, skill_name: str, *, success: bool, duration: float = 0.0) -> None:
        """Record that a skill was used. Updates stats."""
        if skill_name not in self.index:
            # Auto-register unknown skill (for dynamic skill creation)
            self.index[skill_name] = {
                "name": skill_name, "description": "(auto-registered)",
                "category": "dynamic", "tags": [], "path": "",
                "version": "0.0.0",
                "stats": {"success": 0, "fail": 0, "total_time": 0.0, "last_used": None}
            }
        stats = self.index[skill_name]["stats"]
        if success:
            stats["success"] += 1
        else:
            stats["fail"] += 1
        stats["total_time"] += duration
        stats["last_used"] = time.time()
        self._save_stats()

    def get_stats(self, skill_name: str) -> Dict[str, Any]:
        if skill_name not in self.index:
            return {}
        return self.index[skill_name]["stats"]

    def get_top_performers(self, *, n: int = 10) -> List[Dict[str, Any]]:
        """Skills with highest success rate (min 5 uses)."""
        performers = []
        for s in self.index.values():
            stats = s["stats"]
            total = stats["success"] + stats["fail"]
            if total < 1:
                continue
            rate = stats["success"] / total
            performers.append({"name": s["name"], "category": s["category"],
                              "success": stats["success"], "fail": stats["fail"],
                              "success_rate": round(rate, 3)})
        performers.sort(key=lambda x: -x["success_rate"])
        return performers[:n]

    def get_failure_prone(self, *, n: int = 10) -> List[Dict[str, Any]]:
        """Skills that fail most often."""
        failures = []
        for s in self.index.values():
            stats = s["stats"]
            if stats["fail"] > 0:
                failures.append({"name": s["name"], "category": s["category"],
                                "success": stats["success"], "fail": stats["fail"]})
        failures.sort(key=lambda x: -x["fail"])
        return failures[:n]


class MetaController:
    """The executive function. Runs the full cycle."""
    def __init__(self, alberto):
        self.alberto = alberto
        self.skill_manager = SkillManager(alberto)
        self.researcher = alberto.researcher
        self.learner = alberto.learner
        self.plans: Dict[str, Plan] = {}
        self._on_event: Optional[Callable[[str, Dict], None]] = None
        # Plan history (for auditing)
        self._history_path = alberto.sandbox.home() / ".mimo" / "meta_history.json"
        self._history: List[Dict] = []
        if self._history_path.exists():
            try:
                self._history = json.loads(self._history_path.read_text())
            except Exception:
                self._history = []
        self._save_history()

    def on_event(self, callback: Callable[[str, Dict], None]) -> None:
        """Subscribe to meta-controller events (plan_created, subtask_done, etc)."""
        self._on_event = callback

    def _emit(self, event: str, data: Dict) -> None:
        if self._on_event:
            try:
                self._on_event(event, data)
            except Exception:
                pass

    def _save_history(self) -> None:
        self._history_path.parent.mkdir(parents=True, exist_ok=True)
        # Keep only last 50 plans
        self._history = self._history[-50:]
        self._history_path.write_text(json.dumps(self._history, indent=2, default=str))

    def plan_objective(self, objective: str) -> Plan:
        """Build a bounded, auditable dependency plan from a user objective.

        This deterministic planner deliberately does not pretend to be an LLM
        planner: it creates conservative sequential steps and validates the
        dependency graph before any skill can execute.
        """
        if not isinstance(objective, str):
            raise TypeError("objective must be a string")
        objective = objective.strip()
        if not objective:
            raise ValueError("objective must not be empty")
        if len(objective) > 12000:
            raise ValueError("objective exceeds the 12000-character planning limit")

        plan = Plan(objective=objective)
        subtasks = self._decompose(objective)
        for i, description in enumerate(subtasks):
            skill_name = self._pick_skill(description)
            plan.subtasks.append(SubTask(
                id=f"st-{i+1}",
                description=description,
                skill=skill_name,
                depends_on=[f"st-{i}"] if i > 0 else [],
            ))
        self._validate_plan(plan)
        plan.status = "executing"
        self.plans[objective] = plan
        self._record_plan(plan)
        self._emit("plan_created", {
            "objective": objective,
            "subtasks": len(plan.subtasks),
            "dependency_edges": sum(len(st.depends_on) for st in plan.subtasks),
        })
        return plan

    def _decompose(self, objective: str) -> List[str]:
        """Conservatively split explicit steps; never infer hidden capabilities."""
        parts = re.split(
            r"\s+(?:e depois|depois|em seguida|then|and then|e)\s+|"
            r"\s*;\s*|\n+|\.\s+(?=[A-ZÀ-Ú])",
            objective,
            flags=re.IGNORECASE,
        )
        parts = [p.strip(" \t\r\n.;") for p in parts if p.strip(" \t\r\n.;")]
        return parts or [objective.strip()]

    @staticmethod
    def _validate_plan(plan: Plan) -> None:
        """Reject malformed dependency graphs before execution."""
        if not isinstance(plan, Plan):
            raise TypeError("plan must be a Plan instance")
        ids = [st.id for st in plan.subtasks]
        if len(ids) != len(set(ids)):
            raise ValueError("plan contains duplicate subtask IDs")
        known = set(ids)
        graph = {}
        for st in plan.subtasks:
            if not st.id or not isinstance(st.description, str) or not st.description.strip():
                raise ValueError("each subtask requires an ID and non-empty description")
            if len(st.depends_on) != len(set(st.depends_on)):
                raise ValueError(f"subtask {st.id} contains duplicate dependencies")
            unknown = set(st.depends_on) - known
            if unknown:
                raise ValueError(f"subtask {st.id} has unknown dependencies: {sorted(unknown)}")
            if st.id in st.depends_on:
                raise ValueError(f"subtask {st.id} cannot depend on itself")
            graph[st.id] = list(st.depends_on)

        visiting, visited = set(), set()
        def visit(node):
            if node in visiting:
                raise ValueError("plan dependency graph contains a cycle")
            if node in visited:
                return
            visiting.add(node)
            for dependency in graph[node]:
                visit(dependency)
            visiting.remove(node)
            visited.add(node)
        for node in graph:
            visit(node)

    def _pick_skill(self, task: str) -> Optional[str]:
        """Pick a recommended skill only when the task has lexical relevance.

        Recommendation statistics may rank a historically successful but unrelated
        skill first. The lexical gate prevents that fallback and lets execution
        block safely when no relevant capability is available.
        """
        relevant = self.skill_manager.search(task, limit=5, min_score=0.1)
        if not relevant:
            return None
        relevant_names = {
            item.get("skill", {}).get("name")
            for item in relevant
            if isinstance(item, dict) and isinstance(item.get("skill"), dict)
        }
        recs = self.skill_manager.recommend(task, top=5)
        for item in recs:
            skill = item.get("skill", {}) if isinstance(item, dict) else {}
            name = skill.get("name") if isinstance(skill, dict) else None
            if name in relevant_names:
                return name
        first = relevant[0].get("skill", {})
        return first.get("name") if isinstance(first, dict) else None

    def execute(self, plan: Plan) -> Plan:
        """Execute only validated, dependency-ready tasks; fail closed on bad plans."""
        self._validate_plan(plan)
        self._emit("execute_start", {"objective": plan.objective})
        by_id = {st.id: st for st in plan.subtasks}
        pending = {st.id for st in plan.subtasks if st.status not in {"done", "failed", "blocked"}}
        completed = {st.id for st in plan.subtasks if st.status == "done"}

        while pending:
            ready = [
                by_id[task_id] for task_id in pending
                if all(dep in completed for dep in by_id[task_id].depends_on)
            ]
            if not ready:
                for task_id in sorted(pending):
                    st = by_id[task_id]
                    unmet = [dep for dep in st.depends_on if dep not in completed]
                    st.status = "blocked"
                    st.error = "dependency not completed: " + ", ".join(unmet)
                    st.finished_at = time.time()
                    self._emit("subtask_blocked", {"id": st.id, "reason": st.error})
                break

            for st in sorted(ready, key=lambda item: item.id):
                if st.id not in pending:
                    continue
                self._execute_subtask(plan, st)
                pending.remove(st.id)
                if st.status == "done":
                    completed.add(st.id)

        statuses = [st.status for st in plan.subtasks]
        if all(status == "done" for status in statuses):
            plan.status = "done"
        elif any(status == "failed" for status in statuses):
            plan.status = "failed"
        else:
            plan.status = "blocked"
        plan.iterations += 1
        self._emit("execute_end", {"objective": plan.objective, "status": plan.status})
        self._record_plan(plan)
        return plan

    def _execute_subtask(self, plan: Plan, st: SubTask) -> None:
        """Execute one subtask, with full cycle (execute → monitor → research → learn → create skill)."""
        st.started_at = time.time()
        st.status = "running"
        st.attempts += 1
        self._emit("subtask_start", {"id": st.id, "description": st.description, "skill": st.skill})
        if not st.skill:
            st.status = "blocked"
            st.error = "no skill chosen"
            self._emit("subtask_blocked", {"id": st.id, "reason": "no skill chosen"})
            return
        # Try to run
        success, output, error = self._try_skill(st)
        if success:
            st.status = "done"
            st.output = output
            self.skill_manager.record_outcome(st.skill, success=True,
                                              duration=time.time() - st.started_at)
            self._emit("subtask_done", {"id": st.id, "skill": st.skill})
            return
        # A policy denial is not a skill failure. Do not research around,
        # mutate, evolve, or create skills to bypass an execution boundary.
        st.error = error
        if isinstance(error, str) and error.startswith("skill execution refused:"):
            st.status = "blocked"
            st.finished_at = time.time()
            self._emit("subtask_blocked", {
                "id": st.id, "reason": "execution policy denied the operation"
            })
            return

        # Failure path: research, learn, evolve, create new skill
        self.skill_manager.record_outcome(st.skill, success=False,
                                          duration=time.time() - st.started_at)
        # Detect obstacle
        obstacle = self._detect_obstacle(st)
        if obstacle:
            self._emit("obstacle_detected", {"id": st.id, "obstacle": obstacle})
            # 1. Research
            research = self.researcher.search(obstacle, sources=["local_skills", "duckduckgo"], limit=3)
            self._emit("research_done", {"id": st.id, "sources": list(research["sources"].keys())})
            # 2. Lesson learned
            self.learner.lesson_learned(
                mistake=f"skill '{st.skill}' failed: {obstacle}",
                why=error or "unknown",
                fix=f"see research results: {research.get('total_hits', 0)} hits",
                context=st.description,
                severity="warning",
            )
            # 3. Try evolved skill
            evolved = self._try_evolve_skill(st.skill, error, obstacle)
            if evolved:
                # Retry with evolved skill
                self._emit("skill_evolved", {"name": st.skill, "path": str(evolved)})
                success2, output2, _ = self._try_skill(st, skill_override=st.skill)
                if success2:
                    st.status = "done"
                    st.output = output2
                    st.error = None
                    st.finished_at = time.time()
                    self.skill_manager.record_outcome(
                        st.skill, success=True, duration=time.time() - (st.started_at or st.finished_at)
                    )
                    self._emit("subtask_recovered", {"id": st.id})
                    return
            # 4. Create new skill if obstacle is novel
            if research.get("total_hits", 0) == 0:
                new_skill = self.learner.overcome_obstacle(
                    obstacle, tried=[st.skill], workaround=f"see research cache"
                )
                if new_skill:
                    self._emit("skill_created", {"path": str(new_skill)})
        # Final status
        st.status = "failed" if st.attempts >= st.max_attempts else "blocked"
        st.finished_at = time.time()
        self._emit("subtask_failed", {"id": st.id, "status": st.status, "attempts": st.attempts})

    def _try_skill(self, st: SubTask, *, skill_override: Optional[str] = None) -> tuple:
        """Execute a skill only through the configured sandbox boundary.

        LocalSandbox and NemoClaw's host fallback execute processes on the host;
        they are not OS isolation. Refuse untrusted skill code there unless an
        operator explicitly opts into that development-only risk.
        """
        skill_name = skill_override or st.skill
        if not skill_name:
            return False, None, "no skill"

        get_skill_sandbox = getattr(self.alberto, "get_skill_sandbox", None)
        sandbox = get_skill_sandbox() if callable(get_skill_sandbox) else getattr(self.alberto, "sandbox", None)
        if sandbox is None or not callable(getattr(sandbox, "run", None)):
            return False, None, "skill execution refused: configured sandbox is unavailable"

        isolation = getattr(sandbox, "isolation_level", None)
        docker_isolated = isolation == "docker-container" or getattr(sandbox, "_mode", None) == "docker"
        allow_host = os.environ.get("ALBERTO_ALLOW_HOST_SKILL_EXECUTION", "").strip().lower() in {
            "1", "true", "yes", "on"
        }
        if not docker_isolated and not allow_host:
            return (
                False, None,
                "skill execution refused: Docker isolation is required; "
                "host execution requires explicit ALBERTO_ALLOW_HOST_SKILL_EXECUTION=1",
            )

        from alberto.runtime.skill_engine import run_skill
        result = run_skill(skill_name, [], sandbox=sandbox, timeout=10)
        if not result.get("ok"):
            error = str(result.get("error") or result.get("stderr") or "skill returned a non-zero exit code")
            if error.startswith("untrusted user skill refused:"):
                error = f"skill execution refused: {error}"
            return False, result.get("stdout"), error[:1000]
        return True, result.get("stdout", ""), ""

    def _try_evolve_skill(self, name: str, error: str, obstacle: str):
        """Evolve a skill after failure."""
        try:
            return self.learner.evolve_skill(
                name,
                improvements=f"Auto-evolved after failure: {obstacle}\nError: {error}\nAdded: better error handling",
            )
        except Exception:
            return None

    def _detect_obstacle(self, st: SubTask) -> Optional[str]:
        """Extract obstacle from error/output."""
        if st.error:
            return st.error[:200]
        return None

    def _record_plan(self, plan: Plan) -> None:
        self._history.append({
            "objective": plan.objective,
            "status": plan.status,
            "iterations": plan.iterations,
            "subtasks": [{"id": s.id, "description": s.description, "skill": s.skill,
                          "status": s.status, "error": s.error} for s in plan.subtasks],
            "at": time.time(),
        })
        self._save_history()

    def get_history(self, *, limit: int = 10) -> List[Dict]:
        return self._history[-limit:]


def main(argv: List[str]) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="alberto meta")
    sub = p.add_subparsers(dest="cmd", required=True)
    p_p = sub.add_parser("plan")
    p_p.add_argument("objective")
    p_p.add_argument("--run", action="store_true")
    p_s = sub.add_parser("skills")
    p_s.add_argument("action", choices=["list", "search", "recommend", "stats", "top", "failures"])
    p_s.add_argument("args", nargs="*")
    p_s.add_argument("--limit", type=int, default=10)
    p_s.add_argument("--query", default="")
    p_h = sub.add_parser("history")
    p_h.add_argument("--limit", type=int, default=10)
    args = p.parse_args(argv)
    from alberto import Alberto
    a = Alberto()
    mc = MetaController(a)
    if args.cmd == "plan":
        plan = mc.plan_objective(args.objective)
        print(f"Plan: {plan.objective}")
        for st in plan.subtasks:
            print(f"  - {st.id}: {st.description[:60]} → skill={st.skill}")
        if args.run:
            print("\nExecuting...")
            plan = mc.execute(plan)
            print(f"Status: {plan.status}")
            for st in plan.subtasks:
                print(f"  {st.id}: {st.status} skill={st.skill}")
    elif args.cmd == "skills":
        if args.action == "list":
            print(f"{mc.skill_manager.total()} skills managed")
        elif args.action == "search":
            q = " ".join(args.args) or args.query
            for r in mc.skill_manager.search(q, limit=args.limit):
                print(f"  {r['score']:.2f} {r['skill']['name']:30s} [{r['skill']['category']}]")
        elif args.action == "recommend":
            q = " ".join(args.args) or args.query
            for r in mc.skill_manager.recommend(q, top=args.limit):
                s = r["skill"]
                print(f"  {r['score']:.2f} {s['name']:30s} [{s['category']}] — {s['description'][:60]}")
        elif args.action == "stats":
            for n, m in list(mc.skill_manager.index.items())[:args.limit]:
                stats = m["stats"]
                print(f"  {n:30s} ok={stats['success']} fail={stats['fail']} last={stats.get('last_used')}")
        elif args.action == "top":
            for p in mc.skill_manager.get_top_performers(n=args.limit):
                print(f"  {p['name']:30s} {p['success_rate']*100:.0f}% ({p['success']}/{p['success']+p['fail']})")
        elif args.action == "failures":
            for p in mc.skill_manager.get_failure_prone(n=args.limit):
                print(f"  {p['name']:30s} fails={p['fail']}")
    elif args.cmd == "history":
        for h in mc.get_history(limit=args.limit):
            print(f"  {h['objective'][:60]:60s} → {h['status']} ({h['iterations']}x)")
    a.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
