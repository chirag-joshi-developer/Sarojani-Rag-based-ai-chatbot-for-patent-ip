"""LangGraph state machine (optional visual trace; runner implements same flow)."""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from agent.runner import run_query
from agent.state import AgentState


def build_graph():
    """Compile a minimal graph documenting the pipeline (single execute node)."""

    async def execute(state: AgentState) -> AgentState:
        # Graph entry expects external session/llm injection via config in API layer.
        return state

    g = StateGraph(AgentState)
    g.add_node("execute", execute)
    g.set_entry_point("execute")
    g.add_edge("execute", END)
    return g.compile()
