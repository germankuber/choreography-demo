"""The RiskAgent's INTERNAL brain — a small LangGraph graph.

This is the KEY architectural idea of the demo:

    A2A (horizontal)  = how agents talk to EACH OTHER (server to server).
    LangGraph (vertical) = how ONE agent reasons INTERNALLY.

From the outside, Risk is just an A2A server. Inside, it runs this 3-node
graph to decide the risk tier, with a confidence loop:

    extract_features -> llm_assess -> check_confidence
                             ^______________|
                        (re-assess ONCE if the LLM was not confident)

Intake and Decision have no idea this graph exists — that is the whole point
of the separation. LangGraph orchestrates Risk's thinking; A2A orchestrates
the conversation between agents.
"""

from __future__ import annotations

from typing import Optional, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

from config import OPENAI_MODEL as _MODEL
from config import RISK_CONFIDENCE_THRESHOLD as _CONFIDENCE_THRESHOLD


class RiskGraphState(TypedDict):
    # inputs
    applicant_name: str
    annual_income: float
    requested_amount: float
    # computed by extract_features
    ratio: Optional[float]
    # produced by llm_assess
    risk_tier: Optional[str]
    risk_reason: Optional[str]
    confidence: Optional[float]
    # loop bookkeeping
    attempts: int


def _extract_features(state: RiskGraphState) -> dict:
    """Node 1: compute a simple financial feature (no LLM)."""
    ratio = state["requested_amount"] / max(state["annual_income"], 1)
    return {"ratio": ratio}


def _llm_assess(state: RiskGraphState) -> dict:
    """Node 2: ask the LLM for a tier + a confidence score."""
    llm = ChatOpenAI(model=_MODEL, temperature=0)
    prompt = (
        "You are a loan risk assessor. Respond with STRICT JSON: "
        '{"risk_tier":"low|medium|high","reason":"<one sentence>",'
        '"confidence":<0..1>}.\n'
        f"Applicant: {state['applicant_name']}\n"
        f"Annual income: {state['annual_income']}\n"
        f"Requested amount: {state['requested_amount']}\n"
        f"Requested/income ratio: {state['ratio']:.2f}\n"
    )
    if state["attempts"] > 0:
        prompt += "\nYour previous answer had low confidence. Reconsider carefully."

    import json

    resp = llm.invoke(prompt)
    try:
        data = json.loads(resp.content if isinstance(resp.content, str) else str(resp.content))
        tier = data["risk_tier"]
        reason = data["reason"]
        confidence = float(data.get("confidence", 1.0))
    except Exception:  # noqa: BLE001 - fall back to a heuristic on bad JSON
        ratio = state["ratio"] if state["ratio"] is not None else 1.0
        tier = "low" if ratio < 0.2 else "medium" if ratio < 0.5 else "high"
        reason = f"Heuristic fallback on ratio {ratio:.2f}."
        confidence = 1.0

    return {
        "risk_tier": tier,
        "risk_reason": reason,
        "confidence": confidence,
        "attempts": state["attempts"] + 1,
    }


def _check_confidence(state: RiskGraphState) -> str:
    """Conditional edge: loop back to re-assess ONCE if confidence is low."""
    low = (state["confidence"] or 1.0) < _CONFIDENCE_THRESHOLD
    if low and state["attempts"] < 2:
        print(
            f"   [risk-graph] confidence {state['confidence']:.2f} < "
            f"{_CONFIDENCE_THRESHOLD} -> LOOP: re-assessing (attempt {state['attempts'] + 1})"
        )
        return "reassess"
    return "done"


def build_risk_graph():
    """Compile the Risk agent's internal LangGraph graph."""
    g = StateGraph(RiskGraphState)
    g.add_node("extract_features", _extract_features)
    g.add_node("llm_assess", _llm_assess)
    g.set_entry_point("extract_features")
    g.add_edge("extract_features", "llm_assess")
    g.add_conditional_edges(
        "llm_assess",
        _check_confidence,
        {"reassess": "llm_assess", "done": END},
    )
    return g.compile()


# Compile once at import time — reused across requests.
_RISK_GRAPH = build_risk_graph()


def assess_risk(applicant_name: str, annual_income: float,
                requested_amount: float) -> tuple[str, str]:
    """Run the internal graph and return (risk_tier, reason).

    This is what the A2A server calls. The server does not know it's a graph.
    """
    result = _RISK_GRAPH.invoke({
        "applicant_name": applicant_name,
        "annual_income": annual_income,
        "requested_amount": requested_amount,
        "ratio": None,
        "risk_tier": None,
        "risk_reason": None,
        "confidence": None,
        "attempts": 0,
    })
    reason = f"{result['risk_reason']} (confidence {result['confidence']:.2f}, {result['attempts']} pass(es))"
    return result["risk_tier"], reason
