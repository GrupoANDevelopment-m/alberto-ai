# Alberto AI — v1.8.4 (hardening in progress)

**Alberto AI** is a modular Python agent framework that combines model routing, tool execution, persistent conversations, workflows, personas, skills, browser integrations, and a configurable sandbox. The project contains Alberto-owned orchestration code alongside vendored/upstream components; integration depth varies by subsystem.

> **Security status:** experimental. The CI regression suite is useful evidence, not a security certification. Do not expose an instance to untrusted users or allow unrestricted autonomous shell/skill execution without a properly configured isolation boundary and reviewed policy.

## What it does

- **Model access and routing:** OpenAI-compatible providers, configurable models, chat and tool-calling paths.
- **Tools and runtime:** file operations, shell/terminal execution, patch application, browser/search integrations, memory, tasks, and workflow/skill invocation.
- **Agent orchestration:** personas, YAML workflows, routing, conversations, and selected self-healing utilities.
- **Interfaces:** command-line interface (`alberto`) and HTTP/web interface (`alberto-serve`).
- **Quality tooling:** offline regression tests, security-focused tests, and a live-provider quality/latency benchmark.

Capabilities depend on installed optional components, provider credentials, network access, and sandbox mode. A listed tool or upstream directory does not by itself prove that every upstream feature is fully integrated or production-safe.

## MiMo application generation

The `mimo_app_create` tool uses MiMo's `spec → tdd → review` planning pipeline, then asks the configured MiMo engine to generate the application source. The generated manifest must contain exactly two files: `frontend/src/App.tsx` and `backend/main.py`. The tool rejects malformed manifests, unexpected paths, oversized source files, non-allowlisted imports, invalid Python syntax, prohibited dynamic-code operations, and a failed source review. It writes generated source only after these gates pass.

This is a constrained generation path, not arbitrary autonomous code execution. The tool keeps the scaffold's dependency manifests fixed and **does not execute generated source**. The generated frontend is not yet verified by a real Node/Vite build, and the generated backend is not started automatically; validate both in an isolated disposable environment before deployment. The standalone `alberto app create` command remains a deterministic scaffold generator.

## Installation

See [INSTALL-LOCAL.md](INSTALL-LOCAL.md) for the verified local setup, NVIDIA model configuration, persistent storage, skill sandbox, and optional OmniRoute gateway.


Python 3.11 is the CI-tested version.

