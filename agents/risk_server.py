"""Agent 2 — Risk. Runs as its OWN A2A server on :8012.

TWO LAYERS in one place:
  - OUTSIDE: this is an A2A server. It receives work from Intake and forwards
    to Decision over A2A (choreography — no orchestrator).
  - INSIDE:  it reasons using a LangGraph graph (see agents/risk_graph.py) —
    extract_features -> llm_assess -> check_confidence, with a confidence loop.

A2A doesn't know about the graph; the graph doesn't know about A2A. Clean
separation: A2A = between agents, LangGraph = inside one agent.
"""

from __future__ import annotations

import uvicorn

from agents.risk_graph import assess_risk
from config import DECISION_URL, RISK_PORT, RISK_URL
from shared.a2a_runtime import build_agent_app, call_agent
from shared.state import LoanState


async def handle(data: dict) -> dict:
    state = LoanState.model_validate(data)

    # --- this agent's work: run the INTERNAL LangGraph graph ---
    tier, reason = assess_risk(
        state.applicant_name, state.annual_income, state.requested_amount
    )

    state = state.logged(
        f"[risk]     tier={tier} via internal LangGraph — {reason}"
    ).model_copy(update={"risk_tier": tier, "risk_reason": reason})

    # --- CHOREOGRAPHY handoff to Decision, over A2A ---
    state = state.logged(f"[risk]     -> handing off to Decision ({DECISION_URL}) via A2A")
    return await call_agent(DECISION_URL, state.model_dump())


app = build_agent_app(
    name="RiskAgent",
    description="Assesses loan risk with an LLM and forwards to Decision.",
    skill_id="risk",
    url=f"{RISK_URL}/",
    handler=handle,
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=RISK_PORT)
