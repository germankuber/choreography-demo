"""Phoenix tracing for the choreography demo.

There's no LangChain/LangGraph here, so we instrument two things ourselves:
  1. OpenAI calls  -> the OpenInference OpenAI instrumentor (automatic).
  2. The A2A hops  -> manual spans in `shared.a2a_runtime.call_agent`, using
     the tracer returned here.

Each agent server calls `setup_tracing(<agent name>)` at startup. All three
report to the SAME Phoenix instance (:6006), project "choreography-demo", so
you see the whole cross-server flow in one place.

Non-fatal: if Phoenix is down, tracing setup is skipped and the demo runs.
"""

from __future__ import annotations

from config import PHOENIX_ENABLED as _ENABLED
from config import PHOENIX_ENDPOINT as _ENDPOINT
from config import PHOENIX_PROJECT as _PROJECT


def setup_tracing(service_name: str):
    """Register Phoenix + instrument OpenAI. Returns an OTEL tracer (or None)."""
    if not _ENABLED:
        return None
    try:
        from openinference.instrumentation.langchain import LangChainInstrumentor
        from openinference.instrumentation.openai import OpenAIInstrumentor
        from phoenix.otel import register

        tracer_provider = register(
            project_name=_PROJECT,
            endpoint=_ENDPOINT,
            set_global_tracer_provider=False,  # each server has its own provider
        )
        # Auto-capture the OpenAI LLM calls (all agents that call OpenAI)...
        OpenAIInstrumentor().instrument(tracer_provider=tracer_provider)
        # ...AND the LangGraph nodes inside the Risk agent's internal graph.
        LangChainInstrumentor().instrument(tracer_provider=tracer_provider)
        return tracer_provider.get_tracer(service_name)
    except Exception as exc:  # noqa: BLE001 - tracing must never crash a server
        print(f"[tracing] disabled ({type(exc).__name__}: {exc})")
        return None
