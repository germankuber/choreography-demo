"""Agent 1 — Intake. Runs as its OWN A2A server on :8011.

CHOREOGRAPHY: when Intake finishes, it calls the NEXT agent (Risk) itself,
over A2A — there is no orchestrator. Intake knows Risk's URL and hands off.
"""

from __future__ import annotations

import uvicorn

from config import INTAKE_PORT, INTAKE_URL, RISK_URL
from shared.a2a_runtime import build_agent_app, call_agent
from shared.state import LoanState


async def handle(data: dict) -> dict:
    state = LoanState.model_validate(data)

    # --- this agent's work ---
    valid = state.annual_income > 0 and state.requested_amount > 0
    note = "Application accepted." if valid else "Invalid amounts."
    state = state.logged(f"[intake]   ok={valid} — {note}").model_copy(
        update={"intake_ok": valid, "intake_note": note}
    )

    if not valid:
        # Intake itself ends the chain — no orchestrator decides this.
        return state.logged("[intake]   chain stopped (invalid).").model_dump()

    # --- CHOREOGRAPHY handoff to Risk, over A2A ---
    state = state.logged(f"[intake]   -> handing off to Risk ({RISK_URL}) via A2A")
    next_state = await call_agent(RISK_URL, state.model_dump())
    return next_state


app = build_agent_app(
    name="IntakeAgent",
    description="Validates a loan application and forwards to Risk.",
    skill_id="intake",
    url=f"{INTAKE_URL}/",
    handler=handle,
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=INTAKE_PORT)