```bash
git clone https://github.com/GrupoANDevelopment-m/alberto-ai.git
cd alberto-ai
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

System dependencies may be required for specific document, browser, or vision features. The CI workflow installs `poppler-utils`; browser features may also require Playwright browser binaries.

## Configure a model provider

Set credentials through environment variables. Never commit API keys to the repository or put them in examples, logs, or screenshots.

```bash
export NVIDIA_API_KEY="your-provider-key"
alberto model set chat nvidia google/diffusiongemma-26b-a4b-it https://integrate.api.nvidia.com/v1 NVIDIA_API_KEY
alberto chat "Olá, Alberto. Responde em português."
```

Use a provider and model that are currently enabled for your account. Provider/model availability, pricing, quotas, and multimodal support are external dependencies and can change.

Start the HTTP interface when needed:

```bash
alberto-serve --host 127.0.0.1 --port 8741
```

Keep the server bound to localhost during development. Production mode now refuses to start without a strong API token, requires a Bearer token on API routes, disables interactive API documentation, and redacts unhandled exception details from HTTP responses. This is a baseline control, not a substitute for TLS, a reverse proxy, rate limiting, network policy, or external security review.

For a production-mode local service, set a cryptographically random token (at least 32 characters) and keep it in a secrets manager or protected environment file:

```bash
export ALBERTO_ENV=production
export ALBERTO_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
alberto-serve --host 127.0.0.1 --port 8741
```

Clients must send `Authorization: Bearer <ALBERTO_API_TOKEN>` on `/api/*` requests. Put the service behind a TLS-terminating reverse proxy before remote access. The watchdog launcher now defaults to loopback; explicitly binding it to a public interface should only happen behind a reviewed ingress/proxy and firewall policy. The token must never be committed to the repository or written to logs. In production, watchdog-triggered automatic self-healing (which can mutate files/configuration) is disabled by default. Set `ALBERTO_AUTO_HEAL=1` only after reviewing the repair policy, backup strategy, and rollback path.

## Sandbox and execution safety

Alberto supports more than one sandbox mode. **These modes do not provide equivalent security.**

| Configuration | Meaning | Appropriate use |
|---|---|---|
| `ALBERTO_SANDBOX_KIND=local` (default when no mode is configured) | Runs commands as host processes under the current OS user. Workspace path checks are defense-in-depth, not an OS isolation boundary. | Local development and trusted testing only. |
| `ALBERTO_SANDBOX_KIND=nemoclaw` | Selects the NemoClaw/Docker-backed sandbox implementation. Actual isolation still depends on Docker being available and the container being configured correctly. | Preferred starting point for controlled execution; verify the deployed container policy. |
| `ALBERTO_REQUIRE_DOCKER=1` | Requires the NemoClaw mode. If a conflicting sandbox mode is explicitly configured, initialization fails rather than silently downgrading to host execution. | Environments where host-process fallback is unacceptable. |

For a Docker-required run, configure both variables explicitly:

```bash
export ALBERTO_REQUIRE_DOCKER=1
export ALBERTO_SANDBOX_KIND=nemoclaw
alberto --help
```

The application must fail to initialize if Docker isolation cannot be established. Do not interpret a class name, a passing unit test, or a successful CLI launch as proof of container isolation. Validate the effective runtime mode and Docker security options in the deployment environment.

**NemoClaw tool-adapter status:** the Hermes wrappers for sandbox management, shield status, inference-provider discovery, backup/restore/upgrade, and policy mutation are not yet connected to the live NemoClaw CLI. They now fail closed and report the operation/configuration as unavailable rather than returning simulated success or claiming unverified shields/providers are active. The sandbox mode described above is a separate runtime selection and must be validated independently.

### Additional execution controls

- Treat downloaded or locally installed skills as executable code. Review provenance and permissions before enabling them.
- Learner-generated skills under `skills/user` require explicit operator approval before execution. Set `ALBERTO_ALLOW_UNTRUSTED_SKILL_EXECUTION=1` only after reviewing the skill source; this does not replace Docker isolation or least privilege.
- Do not treat shell-command blocklists as a complete security boundary.
- Keep provider keys and other secrets outside skill workspaces and child-process environments where possible.
- Use least-privilege service accounts, filesystem restrictions, network egress controls, resource limits, timeouts, and disposable workspaces.
- Keep human approval for destructive actions, permission changes, deployments, and self-healing operations that mutate the host.
- Back up persistent memory/configuration before upgrades or repair operations.

## Test strategy

The GitHub Actions workflow runs targeted suites on Python 3.11. It checks dependency consistency (`pip check`), compiles Python sources, separates offline regressions from provider-dependent tests, runs CLI smoke checks, and supports manual runs through the Actions tab (`workflow_dispatch`). Tests marked as network-, LLM-, or slow-dependent are excluded from the offline regression job; therefore, a green CI run is **not** evidence that live provider integrations, browser access, or all optional features work in the deployment environment.

Run the same principal offline regression suites locally:

```bash
export ALBERTO_OFFLINE=1
unset NVIDIA_API_KEY OPENAI_API_KEY
python -m pytest \
  tests/test_v15_unit.py \
  tests/test_v15_components.py \
  tests/test_v17_security.py \
  tests/test_file_read_security.py \
  tests/test_self_healing_control.py \
  tests/test_self_healing_safety.py \
  tests/test_multiedit_security.py \
  tests/test_alberto_cli_tool_security.py \
  tests/test_v184_sandbox.py \
  tests/test_security_policy_fail_closed.py \
  tests/test_sandbox_config.py \
  tests/test_skill_execution_security.py \
  tests/test_webfetch_ssrf.py \
  tests/test_shell_sandbox_routing.py \
  tests/test_hermes_sandbox_routing.py \
  tests/test_function_caller_hardening.py \
  tests/test_integration_adapters.py \
  tests/test_agent_core_hardening.py \
  tests/test_smart_router_hardening.py \
  tests/test_extensions_hardening.py \
  tests/test_app_tester_hardening.py \
  tests/test_server_production_security.py \
  tests/test_server_launcher_security.py \
  tests/test_benchmark_alberto.py \
  tests/test_no_embedded_credentials.py -v --tb=short

python -m pytest tests/test_cli_smoke.py -v --tb=short
```

The CI workflow also runs selected integration and workflow-consistency tests with network/LLM/slow tests deselected. Use the workflow definition as the source of truth for the exact test selection.

## Live quality and latency benchmark

The benchmark sends **real prompts through Alberto's configured model route**. It does not generate replacement model responses. Provider errors are recorded as failures; they must not be counted as model-quality successes.

```bash
export NVIDIA_API_KEY="your-provider-key"
# Configure a model route before running the benchmark.
python scripts/benchmark_alberto.py --repeats 1 --pause 0.25
```

The default suite checks exact instruction following, arithmetic, structured JSON, line formatting, simple classification, multilingual output, and a basic logical condition. It reports case pass rate, errors, mean/median/p95 latency, and per-category metrics in a JSON report under `benchmark-results/`.

For a more stable comparison, run multiple repeats under the same provider, model, prompt suite, network conditions, and configuration. Record the commit SHA, model/provider, timestamp, and sandbox mode alongside the results. This benchmark is a small baseline—not a comprehensive reasoning benchmark—and it does not currently report reliable token usage or cost. A live run requires working provider credentials and was not executed by CI.

## Current verification and known limits

- Last fully confirmed green CI before the current hardening batch: **897 passed, 2 skipped, 7 deselected**, with **51% combined line/branch coverage** on Python 3.11. See [CI run 38702416355](https://github.com/GrupoANDevelopment-m/alberto-ai/actions/runs/38702416355). This figure predates the latest MiMo-generation, dependency-planning, and skill-approval changes; their coverage must be measured by the current CI run before updating the baseline. Codecov returned HTTP 429, but the local coverage report was generated. The project goal remains 100% coverage; the final live-LLM conversation test is intentionally gated on closing critical gaps and meeting that goal.
- The CI suite deliberately skips or deselects provider/network-dependent tests. Those integrations require separate, credentialed end-to-end verification.
- Security changes include fail-closed shell execution when no sandbox is configured, sandbox-confined directory changes, safer patch application, sandbox-backed skill execution, SSRF-focused URL checks, enforcement of `ALBERTO_REQUIRE_DOCKER` at agent initialization, path confinement for extension installation/registry/uninstall/skill creation, rejection of built-in skill source traversal and plaintext HTTP Git sources, provider URL validation before credentials are sent, and production-mode API authentication with error redaction.
- The app performance tester now rejects invalid request/concurrency inputs, refuses non-local endpoint forms, and reports request failures as a failed benchmark instead of a false success. The watchdog server launcher defaults to loopback and sends the configured API token on its local health checks.
- MiMo app generation currently uses MiMo for spec/TDD/review planning and then creates a deterministic scaffold. It does not yet synthesize arbitrary bespoke application source from the user's prompt. Generated-code validation, dependency allowlisting, isolated build/test gates, and safe execution remain future work.
- These changes reduce specific risks; they do not prove the absence of vulnerabilities. The default `local` sandbox remains a host-process mode unless Docker-required mode is explicitly enabled.

## Repository map

- `alberto/` — agent, model routing, tools, orchestration, and runtime.
- `alberto/sandbox/` — local and NemoClaw/Docker-backed sandbox implementations.
- `alberto/engines/` and `alberto/runtime/` — tool engines, bridges, skills, workflow execution, and support modules.
- `upstream/` — vendored upstream source; check each component's license and integration path before redistribution or deployment.
- `personas/`, `workflows/`, `skills/` — persona definitions, workflow YAML, and executable skill material.
- `tests/` — unit, integration, security-regression, CLI, and benchmark-scoring tests.
- `scripts/benchmark_alberto.py` — real-provider quality/latency benchmark.
- `.github/workflows/ci.yml` — CI test selection and coverage reporting.

## Contributing

Keep changes narrow and traceable. Add a regression test for each fixed bug, run the relevant test subset, then run the complete CI selection. Do not claim performance gains without a reproducible baseline and comparable before/after runs. Do not claim production readiness based only on unit tests or README feature lists.

## License and upstream attribution

Review the repository's license and the licenses/notices for every vendored upstream component before distribution. Preserve required attribution and license files.
