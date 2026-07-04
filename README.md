# Choreography Demo

A minimal, runnable example of **pure A2A choreography** — with a LangGraph brain living inside one of the agents — built to *learn* the pattern, not to ship it. Three agents (Intake, Risk, Decision) form a tiny loan pipeline. Each one is its own [A2A](https://github.com/a2aproject/A2A) server, and each one calls its successor **directly**. There is no orchestrator, no broker, no queue — the chain unfolds by itself.

## The two layers

This demo makes one architectural point on purpose: **two different coordination mechanisms, at two different scales, that don't know about each other.**

- **Horizontal — A2A Protocol.** Between agents. `Intake (:8011) -> Risk (:8012) -> Decision (:8013)`. Each agent knows only its own successor's URL and calls it itself over A2A. The client only ever talks to Intake; nobody drives the chain from outside.
- **Vertical — LangGraph.** Inside the Risk agent only. Risk runs a tiny internal graph — `extract_features -> llm_assess -> check_confidence` — with a conditional loop-back edge: if the LLM's confidence is below a threshold, it re-assesses once. Intake and Decision have no internal graph at all; the contrast is intentional, to show that LangGraph is a per-agent implementation detail, not part of the wire protocol.

A2A doesn't know the graph exists. The graph doesn't know A2A exists. That separation is the whole lesson.

```mermaid
flowchart LR
    client["Client"] -->|A2A| intake["Intake Agent<br/>:8011"]
    intake -->|A2A| risk["Risk Agent<br/>:8012"]
    risk -->|A2A| decision["Decision Agent<br/>:8013"]
    decision -->|A2A response| client

    subgraph riskInternal["Inside Risk — LangGraph (vertical)"]
        direction LR
        extract["extract_features"] --> assess["llm_assess"]
        assess --> check{"check_confidence"}
        check -->|"low confidence<br/>(loop once)"| assess
        check -->|"confident"| doneNode["done"]
    end

    risk -.->|runs internally| riskInternal
```

No box in this diagram represents an orchestrator. Every arrow between agents is a direct call made by the calling agent itself.

## Choreography vs. Orchestration

| | Choreography (this demo) | Orchestration |
|---|---|---|
| Who drives the flow | Each agent, by calling its own successor | A central controller/graph that calls each agent |
| Where the flow "lives" | Spread across the agents' own code | In one controller/graph definition |
| Coupling | Each agent must know its successor's URL | Agents don't need to know each other; the controller does |
| Adding a step | Edit the agent that hands off before the new step | Edit the central graph |
| Failure visibility | Bubbles up through the synchronous call chain | Centralized — the controller sees every step |

This project is the choreography side of the comparison. The sibling project **`loan_agent`** models the same loan-pipeline domain but with a **LangGraph orchestrator** driving Intake, Risk, and Decision as nodes in one graph — worth reading side by side with this repo to feel the tradeoff directly.

## How a message travels

`LoanState` (a Pydantic model in `shared/state.py`) is the wire contract. It travels as a JSON payload inside the A2A message. Each agent deserializes it, adds its own piece via an **immutable** `model_copy` update, appends a line to `trail`, and forwards the new state to the next agent — or, for Decision, returns it as the final answer.

```mermaid
sequenceDiagram
    participant C as Client
    participant I as Intake :8011
    participant R as Risk :8012
    participant D as Decision :8013
    participant L as OpenAI (gpt-4o-mini)

    C->>I: A2A send_message(LoanState)
    I->>I: validate income/amount
    I->>R: A2A send_message(LoanState + intake_ok)
    R->>R: extract_features (LangGraph)
    R->>L: llm_assess prompt
    L-->>R: risk_tier + confidence
    alt confidence < threshold (loop)
        R->>L: re-assess (attempt 2)
        L-->>R: risk_tier + confidence
    end
    R->>D: A2A send_message(LoanState + risk_tier)
    D->>D: approve/reject by risk_tier
    D-->>R: final LoanState
    R-->>I: final LoanState
    I-->>C: final LoanState (with full trail)
```

## Project structure

```text
choreography_demo/
├── config.py                  # All URLs, ports, model name, confidence threshold, Phoenix settings (env-var driven)
├── client.py                  # Sends 2 sample applications to Intake and prints the trail
├── test_cases.py              # Fuller battery: approve, reject, borderline (may loop), invalid
├── Makefile                   # make servers / make run
├── pyproject.toml             # Dependencies (a2a-sdk, langgraph, langchain-openai, phoenix, ...)
├── agents/
│   ├── intake_server.py       # Agent 1 — validates the application, hands off to Risk over A2A
│   ├── risk_server.py         # Agent 2 — runs the internal LangGraph, hands off to Decision over A2A
│   ├── risk_graph.py          # Risk's internal LangGraph: extract_features -> llm_assess -> check_confidence
│   └── decision_server.py     # Agent 3 — final approve/reject, end of the chain
└── shared/
    ├── state.py                # LoanState — the Pydantic model that IS the wire contract
    ├── a2a_runtime.py           # build_agent_app() (A2A server) + call_agent() (A2A client handoff)
    └── tracing.py               # Phoenix/OpenTelemetry setup, shared by all three servers
```

## Getting started

**Prerequisites**

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- An OpenAI API key (used by the Risk agent's LLM call)
- Optional: [Arize Phoenix](https://docs.arize.com/phoenix) running locally at `:6006` for tracing

**Environment variables** (all optional except the API key — see `config.py` for defaults):

```bash
export OPENAI_API_KEY=sk-...          # required for real LLM risk assessment
export OPENAI_MODEL=gpt-4o-mini       # default
export RISK_CONFIDENCE_THRESHOLD=0.6  # default — lower/raise to control the confidence loop
export INTAKE_URL=http://localhost:8011
export RISK_URL=http://localhost:8012
export DECISION_URL=http://localhost:8013
export PHOENIX_ENABLED=true           # default — set false to skip tracing entirely
export PHOENIX_ENDPOINT=http://localhost:6006/v1/traces
```

**Run it**

```bash
uv sync                 # install dependencies

# terminal 1
make servers             # launches Intake (:8011), Risk (:8012), Decision (:8013)

# terminal 2
make run                  # sends 2 applications through the chain

# or, the fuller battery of cases
uv run python test_cases.py
```

Without a real `OPENAI_API_KEY`, the Risk agent's LLM call will fail and fall back to a deterministic heuristic based on the requested/income ratio — the demo still runs end to end, it just won't be using a real model.

## The confidence loop

Inside Risk's LangGraph, `check_confidence` is a conditional edge: if the LLM's reported confidence is below `RISK_CONFIDENCE_THRESHOLD`, the graph loops back to `llm_assess` for one re-assessment attempt (max 2 total passes). To force it to fire and watch it happen:

```bash
RISK_CONFIDENCE_THRESHOLD=0.99 make run
# or
RISK_CONFIDENCE_THRESHOLD=0.99 uv run python test_cases.py
```

Watch for a `[risk-graph] confidence ... -> LOOP: re-assessing (attempt 2)` line in the Risk server's console output, and the final `risk_reason` in the trail will report `2 pass(es)` instead of `1 pass(es)`.

## Observability

Each agent server registers with Arize Phoenix at startup (`shared/tracing.py`), which auto-instruments OpenAI and LangChain/LangGraph calls. On top of that, `shared/a2a_runtime.py` adds **manual spans** around every A2A hop and propagates W3C trace context in the message payload across the three separate processes — so the whole cross-server flow shows up as **one connected distributed trace**, not three disconnected ones.

Open **http://localhost:6006**, project `choreography-demo`, and you'll see:

- The A2A hops (client → Intake → Risk → Decision) as spans
- The OpenAI call(s) made inside Risk
- The internal LangGraph nodes (`extract_features`, `llm_assess`, `check_confidence`) nested under Risk's span

Set `PHOENIX_ENABLED=false` to skip tracing entirely — it's optional and fails silently if Phoenix isn't running.

## A2A Protocol note

Built on [`a2a-sdk`](https://pypi.org/project/a2a-sdk/) `1.1.0` (the protobuf-backed build). Each agent serves an Agent Card at `/.well-known/agent-card.json` and a JSON-RPC endpoint. Agent-to-agent calls go through the A2A client: `ClientFactory(...).create_from_url(url)` followed by `client.send_message(request)`, which is an async generator that streams back task/artifact updates. `shared/a2a_runtime.py` wraps both the server side (`build_agent_app`) and the client side (`call_agent`) so each agent file stays a handful of lines.

## Disclaimer

This is a **learning demo**, not production code:

- No authentication or authorization between agents
- No retries, no durable queues, no outbox — handoffs are direct, synchronous A2A calls; if a downstream agent is down, the chain fails and the error bubbles straight back to the caller
- In-memory task store (`InMemoryTaskStore`) — nothing survives a restart
- Intake's validation and Decision's approve/reject logic are intentionally trivial mocks, not real underwriting rules
