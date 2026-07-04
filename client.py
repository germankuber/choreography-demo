"""Kick off the choreography by sending an application to Intake over A2A.

    uv run python client.py

We only ever talk to Intake (:8011). Intake calls Risk, Risk calls Decision —
the chain unfolds across the servers by itself. This client never mentions
Risk or Decision, mirroring pure choreography: no central routing here.
"""

from __future__ import annotations

import asyncio

from config import INTAKE_URL
from shared.a2a_runtime import call_agent
from shared.state import LoanState


async def submit(name: str, income: float, amount: float) -> None:
    initial = LoanState(
        applicant_name=name, annual_income=income, requested_amount=amount
    ).logged("[start]    application submitted")

    final = await call_agent(INTAKE_URL, initial.model_dump())

    print(f"\n=== {name} (income {income:,.0f}, asks {amount:,.0f}) ===")
    for line in final.get("trail", []):
        print("  " + line)
    print(f"  -> FINAL: {final.get('decision')} ({final.get('decision_reason')})")


async def main() -> None:
    # Comfortable applicant -> low/medium -> approved
    await submit("Ada Lovelace", 120_000, 15_000)
    # Stretched applicant -> high -> rejected
    await submit("Bob Stretch", 25_000, 40_000)


if __name__ == "__main__":
    asyncio.run(main())
