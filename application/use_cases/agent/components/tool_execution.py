from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional, AsyncGenerator, Callable, Tuple

from langchain_core.messages import ToolMessage, AIMessage
from infrastructure.logging import log_execution, log_performance


def _ensure_jsonable(obj: Any) -> Any:
    """Convierte a JSON si es posible, o str como fallback."""
    try:
        json.dumps(obj)
        return obj
    except TypeError:
        for attr in ("model_dump", "dict"):
            if hasattr(obj, attr):
                try:
                    val = getattr(obj, attr)()
                    json.dumps(val)
                    return val
                except Exception:
                    pass
        return str(obj)


async def _maybe_ainvoke(func: Callable, args: Dict[str, Any]) -> Any:
    """Invoca tool sync o async de forma segura."""
    if hasattr(func, "ainvoke"):
        return await func.ainvoke(args)  # type: ignore[attr-defined]
    if hasattr(func, "invoke"):
        tmp = func.invoke(args)  # type: ignore[attr-defined]
        return await tmp if asyncio.iscoroutine(tmp) else tmp
    tmp = func(args)
    return await tmp if asyncio.iscoroutine(tmp) else tmp


async def _with_timeout(coro, timeout: Optional[float], *, on_timeout: Callable[[], None]):
    """Envuelve un awaitable con timeout opcional."""
    if not timeout or timeout <= 0:
        return await coro
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        on_timeout()
        raise


# ================== APIs públicas simplificadas ==================


@log_execution(include_args=True, include_result=False, log_level="DEBUG")
@log_performance(threshold_seconds=1.0)
async def invoke_tools_loop(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    llm_timeout_s: Optional[float] = None,
    tool_timeout_s: Optional[float] = None,
) -> tuple[Optional[str], List[str]]:
    """
    Versión simplificada:
    - Una sola invocación al modelo
    - Si detecta tools, se ejecutan UNA vez
    - Devuelve (texto_final, resultados_tools)
    """
    logger.debug("invoke_tools_loop.simple start")

    final_response_text: Optional[str] = None
    collected_tool_results: List[str] = []

    try:
        # Llamar al LLM una sola vez
        resp = await _with_timeout(
            llm.ainvoke(messages) if hasattr(llm, "ainvoke") else asyncio.to_thread(llm.invoke, messages),
            llm_timeout_s,
            on_timeout=lambda: logger.warning("invoke_tools_loop.llm_timeout"),
        )

        final_response_text = getattr(resp, "content", None)
        tool_calls = getattr(resp, "tool_calls", None) or []

        if tool_calls:
            logger.debug("invoke_tools_loop.simple tool_calls=%d", len(tool_calls))

            async def _run_one(call: Dict[str, Any]) -> Tuple[str, Any]:
                name = (call.get("name") or "").strip() or "tool"
                args = call.get("args") or {}
                tool = tool_map.get(name)
                if not tool:
                    return name, {"error": f"Tool '{name}' no registrada"}
                try:
                    raw = await _with_timeout(
                        _maybe_ainvoke(tool, args),
                        tool_timeout_s,
                        on_timeout=lambda: logger.warning("tool_timeout name=%s", name),
                    )
                    return name, _ensure_jsonable(raw)
                except Exception as te:
                    logger.exception("tool_error name=%s", name)
                    return name, {"error": str(te)}

            results = await asyncio.gather(*[asyncio.create_task(_run_one(c)) for c in tool_calls])
            for name, result in results:
                collected_tool_results.append(f"{name}: {result}")

    except Exception as e:
        logger.exception("invoke_tools_loop.simple failed")
        return f"Error: {e}", []

    # Si el modelo no devolvió texto y sólo hay resultados de tools,
    # indicamos al llamador que construya una respuesta amigable.
    return final_response_text, collected_tool_results


@log_execution(include_args=True, include_result=False, log_level="DEBUG")
@log_performance(threshold_seconds=1.0)
async def invoke_tools_streaming(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    llm_timeout_s: Optional[float] = None,
    tool_timeout_s: Optional[float] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Versión simplificada de streaming:
    - Una sola decisión del LLM
    - Si hay tools, se ejecutan UNA vez
    - Devuelve resultados como eventos
    """
    try:
        resp = await _with_timeout(
            llm.ainvoke(messages) if hasattr(llm, "ainvoke") else asyncio.to_thread(llm.invoke, messages),
            llm_timeout_s,
            on_timeout=lambda: logger.warning("invoke_tools_streaming.llm_timeout"),
        )

        tool_calls = getattr(resp, "tool_calls", None) or []
        if tool_calls:
            for call in tool_calls:
                name = (call.get("name") or "").strip() or "tool"
                args = call.get("args") or {}
                tool = tool_map.get(name)
                if not tool:
                    yield {"type": "tool_error", "tool": name, "error": "Tool no registrada"}
                    continue
                try:
                    raw = await _with_timeout(
                        _maybe_ainvoke(tool, args),
                        tool_timeout_s,
                        on_timeout=lambda: logger.warning("tool_timeout name=%s", name),
                    )
                    yield {"type": "tool_result", "tool": name, "result": _ensure_jsonable(raw)}
                except Exception as te:
                    yield {"type": "tool_error", "tool": name, "error": str(te)}
        else:
            # Solo contenido del modelo
            content = getattr(resp, "content", None)
            if content:
                yield {"type": "llm_delta", "delta": content}

    except Exception as e:
        logger.exception("invoke_tools_streaming.simple failed")
        yield {"type": "error", "error": str(e)}


__all__ = [
    "invoke_tools_loop",
    "invoke_tools_streaming",
]


# ===== Extensión: ejecutar tool_calls ya decididos por el LLM ===== #

async def execute_tool_calls(
    logger,
    tool_calls: List[Dict[str, Any]],
    tool_map: Dict[str, Any],
    *,
    tool_timeout_s: Optional[float] = None,
) -> List[str]:
    """Ejecuta una lista de tool_calls específica sin volver a consultar al LLM.

    Devuelve una lista de strings "name: result" ya serializables.
    """
    results: List[str] = []

    async def _run_one(call: Dict[str, Any]) -> Tuple[str, Any]:
        name = (call.get("name") or "").strip() or "tool"
        args = call.get("args") or {}
        tool = tool_map.get(name)
        if not tool:
            return name, {"error": f"Tool '{name}' no registrada"}
        try:
            raw = await _with_timeout(
                _maybe_ainvoke(tool, args),
                tool_timeout_s,
                on_timeout=lambda: logger.warning("tool_timeout name=%s", name),
            )
            return name, _ensure_jsonable(raw)
        except Exception as te:
            logger.exception("tool_error name=%s", name)
            return name, {"error": str(te)}

    try:
        pairs = await asyncio.gather(*[asyncio.create_task(_run_one(c)) for c in tool_calls])
        for name, result in pairs:
            results.append(f"{name}: {result}")
    except Exception as e:
        logger.exception("execute_tool_calls failed: %s", e)
    return results


__all__.append("execute_tool_calls")
