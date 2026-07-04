"""Shared A2A plumbing so each agent server stays tiny.

Two helpers:
  - build_agent_app(...)  -> a FastAPI app that IS an A2A server (Agent Card at
    /.well-known/agent-card.json + JSON-RPC endpoint), wrapping a handler
    function that takes a dict and returns a dict.
  - call_agent(url, data) -> send a JSON dict to another agent's A2A server and
    get its JSON dict back. THIS is the choreography handoff over A2A.

Verified against a2a-sdk 1.1.0 (protobuf-backed build): server via
`add_a2a_routes_to_fastapi`, messages via `a2a.helpers.proto_helpers`,
client `send_message` is an async generator.
"""

from __future__ import annotations

from typing import Awaitable, Callable

import a2a.types as t
from a2a.client import ClientFactory
from a2a.client.client import ClientConfig
from a2a.helpers.proto_helpers import (
    get_data_parts,
    new_data_message,
    new_data_part,
    new_task_from_user_message,
)
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from fastapi import FastAPI

from shared.tracing import setup_tracing

# A handler takes the incoming loan-state dict and returns the updated dict.
Handler = Callable[[dict], Awaitable[dict]]


class _FunctionExecutor(AgentExecutor):
    """Adapts a plain async dict->dict function into an A2A AgentExecutor."""

    def __init__(self, handler: Handler, service_name: str) -> None:
        self._handler = handler
        self._service_name = service_name

    async def execute(self, context, event_queue) -> None:  # a2a contract
        incoming = get_data_parts(context.message.parts) if context.message else []
        data = dict(incoming[0]) if incoming else {}

        # Continue the caller's trace (distributed tracing) + span this agent's work.
        result = await self._run_traced(data)

        # First event MUST be a Task, then stream the artifact back.
        await event_queue.enqueue_event(new_task_from_user_message(context.message))
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.start_work()
        await updater.add_artifact(parts=[new_data_part(result)], name="result")
        await updater.complete()

    async def _run_traced(self, data: dict) -> dict:
        """Extract the caller's trace context and run the handler inside a span."""
        try:
            from opentelemetry import context as otel_context
            from opentelemetry import propagate, trace

            carrier = data.get("_trace") or {}
            parent = propagate.extract(carrier) if carrier else None
            token = otel_context.attach(parent) if parent else None
            tracer = trace.get_tracer(self._service_name)
            try:
                with tracer.start_as_current_span(f"{self._service_name}.process"):
                    return await self._handler(data)
            finally:
                if token is not None:
                    otel_context.detach(token)
        except Exception:  # noqa: BLE001 - tracing optional, never block the agent
            return await self._handler(data)

    async def cancel(self, context, event_queue) -> None:  # a2a contract
        raise NotImplementedError("cancel is not supported in this demo")


def build_agent_app(
    *, name: str, description: str, skill_id: str, url: str, handler: Handler
) -> FastAPI:
    """Return a FastAPI app that serves this agent over A2A."""
    card = t.AgentCard(
        name=name,
        description=description,
        version="1.0.0",
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        capabilities=t.AgentCapabilities(streaming=True),
        skills=[t.AgentSkill(id=skill_id, name=name, description=description, tags=["loan"])],
        supported_interfaces=[t.AgentInterface(protocol_binding="JSONRPC", url=url)],
    )
    # Register Phoenix tracing for this server (instruments OpenAI + gives a tracer).
    setup_tracing(name)

    handler_obj = DefaultRequestHandler(
        agent_executor=_FunctionExecutor(handler, service_name=name),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    app = FastAPI(title=name)
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler_obj, rpc_url="/"),
    )
    return app


async def call_agent(url: str, data: dict) -> dict:
    """Choreography handoff: send `data` to the agent at `url` over A2A, return its reply.

    Wrapped in a manual OTEL span so each A2A hop (Intake->Risk, Risk->Decision)
    shows up in the Phoenix dashboard. Trace context is propagated via the
    message metadata so the spans across the 3 servers join into ONE trace.
    """
    try:
        from opentelemetry import propagate, trace

        tracer = trace.get_tracer("a2a-handoff")
        span_cm = tracer.start_as_current_span(f"A2A call -> {url}")
    except Exception:  # noqa: BLE001 - tracing optional
        propagate = None
        span_cm = _nullcontext()

    with span_cm:
        # Inject the current trace context so the downstream server continues
        # the SAME trace (distributed tracing across processes).
        carrier: dict = {}
        if propagate is not None:
            propagate.inject(carrier)
        payload = {**data, "_trace": carrier} if carrier else data

        factory = ClientFactory(ClientConfig())
        client = await factory.create_from_url(url)
        try:
            request = t.SendMessageRequest(
                message=new_data_message(payload, role=t.Role.ROLE_USER)
            )
            async for response in client.send_message(request):
                if response.WhichOneof("payload") == "artifact_update":
                    parts = get_data_parts(response.artifact_update.artifact.parts)
                    if parts:
                        return {k: v for k, v in dict(parts[0]).items() if k != "_trace"}
            return {}
        finally:
            await client.close()


class _nullcontext:
    def __enter__(self): return None
    def __exit__(self, *a): return False
