"""Central configuration for the choreography demo.

ALL agent URLs, ports and knobs live here — one place instead of scattered
across every file. Each value reads from an environment variable (so you can
override without editing code, e.g. to point at container hostnames), with a
sensible localhost default.

You cannot commit a real .env in this repo, but you can export any of these:

    export INTAKE_URL=http://intake:8011
    export RISK_URL=http://risk:8012
    export DECISION_URL=http://decision:8013
    export OPENAI_MODEL=gpt-4o-mini
    export RISK_CONFIDENCE_THRESHOLD=0.6
    export PHOENIX_ENABLED=true
    export PHOENIX_ENDPOINT=http://localhost:6006/v1/traces
"""

from __future__ import annotations

import os


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# --- Agent server bind ports (each agent runs its own server) ---
INTAKE_PORT = int(_env("INTAKE_PORT", "8011"))
RISK_PORT = int(_env("RISK_PORT", "8012"))
DECISION_PORT = int(_env("DECISION_PORT", "8013"))

# --- Agent URLs used for the A2A handoffs (who talks to whom) ---
INTAKE_URL = _env("INTAKE_URL", f"http://localhost:{INTAKE_PORT}")
RISK_URL = _env("RISK_URL", f"http://localhost:{RISK_PORT}")
DECISION_URL = _env("DECISION_URL", f"http://localhost:{DECISION_PORT}")

# --- LLM (used inside the Risk agent) ---
OPENAI_MODEL = _env("OPENAI_MODEL", "gpt-4o-mini")

# --- Risk internal LangGraph knob: confidence loop threshold ---
RISK_CONFIDENCE_THRESHOLD = float(_env("RISK_CONFIDENCE_THRESHOLD", "0.6"))

# --- Observability (Phoenix) ---
PHOENIX_ENABLED = _env("PHOENIX_ENABLED", "true").lower() in ("1", "true", "yes")
PHOENIX_ENDPOINT = _env("PHOENIX_ENDPOINT", "http://localhost:6006/v1/traces")
PHOENIX_PROJECT = _env("PHOENIX_PROJECT", "choreography-demo")
