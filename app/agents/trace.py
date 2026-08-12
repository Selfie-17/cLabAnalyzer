"""Request-scoped capture of the actual BaseAgent execution contract."""
from contextvars import ContextVar
from typing import Any, Dict, List

_agent_traces: ContextVar[List[Dict[str, Any]] | None] = ContextVar("agent_traces", default=None)


def begin_agent_trace_capture():
    return _agent_traces.set([])


def end_agent_trace_capture(token) -> List[Dict[str, Any]]:
    captured = _agent_traces.get() or []
    _agent_traces.reset(token)
    return captured


def record_agent_trace(trace: Dict[str, Any]) -> None:
    captured = _agent_traces.get()
    if captured is not None:
        captured.append(trace)
