"""Fire a battery of cases through the running A2A choreography.

    uv run python test_cases.py

Covers: clear approve, clear reject, borderline (may trip the confidence
loop), and an invalid application (Intake stops the chain before Risk).
"""

from __future__ import annotations

import asyncio

from config import INTAKE_URL
from shared.a2a_runtime import call_agent
from shared.state import LoanState

CASES = [
    ("Clear approve", "Ada Lovelace", 120_000, 15_000),
    ("Clear reject", "Bob Stretch", 25_000, 40_000),
    ("Borderline (may loop)", "Casey Edge", 60_000, 28_000),
    ("Borderline 2 (may loop)", "Dana Gray", 50_000, 24_000),
    ("Invalid (income 0)", "Eve Zero", 0, 10_000),
    ("Invalid (amount 0)", "Frank Nil", 80_000, 0),
]


async def run_case(label, name, income, amount) -> None:
    initial = LoanState(
        applicant_name=name, annual_income=income, requested_amount=amount
    ).logged("[start]    application submitted")
    try:
        final = await call_agent(INTAKE_URL, initial.model_dump())
    except Exception as exc:  # noqa: BLE001
        print(f"\n### {label}: ERROR — {type(exc).__name__}: {exc}")
        return

    print(f"\n### {label}  ({name}, income {income:,.0f}, asks {amount:,.0f})")
    for line in final.get("trail", []):
        print("   " + line)
    print(f"   => {final.get('decision')} / {final.get('decision_reason')}")


async def main() -> None:
    for case in CASES:
        await run_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
