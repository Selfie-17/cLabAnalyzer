"""Request-scoped provider trace collection for developer observability."""
from contextvars import ContextVar
from typing import Any, Dict, List

_traces: ContextVar[List[Dict[str, Any]] | None] = ContextVar("provider_traces", default=None)


def begin_trace_capture():
    return _traces.set([])


def end_trace_capture(token) -> List[Dict[str, Any]]:
    captured = _traces.get() or []
    _traces.reset(token)
    return captured


def record_provider_trace(trace: Dict[str, Any]) -> None:
    captured = _traces.get()
    if captured is not None:
        captured.append(trace)
