from __future__ import annotations

import asyncio
import inspect
import json
from time import monotonic
from typing import Any, Dict, List, Optional, AsyncGenerator, Callable, Tuple, Set
import re


def _find_prelaunch_tools(messages: List[Any]) -> List[Dict[str, Any]]:
    """Detecta RUCs y URLs sociales en los últimos mensajes para prelanzar tools obvias. Asigna id único."""
    ruc_pattern = re.compile(r"\b\d{13}\b")
    url_pattern = re.compile(r"https?://(?:www\.)?(linkedin\.com|facebook\.com|instagram\.com|x\.com|twitter\.com)/[\w\-./?=&%]+", re.I)
    found = set()
    tool_calls = []
    idx = 1
    for msg in reversed(messages[-4:]):  # Solo últimos 4 mensajes para evitar ruido
        content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else None)
        if not content:
            continue
        for ruc in ruc_pattern.findall(content):
            if ruc not in found:
                found.add(ruc)
                tool_calls.append({"name": "get_company_profile_by_ruc", "args": {"ruc": ruc}, "id": f"tool_{idx}"})
                idx += 1
        for url in url_pattern.findall(content):
            url_full = url[0] if isinstance(url, tuple) else url
            if url_full not in found:
                found.add(url_full)
                tool_calls.append({"name": "scrape_social", "args": {"url": url_full}, "id": f"tool_{idx}"})
                idx += 1
    return tool_calls
def _deduplicate_tool_calls(tool_calls: List[Dict[str, Any]], logger=None) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    dedup = []
    idx = 1
    for c in tool_calls:
        name = (c.get("name") or "").strip()
        args = c.get("args") or {}
        key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
        key_str = f"{name}:{key[1]}"
        if key_str in seen:
            if logger:
                logger.debug("tool_dedup name=%s args=%s", name, key[1])
            continue
        seen.add(key_str)
        # Asegurar que cada tool_call tenga un id único
        c = dict(c)  # copiar para no mutar input
        c["id"] = c.get("id") or f"tool_{idx}"
        idx += 1
        dedup.append(c)
    return dedup

from langchain_core.messages import ToolMessage, AIMessage
from infrastructure.logging import log_execution, log_performance


# ================== Utilidades internas ==================


def _ensure_jsonable(obj: Any) -> Any:
    """Intenta serializar a JSON; cae en model_dump()/dict()/str si hace falta."""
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


@log_performance(threshold_seconds=0.25)  # medir herramientas lentas
async def _maybe_ainvoke(func: Callable, args: Dict[str, Any]) -> Any:
    """
    Invoca una tool que puede exponer: .ainvoke / .invoke / __call__ (sync o async).
    Espera awaitables si aparecen.
    """
    if hasattr(func, "ainvoke"):
        return await func.ainvoke(args)  # type: ignore[attr-defined]
    if hasattr(func, "invoke"):
        tmp = func.invoke(args)  # type: ignore[attr-defined]
        return await tmp if inspect.isawaitable(tmp) else tmp
    tmp = func(args)
    return await tmp if inspect.isawaitable(tmp) else tmp


async def _with_timeout(
    coro, timeout: Optional[float], *, on_timeout: Callable[[], None]
):
    """Envuelve un awaitable con timeout opcional."""
    if timeout is None or timeout <= 0:
        return await coro
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        on_timeout()
        raise


def _prune_history(messages: List[Any], keep_last: int | None) -> List[Any]:
    """Hook opcional para reducir tokens por latencia/costo."""
    if keep_last and keep_last > 0 and len(messages) > keep_last:
        return messages[-keep_last:]
    return messages


@log_performance(threshold_seconds=0.25)  # medir latencia base del LLM
async def _llm_decide(llm, history: List[Any]) -> Any:
    """
    Llama al LLM de forma awaitable:
      - Si existe .ainvoke -> await
      - Si no, ejecuta .invoke en un hilo con asyncio.to_thread (no bloquea el loop)
    """
    if hasattr(llm, "ainvoke"):
        return await llm.ainvoke(history)  # type: ignore[attr-defined]
    return await asyncio.to_thread(llm.invoke, history)  # type: ignore[attr-defined]


