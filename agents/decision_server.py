"""Agent 3 — Decision. Runs as its OWN A2A server on :8013. End of the chain.

CHOREOGRAPHY: this is the LAST hop — it makes the final call and returns.
No successor to hand off to (in a longer chain it would pick its own next hop).
"""

from __future__ import annotations

import uvicorn

from config import DECISION_PORT, DECISION_URL
from shared.a2a_runtime import build_agent_app
from shared.state import LoanState

_REJECT_TIERS = {"high"}


async def handle(data: dict) -> dict:
    state = LoanState.model_validate(data)

    approved = state.risk_tier not in _REJECT_TIERS
    outcome = "approved" if approved else "rejected"
    reason = (
        f"Risk tier '{state.risk_tier}' is acceptable."
        if approved
        else f"Risk tier '{state.risk_tier}' is too high."
    )

    state = state.logged(f"[decision] {outcome} — {reason}").model_copy(
        update={"decision": outcome, "decision_reason": reason}
    )
    # End of the choreography chain — just return the final state.
    return state.model_dump()


app = build_agent_app(
    name="DecisionAgent",
    description="Makes the final approve/reject decision. End of the chain.",
    skill_id="decision",
    url=f"{DECISION_URL}/",
    handler=handle,
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=DECISION_PORT)
