"""A real conditional LangGraph; adapters are injected, not substituted."""

import asyncio
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from knowledge_platform.security import ExpiringStore, authorized, validate_query
from knowledge_platform.streaming import emit
from knowledge_platform.tickets import PermanentSourceError, TransientSourceError


class State(TypedDict, total=False):
    token: str
    query: str
    clarification_id: str | None
    selected_route: str | None
    principal: Any
    route: str | None
    candidates: tuple[str, ...]
    outcome: str
    attempts: int
    result: dict


def build_workflow(identity, router, handlers, telemetry=None, generator=None):
    pending = ExpiringStore[tuple[str, tuple[str, ...]]](ttl=300)

    def authenticate(state):
        try:
            principal = identity.authenticate(state["token"])
            return {"principal": principal, "outcome": "validated"}
        except ValueError:
            return {"outcome": "unauthenticated"}

    def validate(state):
        try:
            if state.get("clarification_id"):
                old_query, choices = pending.get(
                    state["clarification_id"], state["principal"].username, consume=True
                )
                chosen = state.get("selected_route")
                if chosen is not None:
                    if chosen not in choices or state.get("query"):
                        return {"outcome": "invalid_input"}
                    return {"query": old_query, "route": chosen, "outcome": "selected"}
            elif state.get("selected_route"):
                return {"outcome": "invalid_input"}
            return {"query": validate_query(state.get("query", "")), "outcome": "classify"}
        except ValueError:
            return {"outcome": "invalid_input"}

    def classify(state):
        decision = router.classify(state["query"])
        return {
            "outcome": decision.outcome, "route": decision.route,
            "candidates": decision.candidates,
        }

    def clarify(state):
        try:
            identifier = pending.put(
                state["principal"].username, (state["query"], state["candidates"])
            )
        except ValueError:
            return {"outcome": "busy"}
        return {"result": {
            "status": "clarify", "clarification_id": identifier,
            "candidates": list(state["candidates"]), "expires_in": 300,
        }}

    def authorize(state):
        if not authorized(state["principal"], state["route"]):
            return {"outcome": "forbidden"}
        if state["route"] not in handlers:
            return {"outcome": "not_implemented"}
        return {"outcome": "execute", "attempts": 0}

    async def execute(state):
        attempt = state["attempts"] + 1
        try:
            async with asyncio.timeout(3):
                result = await handlers[state["route"]].execute(
                    state["query"], state["principal"]
                )
            return {"result": result, "attempts": attempt, "outcome": "validate_output"}
        except (TransientSourceError, TimeoutError):
            return {"attempts": attempt, "outcome": "retry" if attempt < 2 else "source_unavailable"}
        except PermanentSourceError:
            return {"attempts": attempt, "outcome": "source_unavailable"}

    async def retry(state):
        await asyncio.sleep(0.1)
        return {"outcome": "execute"}

    def validate_output(state):
        result = state["result"]
        if (
            result.get("status") not in {"ok", "not_found", "invalid_input"}
            or not isinstance(result.get("items"), list)
            or len(result["items"]) > 5
            or any(not item.get("source") for item in result["items"])
        ):
            return {"result": {"status": "controlled_error"}, "outcome": "controlled_error"}
        return {"outcome": result["status"]}

    def response(state):
        result = state.get("result") or {"status": state["outcome"]}
        return {"result": {**result, "route": state.get("route")}}

    def after_validation(state):
        if (
            generator is not None and state["outcome"] == "ok"
            and state["route"] == "instruction_search" and state["result"]["items"]
        ):
            return "generate_answer"
        return "response"

    async def generate_answer(state):
        await emit("sources", {**state["result"], "route": state["route"]})
        answer = await generator.generate(state["query"], state["result"]["items"])
        return {
            "result": {**state["result"], "generation": answer},
            "outcome": "generation_" + answer["status"],
        }

    graph = StateGraph(State)
    nodes = {
        "authenticate": authenticate, "validate_input": validate, "classify": classify,
        "clarify": clarify, "authorize": authorize, "execute_handler": execute,
        "bounded_retry": retry, "validate_output": validate_output, "response": response,
        "generate_answer": generate_answer,
    }
    for name, function in nodes.items():
        graph.add_node(name, telemetry.wrap(name, function) if telemetry else function)
    graph.add_edge(START, "authenticate")
    graph.add_conditional_edges("authenticate", lambda s: s["outcome"], {
        "validated": "validate_input", "unauthenticated": "response",
    })
    graph.add_conditional_edges("validate_input", lambda s: s["outcome"], {
        "classify": "classify", "selected": "authorize", "invalid_input": "response",
    })
    graph.add_conditional_edges("classify", lambda s: s["outcome"], {
        "selected": "authorize", "clarify": "clarify", "unsupported": "response",
    })
    graph.add_conditional_edges("authorize", lambda s: s["outcome"], {
        "execute": "execute_handler", "forbidden": "response", "not_implemented": "response",
    })
    graph.add_conditional_edges("execute_handler", lambda s: s["outcome"], {
        "retry": "bounded_retry", "source_unavailable": "response",
        "validate_output": "validate_output",
    })
    graph.add_edge("bounded_retry", "execute_handler")
    graph.add_edge("clarify", "response")
    graph.add_conditional_edges("validate_output", after_validation, {
        "generate_answer": "generate_answer", "response": "response",
    })
    graph.add_edge("generate_answer", "response")
    graph.add_edge("response", END)
    return graph.compile()
