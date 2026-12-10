# Local installation and provider setup

## 1. Install

```bash
git clone https://github.com/GrupoANDevelopment-m/alberto-ai.git
cd alberto-ai
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

## 2. Configure NVIDIA credentials

Keep provider keys in environment variables. Do not commit them to Git.

```bash
export NVIDIA_API_KEY="your-primary-key"
# Optional: a separate key for the fallback route.
export NVIDIA_API_KEY_FALLBACK="your-fallback-key"
python scripts/configure_nvidia.py
```

The setup script writes model identifiers and credential-variable names to the persistent model configuration. It never writes API key values.

- Primary: `nvidia/nemotron-3-ultra-550b-a55b`
- Fallback: `nvidia/nemotron-3.5-lightning-30b-a3b`
- Tasks: `chat`, `reasoning`, and `code`

If `NVIDIA_API_KEY_FALLBACK` is not set, the fallback route reuses `NVIDIA_API_KEY`.

## 3. Persistent data

The default local data directory is:

```text
~/.local/share/alberto-ai/sandbox/home/
```

Set `XDG_DATA_HOME` to change the parent directory, or set `ALBERTO_SANDBOX_DIR` to override the sandbox root directly. Existing data under the legacy `/tmp/alberto-sandbox` location is copied forward on first initialization when the new directory does not yet exist.

## 4. Skill execution security

Alberto keeps persistent user data separate from the disposable skill-execution sandbox.

- Skills execute in a dedicated NemoClaw Docker container when Docker is available.
- The container is configured with no network, a read-only root filesystem, a restricted user, dropped Linux capabilities, resource limits, and no-new-privileges.
- If Docker isolation is unavailable, skill execution is refused by default. The host fallback is not an OS security boundary.
- User-created skills require explicit operator approval after source review.
- Do not enable `ALBERTO_ALLOW_HOST_SKILL_EXECUTION=1` in production.

## 5. Run

```bash
alberto status
alberto chat "Olá, Alberto."
alberto-serve --port 8741
```

## 6. Optional OmniRoute gateway

For a separately configured OmniRoute gateway, set:

```bash
export OMNIROUTE_BASE_URL="http://127.0.0.1:20128"
export OMNIROUTE_API_KEY="your-gateway-key"
```

Gateway health only confirms that the gateway process is available. A real model completion must be tested separately with valid provider credentials.

## 7. Component responsibilities

- Alberto owns orchestration, task routing, and decisions.
- Hermes supplies tool discovery and execution capabilities.
- MiMo supplies its memory and engine interfaces; model inference falls back to the configured ModelRouter when the MiMo binary is unavailable.
- CrewAI is an optional squad-execution backend. It does not coordinate Hermes or MiMo.
- NemoClaw supplies the isolated skill-execution boundary when Docker is available.


### Optional live Docker verification

On a machine with Docker Engine running and the Python Docker SDK installed:

```bash
ALBERTO_RUN_DOCKER_TESTS=1 python -m pytest tests/test_nemoclaw_docker_runtime.py -v -rs
```

This test verifies the container's network mode, read-only root filesystem, dropped capabilities, PID/memory limits, no-new-privileges setting, and an actual isolated command. The default CI run skips it unless explicitly enabled.