# ================== APIs públicas ==================


@log_execution(include_args=True, include_result=False, log_level="DEBUG")
@log_performance(threshold_seconds=1.0)
async def invoke_tools_loop_with_streaming(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    max_rounds: int = 2,
    llm_timeout_s: Optional[float] = None,
    tool_timeout_s: Optional[float] = None,
    prune_keep_last: Optional[int] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Ejecuta hasta N rondas de tool-calls con eventos de progreso.
    Timeouts:
      - llm_timeout_s: tiempo máximo por invocación al LLM (ainvoke/invoke)
      - tool_timeout_s: tiempo máximo por ejecución de tool
    """
    logger.debug(
        "invoke_tools_loop_with_streaming.start tools=%d initial_msgs=%d max_rounds=%d",
        len(tool_map),
        len(messages),
        max_rounds,
    )

    final_response_text: Optional[str] = None
    collected_tool_results: List[str] = []

    history = list(messages)
    prelaunch_tool_calls = _find_prelaunch_tools(history)
    prelaunch_tool_calls = _deduplicate_tool_calls(prelaunch_tool_calls, logger)
    prelaunch_count = len(prelaunch_tool_calls)
    if prelaunch_count:
        logger.debug("prelaunch_tools count=%d", prelaunch_count)
        # Ejecutar tools obvias antes de la primera decisión
        tool_messages: List[ToolMessage] = []
        async def _run_prelaunch(idx: int, call: Dict[str, Any]) -> Tuple[int, str, Any]:
            name = (call.get("name") or "").strip() or f"tool_{idx+1}"
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                msg = f"Tool '{name}' no registrada"
                logger.warning("prelaunch.tool_not_found name=%s", name)
                return idx, name, {"error": msg}
            t1 = monotonic()
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning("prelaunch.tool_timeout name=%s", name),
                )
                result = _ensure_jsonable(raw)
                logger.debug("prelaunch.tool_done name=%s ms=%d", name, int((monotonic() - t1) * 1000))
                return idx, name, result
            except Exception as te:
                logger.exception("prelaunch.tool_error name=%s", name)
                return idx, name, {"error": f"Fallo tool {name}: {te}"}
        prelaunch_results = sorted(await asyncio.gather(*[
            asyncio.create_task(_run_prelaunch(i, c)) for i, c in enumerate(prelaunch_tool_calls)
        ]), key=lambda x: x[0])
        for i, name, result in prelaunch_results:
            tool_messages.append(ToolMessage(
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=prelaunch_tool_calls[i].get("id", name or "tool"),
            ))
        # Inyectar AIMessage vacío con tool_calls y los ToolMessage al historial
        history.append(AIMessage(content="", tool_calls=prelaunch_tool_calls))
        history.extend(tool_messages)
        # Prune si es necesario
        history = _prune_history(history, prune_keep_last)

    for round_num in range(max_rounds):
        yield {
            "type": "progress",
            "message": f"🤖 Ronda {round_num + 1}: Consultando al modelo...",
        }


        t0 = monotonic()
        try:
            # Forzar tool_choice="required" en la primera ronda si el wrapper lo soporta
            llm_args = {"history": history}
            if round_num == 0 and hasattr(llm, "tool_choice"):
                llm_args["tool_choice"] = "required"
            decision = await _with_timeout(
                _llm_decide(llm, history),
                llm_timeout_s,
                on_timeout=lambda: logger.warning(
                    "invoke_tools_loop_with_streaming.llm_timeout round=%d",
                    round_num + 1,
                ),
            )
        except Exception:
            logger.exception(
                "invoke_tools_loop_with_streaming.llm_invoke_failed round=%d",
                round_num + 1,
            )
            yield {
                "type": "progress",
                "message": "❌ Error/timeout consultando al modelo",
            }
            break
        dt = monotonic() - t0
        logger.debug(
            "invoke_tools_loop_with_streaming.llm_decision_ms=%d", int(dt * 1000)
        )

        tool_calls_raw = getattr(decision, "tool_calls", None) or []
        tool_calls = _deduplicate_tool_calls(tool_calls_raw, logger)
        logger.debug("tool_calls_raw=%d tool_calls_dedup=%d", len(tool_calls_raw), len(tool_calls))
        resp_text = getattr(decision, "content", None)
        if resp_text:
            final_response_text = resp_text

        # Si no hay herramientas que ejecutar, salimos
        if not tool_calls:
            yield {
                "type": "progress",
                "message": "✅ No se necesitan herramientas (salida anticipada)",
            }
            break

        yield {
            "type": "progress",
            "message": f"🔧 Ejecutando {len(tool_calls)} herramienta(s)...",
        }

        # Ejecutar tools en paralelo, preservando orden para ToolMessage
        async def _run_one(idx: int, call: Dict[str, Any]) -> Tuple[int, str, Any]:
            name = (call.get("name") or "").strip() or f"tool_{idx+1}"
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                msg = f"Tool '{name}' no registrada"
                logger.warning(
                    "invoke_tools_loop_with_streaming.tool_not_found name=%s", name
                )
                return idx, name, {"error": msg}

            t1 = monotonic()
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning(
                        "invoke_tools_loop_with_streaming.tool_timeout name=%s", name
                    ),
                )
                result = _ensure_jsonable(raw)
                logger.debug(
                    "invoke_tools_loop_with_streaming.tool_done name=%s ms=%d",
                    name,
                    int((monotonic() - t1) * 1000),
                )
                return idx, name, result
            except Exception as te:
                logger.exception(
                    "invoke_tools_loop_with_streaming.tool_error name=%s", name
                )
                return idx, name, {"error": f"Fallo tool {name}: {te}"}

        tasks = [asyncio.create_task(_run_one(i, c)) for i, c in enumerate(tool_calls)]
        results_ordered = sorted(await asyncio.gather(*tasks), key=lambda x: x[0])

        tool_messages: List[ToolMessage] = []
        for i, name, result in results_ordered:
            collected_tool_results.append(
                f"{name}: {result}"
                if "error" not in (result if isinstance(result, dict) else {})
                else f"{name} ERROR: {result}"
            )
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=tool_calls[i].get("id", name or "tool"),
                )
            )

        # Añadir decisión + tool outputs y continuar
        history.append(decision)
        history.extend(tool_messages)

        yield {
            "type": "progress",
            "message": "📝 Procesando respuesta de herramientas...",
        }
        # (pruning opcional para la siguiente ronda)
        history = _prune_history(history, prune_keep_last)

    yield {"type": "progress", "message": "🎯 Generando respuesta final..."}
    yield {
        "type": "result",
        "final_text": final_response_text,
        "tool_results": collected_tool_results,
    }

    logger.debug(
        "invoke_tools_loop_with_streaming.done final_len=%d tool_results=%d",
        len(final_response_text or ""),
        len(collected_tool_results),
    )


@log_execution(include_args=True, include_result=False, log_level="DEBUG")
@log_performance(threshold_seconds=1.0)
async def invoke_tools_streaming(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    initial_tool_calls: Optional[List[Dict[str, Any]]] = None,
    llm_timeout_s: Optional[float] = None,
    tool_timeout_s: Optional[float] = None,
    stream_max_seconds: Optional[float] = None,
    stream_max_chars: Optional[int] = None,
    prune_keep_last: Optional[int] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Streaming incremental con soporte de múltiples rondas de tools.
    Límites:
      - llm_timeout_s por decisión
      - tool_timeout_s por tool
      - stream_max_seconds / stream_max_chars para cortar streams largos "colgados"
    """
    history: List[Any] = list(messages)
    prelaunch_tool_calls = _find_prelaunch_tools(history)
    prelaunch_tool_calls = _deduplicate_tool_calls(prelaunch_tool_calls, logger)
    prelaunch_count = len(prelaunch_tool_calls)
    if prelaunch_count:
        logger.debug("prelaunch_tools count=%d", prelaunch_count)
        tool_messages: List[ToolMessage] = []
        async def _run_prelaunch(idx: int, call: Dict[str, Any]) -> Tuple[int, str, Any]:
            name = (call.get("name") or "").strip() or f"tool_{idx+1}"
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                msg = f"Tool '{name}' no registrada"
                logger.warning("prelaunch.tool_not_found name=%s", name)
                return idx, name, {"error": msg}
            t1 = monotonic()
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning("prelaunch.tool_timeout name=%s", name),
                )
                result = _ensure_jsonable(raw)
                logger.debug("prelaunch.tool_done name=%s ms=%d", name, int((monotonic() - t1) * 1000))
                return idx, name, result
            except Exception as te:
                logger.exception("prelaunch.tool_error name=%s", name)
                return idx, name, {"error": f"Fallo tool {name}: {te}"}
        prelaunch_results = sorted(await asyncio.gather(*[
            asyncio.create_task(_run_prelaunch(i, c)) for i, c in enumerate(prelaunch_tool_calls)
        ]), key=lambda x: x[0])
        for i, name, result in prelaunch_results:
            tool_messages.append(ToolMessage(
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=prelaunch_tool_calls[i].get("id", name or "tool"),
            ))
        history.append(AIMessage(content="", tool_calls=prelaunch_tool_calls))
        history.extend(tool_messages)
        history = _prune_history(history, prune_keep_last)
    pending_tool_calls: Optional[List[Dict[str, Any]]] = initial_tool_calls

    def _stream_budget_ok(start_t: float, emitted: int) -> bool:
        if stream_max_seconds and (monotonic() - start_t) >= stream_max_seconds:
            return False
        if stream_max_chars and emitted >= stream_max_chars:
            return False
        return True

    while True:
        if pending_tool_calls is None:
            t0 = monotonic()
            try:
                # Forzar tool_choice="required" en la primera ronda si el wrapper lo soporta
                llm_args = {"history": history}
                if hasattr(llm, "tool_choice"):
                    llm_args["tool_choice"] = "required"
                decision = await _with_timeout(
                    _llm_decide(llm, history),
                    llm_timeout_s,
                    on_timeout=lambda: logger.warning(
                        "invoke_tools_streaming.llm_timeout"
                    ),
                )
            except Exception:
                logger.exception("invoke_tools_streaming.llm_decision_failed")
                break
            logger.debug(
                "invoke_tools_streaming.llm_decision_ms=%d",
                int((monotonic() - t0) * 1000),
            )

            tool_calls_raw = getattr(decision, "tool_calls", None) or []
            tool_calls = _deduplicate_tool_calls(tool_calls_raw, logger)
            logger.debug("tool_calls_raw=%d tool_calls_dedup=%d", len(tool_calls_raw), len(tool_calls))
            pending_tool_calls = tool_calls
            if pending_tool_calls:
                history.append(AIMessage(content="", tool_calls=pending_tool_calls))
            else:
                # No tools => stream final del modelo con budget
                emitted_chars = 0
                start = monotonic()
                try:
                    for chunk in llm.stream(history):  # type: ignore[arg-type]
                        delta = getattr(chunk, "content", None)
                        if delta:
                            emitted_chars += len(delta)
                            yield {"type": "llm_delta", "delta": delta}
                        if not _stream_budget_ok(start, emitted_chars):
                            logger.warning(
                                "invoke_tools_streaming.stream_budget_exceeded chars=%d",
                                emitted_chars,
                            )
                            break
                except Exception:
                    logger.exception(
                        "invoke_tools_streaming.stream_without_tools_failed"
                    )
                break
        else:
            history.append(AIMessage(content="", tool_calls=pending_tool_calls))

        # Ejecutar tools
        tool_messages: List[ToolMessage] = []

        async def _run_one(call: Dict[str, Any]) -> Tuple[str, Any, str]:
            name = (call.get("name") or "tool").strip()
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                msg = f"Tool '{name}' no registrada"
                logger.warning("invoke_tools_streaming.tool_not_found name=%s", name)
                return (name, {"error": msg}, call.get("id", name))
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning(
                        "invoke_tools_streaming.tool_timeout name=%s", name
                    ),
                )
                return (name, _ensure_jsonable(raw), call.get("id", name))
            except Exception as te:
                logger.exception("invoke_tools_streaming.tool_error name=%s", name)
                return (
                    name,
                    {"error": f"Fallo tool {name}: {te}"},
                    call.get("id", name),
                )

        results = await asyncio.gather(
            *[asyncio.create_task(_run_one(c)) for c in pending_tool_calls]
        )
        for name, result, call_id in results:
            if isinstance(result, dict) and "error" in result:
                yield {"type": "tool_error", "tool": name, "error": result["error"]}
            else:
                yield {"type": "tool_result", "tool": name, "result": result}
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False), tool_call_id=call_id
                )
            )

        history.extend(tool_messages)
        pending_tool_calls = None
        history = _prune_history(history, prune_keep_last)

        # Reanudar stream con budget
        emitted_chars = 0
        start = monotonic()
        try:
            for chunk in llm.stream(history):  # type: ignore[arg-type]
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    pending_tool_calls = chunk.tool_calls
                    break
                delta = getattr(chunk, "content", None)
                if delta:
                    emitted_chars += len(delta)
                    yield {"type": "llm_delta", "delta": delta}
                if not _stream_budget_ok(start, emitted_chars):
                    logger.warning(
                        "invoke_tools_streaming.re_stream_budget_exceeded chars=%d",
                        emitted_chars,
                    )
                    break
        except Exception:
            logger.exception("invoke_tools_streaming.re_stream_failed")
            break

        if not pending_tool_calls:
            break


