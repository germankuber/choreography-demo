"""The loan state that travels between agent SERVERS as JSON over HTTP.

In distributed choreography there is no shared memory — the state is
serialized to JSON, sent in the HTTP request body to the next agent's
server, deserialized there, extended, and forwarded again. This Pydantic
model IS the wire contract between the servers.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class LoanState(BaseModel):
    # --- from the caller ---
    applicant_name: str
    annual_income: float
    requested_amount: float

    # --- filled by Intake ---
    intake_ok: Optional[bool] = None
    intake_note: Optional[str] = None

    # --- filled by Risk (LLM) ---
    risk_tier: Optional[Literal["low", "medium", "high"]] = None
    risk_reason: Optional[str] = None

    # --- filled by Decision ---
    decision: Optional[Literal["approved", "rejected"]] = None
    decision_reason: Optional[str] = None

    # --- audit trail every server appends to, so you can SEE the hops ---
    trail: list[str] = []

    def logged(self, message: str) -> "LoanState":
        """Return a NEW state with one more trail line (immutable update)."""
        return self.model_copy(update={"trail": self.trail + [message]})