@log_execution(include_args=True, include_result=False, log_level="DEBUG")
@log_performance(threshold_seconds=1.0)
async def invoke_tools_loop(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    max_rounds: int = 2,
    llm_timeout_s: Optional[float] = None,
    tool_timeout_s: Optional[float] = None,
    prune_keep_last: Optional[int] = None,
) -> tuple[Optional[str], List[str]]:
    """
    Bucle no-stream con timeouts y métricas.
    Retorna: (texto_final, lista_resultados_tools)
    """
    logger.debug(
        "invoke_tools_loop.start tools=%d initial_msgs=%d max_rounds=%d",
        len(tool_map),
        len(messages),
        max_rounds,
    )

    final_response_text: Optional[str] = None
    collected_tool_results: List[str] = []
    history = list(messages)
    prelaunch_tool_calls = _find_prelaunch_tools(history)
    prelaunch_tool_calls = _deduplicate_tool_calls(prelaunch_tool_calls, logger)
    prelaunch_count = len(prelaunch_tool_calls)
    if prelaunch_count:
        logger.debug("prelaunch_tools count=%d", prelaunch_count)
        tool_messages: List[ToolMessage] = []
        async def _run_prelaunch(idx: int, call: Dict[str, Any]) -> Tuple[int, str, Any]:
            name = (call.get("name") or "").strip() or f"tool_{idx+1}"
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                msg = f"Tool '{name}' no registrada"
                logger.warning("prelaunch.tool_not_found name=%s", name)
                return idx, name, {"error": msg}
            t1 = monotonic()
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning("prelaunch.tool_timeout name=%s", name),
                )
                result = _ensure_jsonable(raw)
                logger.debug("prelaunch.tool_done name=%s ms=%d", name, int((monotonic() - t1) * 1000))
                return idx, name, result
            except Exception as te:
                logger.exception("prelaunch.tool_error name=%s", name)
                return idx, name, {"error": f"Fallo tool {name}: {te}"}
        prelaunch_results = sorted(await asyncio.gather(*[
            asyncio.create_task(_run_prelaunch(i, c)) for i, c in enumerate(prelaunch_tool_calls)
        ]), key=lambda x: x[0])
        for i, name, result in prelaunch_results:
            tool_messages.append(ToolMessage(
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=prelaunch_tool_calls[i].get("id", name or "tool"),
            ))
        history.append(AIMessage(content="", tool_calls=prelaunch_tool_calls))
        history.extend(tool_messages)
        history = _prune_history(history, prune_keep_last)

    for round_idx in range(max_rounds):

        t0 = monotonic()
        try:
            # Forzar tool_choice="required" en la primera ronda si el wrapper lo soporta
            llm_args = {"history": history}
            if round_idx == 0 and hasattr(llm, "tool_choice"):
                llm_args["tool_choice"] = "required"
            resp = await _with_timeout(
                _llm_decide(llm, history),
                llm_timeout_s,
                on_timeout=lambda: logger.warning(
                    "invoke_tools_loop.llm_timeout round=%d", round_idx + 1
                ),
            )
        except Exception:
            logger.exception(
                "invoke_tools_loop.llm_invoke_failed round=%d", round_idx + 1
            )
            break
        logger.debug(
            "invoke_tools_loop.llm_decision_ms=%d", int((monotonic() - t0) * 1000)
        )

        tool_calls_raw = getattr(resp, "tool_calls", None) or []
        tool_calls = _deduplicate_tool_calls(tool_calls_raw, logger)
        logger.debug("tool_calls_raw=%d tool_calls_dedup=%d", len(tool_calls_raw), len(tool_calls))
        resp_text = getattr(resp, "content", None)
        if resp_text:
            final_response_text = resp_text
        if not tool_calls:
            break

        # Ejecutar tools en paralelo
        async def _run_one(call: Dict[str, Any]) -> Tuple[str, Any, str]:
            name = (call.get("name") or "").strip() or "tool"
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                logger.warning("invoke_tools_loop.tool_not_found name=%s", name)
                return (
                    name,
                    {"error": f"Tool '{name}' no registrada"},
                    call.get("id", name or "tool"),
                )
            try:
                raw = await _with_timeout(
                    _maybe_ainvoke(tool, args),
                    tool_timeout_s,
                    on_timeout=lambda: logger.warning(
                        "invoke_tools_loop.tool_timeout name=%s", name
                    ),
                )
                return name, _ensure_jsonable(raw), call.get("id", name or "tool")
            except Exception as te:
                logger.exception("invoke_tools_loop.tool_error name=%s", name)
                return (
                    name,
                    {"error": f"Fallo tool {name}: {te}"},
                    call.get("id", name or "tool"),
                )

        results = await asyncio.gather(
            *[asyncio.create_task(_run_one(c)) for c in tool_calls]
        )
        tool_messages: List[ToolMessage] = []
        for name, result, call_id in results:
            collected_tool_results.append(
                f"{name}: {result}"
                if not (isinstance(result, dict) and "error" in result)
                else f"{name} ERROR: {result}"
            )
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False), tool_call_id=call_id
                )
            )

        history.append(resp)
        history.extend(tool_messages)
        history = _prune_history(history, prune_keep_last)

    logger.debug(
        "invoke_tools_loop.done final_len=%d tool_results=%d",
        len(final_response_text or ""),
        len(collected_tool_results),
    )
    return final_response_text, collected_tool_results


__all__ = [
    "invoke_tools_loop",
    "invoke_tools_loop_with_streaming",
    "invoke_tools_streaming",
]
