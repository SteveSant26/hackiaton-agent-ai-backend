from __future__ import annotations

from typing import Any, Dict, List, Optional, AsyncGenerator
import inspect
import json

from langchain_core.messages import ToolMessage, AIMessage


async def invoke_tools_loop_with_streaming(
    logger, llm, messages, tool_map: Dict[str, Any]
) -> AsyncGenerator[Dict[str, Any], None]:
    """Ejecuta hasta 2 rondas de tool-calls del LLM con streaming de progreso."""
    logger.debug(
        "[invoke_tools_loop_with_streaming] start tools=%s initial_msgs=%s",
        len(tool_map),
        len(messages),
    )

    final_response_text: Optional[str] = None
    collected_tool_results: List[str] = []

    for round_num in range(2):
        yield {
            "type": "progress",
            "message": f"🤖 Ronda {round_num + 1}: Consultando al modelo...",
        }

        if hasattr(llm, "ainvoke"):
            resp = await llm.ainvoke(messages)
        else:
            resp = llm.invoke(messages)

        tool_calls = getattr(resp, "tool_calls", None)
        resp_text = getattr(resp, "content", None)

        if resp_text:
            final_response_text = resp_text

        if not tool_calls:
            yield {"type": "progress", "message": "✅ No se necesitan más herramientas"}
            break

        yield {
            "type": "progress",
            "message": f"🔧 Ejecutando {len(tool_calls)} herramienta(s)...",
        }

        # Ejecutar todas las tool calls y acumular sus ToolMessages
        tool_messages: List[ToolMessage] = []

        for i, call in enumerate(tool_calls):
            name = call.get("name")
            args = call.get("args") or {}

            yield {
                "type": "progress",
                "message": f"⚙️ Ejecutando herramienta '{name}' ({i+1}/{len(tool_calls)})...",
            }

            tool = tool_map.get(name)
            if not tool:
                logger.warning(
                    "[invoke_tools_loop_with_streaming] tool_not_found name=%s", name
                )
                yield {
                    "type": "progress",
                    "message": f"❌ Herramienta '{name}' no encontrada",
                }
                continue

            try:
                result = None
                if hasattr(tool, "ainvoke"):
                    result = await tool.ainvoke(args)
                else:
                    tmp = tool.invoke(args)
                    if inspect.isawaitable(tmp):
                        result = await tmp
                    else:
                        result = tmp

                # Serializar resultado
                try:
                    json.dumps(result)
                except TypeError:
                    if hasattr(result, "model_dump"):
                        result = result.model_dump()
                    elif hasattr(result, "dict"):
                        result = result.dict()
                    else:
                        result = str(result)

                collected_tool_results.append(f"{name}: {result}")

                yield {
                    "type": "progress",
                    "message": f"✅ Herramienta '{name}' completada",
                }

            except Exception as te:
                collected_tool_results.append(f"{name} ERROR: {te}")
                logger.exception(
                    "[invoke_tools_loop_with_streaming] tool_error name=%s",
                    name,
                    exc_info=True,
                )
                result = {"error": f"Fallo tool {name}: {te}"}

                yield {
                    "type": "progress",
                    "message": f"❌ Error en herramienta '{name}': {str(te)[:100]}...",
                }

            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=call.get("id", name),
                )
            )

        # Añadir respuesta con tool calls y luego todos los tool messages
        messages.append(resp)
        messages.extend(tool_messages)

        yield {
            "type": "progress",
            "message": f"📝 Procesando respuesta de herramientas...",
        }

    yield {"type": "progress", "message": "🎯 Generando respuesta final..."}

    # Devolver resultado final
    yield {
        "type": "result",
        "final_text": final_response_text,
        "tool_results": collected_tool_results,
    }

    logger.debug(
        "[invoke_tools_loop_with_streaming] done final_len=%s tool_results=%s",
        len(final_response_text or ""),
        len(collected_tool_results),
    )


async def invoke_tools_streaming(
    logger,
    llm,
    messages: List[Any],
    tool_map: Dict[str, Any],
    *,
    initial_tool_calls: Optional[List[Dict[str, Any]]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Ejecuta herramientas detectadas y reanuda el streaming del LLM emitiendo eventos incrementales.

    Emite dicts con estos tipos para que el llamador traduzca a SSE:
      - {"type": "tool_call_start", "tool": str, "args": dict}
      - {"type": "tool_result", "tool": str, "result": Any}
      - {"type": "tool_error", "tool": str, "error": str}
      - {"type": "llm_delta", "delta": str}
      - {"type": "progress", "message": str}

    Maneja múltiples rondas si el modelo vuelve a pedir herramientas durante el sub-stream.
    """
    # Copia defensiva para no mutar la lista original del llamador inesperadamente
    history: List[Any] = list(messages)

    # Bucle de rondas: mientras el modelo pida tool calls, las atendemos y reanudamos stream
    pending_tool_calls: Optional[List[Dict[str, Any]]] = initial_tool_calls
    while True:
        if pending_tool_calls is None:
            # Hacer una invocación no streaming para obtener tool_calls estructurados
            try:
                if hasattr(llm, "ainvoke"):
                    decision = await llm.ainvoke(history)
                else:
                    decision = llm.invoke(history)
            except Exception:
                logger.exception(
                    "[invoke_tools_streaming] fallo consultando tool_calls",
                    exc_info=True,
                )
                break
            pending_tool_calls = getattr(decision, "tool_calls", None) or []
            # Si hubo texto directo, podemos ignorarlo aquí; el stream posterior lo cubrirá
            if pending_tool_calls:
                # Añadir un AIMessage sintético con los tool_calls para mantener el rastro de conversación
                history.append(AIMessage(content="", tool_calls=pending_tool_calls))
        else:
            # Tenemos tool calls iniciales detectados desde fuera; registrar el mensaje AI
            history.append(AIMessage(content="", tool_calls=pending_tool_calls))

        if not pending_tool_calls:
            # No hay herramientas que ejecutar, pasar a streaming final del modelo
            try:
                for chunk in llm.stream(history):  # type: ignore[arg-type]
                    delta = getattr(chunk, "content", None)
                    if delta:
                        yield {"type": "llm_delta", "delta": delta}
                break
            except Exception:
                logger.exception(
                    "[invoke_tools_streaming] fallo en stream sin tools", exc_info=True
                )
                break

        # Ejecutar tools detectadas
        tool_messages: List[ToolMessage] = []
        for call in pending_tool_calls:
            name = call.get("name") or "tool"
            args = call.get("args") or {}
            yield {"type": "tool_call_start", "tool": name, "args": args}
            tool = tool_map.get(str(name))
            if not tool:
                logger.warning("[invoke_tools_streaming] tool_not_found name=%s", name)
                yield {
                    "type": "tool_error",
                    "tool": name or "unknown",
                    "error": f"Tool '{name}' no registrada",
                }
                # Aun así añadimos un mensaje de tool con error para que el modelo pueda manejarlo
                err_payload = {"error": f"Tool '{name}' no registrada"}
                tool_messages.append(
                    ToolMessage(
                        content=json.dumps(err_payload, ensure_ascii=False),
                        tool_call_id=call.get("id", name or "tool"),
                    )
                )
                continue
            try:
                result = None
                if hasattr(tool, "ainvoke"):
                    result = await tool.ainvoke(args)
                else:
                    tmp = tool.invoke(args)
                    if inspect.isawaitable(tmp):
                        result = await tmp
                    else:
                        result = tmp
                # Asegurar serialización segura
                try:
                    json.dumps(result)
                except TypeError:
                    if hasattr(result, "model_dump"):
                        result = result.model_dump()
                    elif hasattr(result, "dict"):
                        result = result.dict()
                    else:
                        result = str(result)
                yield {"type": "tool_result", "tool": name, "result": result}
            except Exception as te:
                logger.exception(
                    "[invoke_tools_streaming] tool_error name=%s", name, exc_info=True
                )
                result = {"error": f"Fallo tool {name}: {te}"}
                yield {"type": "tool_error", "tool": name, "error": str(te)}

            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=call.get("id", name),
                )
            )

        # Tras ejecutar tools, añadimos los ToolMessage al historial y reanudamos stream
        history.extend(tool_messages)

        # Reanudar streaming del LLM; si vuelve a pedir herramientas, repetimos el ciclo
        pending_tool_calls = None
        try:
            for chunk in llm.stream(history):  # type: ignore[arg-type]
                # Si el modelo genera nuevos tool calls en medio del stream, pivotear
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    pending_tool_calls = chunk.tool_calls
                    break
                delta = getattr(chunk, "content", None)
                if delta:
                    yield {"type": "llm_delta", "delta": delta}
        except Exception:
            logger.exception(
                "[invoke_tools_streaming] fallo en re-stream", exc_info=True
            )
            break

        # Si no hay más tool calls, hemos terminado
        if not pending_tool_calls:
            break


async def invoke_tools_loop(logger, llm, messages, tool_map: Dict[str, Any]):
    """Ejecuta hasta 2 rondas de tool-calls del LLM y devuelve (texto_final, resultados)."""
    logger.debug(
        "[invoke_tools_loop] start tools=%s initial_msgs=%s",
        len(tool_map),
        len(messages),
    )
    final_response_text: Optional[str] = None
    collected_tool_results: List[str] = []
    for _ in range(2):
        if hasattr(llm, "ainvoke"):
            resp = await llm.ainvoke(messages)  # type: ignore[attr-defined]
        else:  # pragma: no cover
            resp = llm.invoke(messages)  # type: ignore[arg-type]
        tool_calls = getattr(resp, "tool_calls", None)
        resp_text = getattr(resp, "content", None)
        if resp_text:
            final_response_text = resp_text
        if not tool_calls:
            break
        # Ejecutar todas las tool calls y acumular sus ToolMessages
        tool_messages: List[ToolMessage] = []
        for call in tool_calls:
            name = call.get("name")
            args = call.get("args") or {}
            tool = tool_map.get(name)
            if not tool:
                logger.warning("[invoke_tools_loop] tool_not_found name=%s", name)
                continue
            try:
                result = None
                if hasattr(tool, "ainvoke"):
                    result = await tool.ainvoke(args)
                else:
                    tmp = tool.invoke(args)
                    if inspect.isawaitable(tmp):
                        result = await tmp
                    else:
                        result = tmp
                try:
                    json.dumps(result)
                except TypeError:
                    if hasattr(result, "model_dump"):
                        result = result.model_dump()
                    elif hasattr(result, "dict"):
                        result = result.dict()
                    else:  # pragma: no cover
                        result = str(result)
                collected_tool_results.append(f"{name}: {result}")
            except Exception as te:  # pragma: no cover
                collected_tool_results.append(f"{name} ERROR: {te}")
                logger.exception(
                    "[invoke_tools_loop] tool_error name=%s", name, exc_info=True
                )
                result = {"error": f"Fallo tool {name}: {te}"}
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=call.get("id", name),
                )
            )
        # Añadir UNA sola vez la respuesta con tool calls y luego todos los tool messages
        messages.append(resp)
        messages.extend(tool_messages)
    logger.debug(
        "[invoke_tools_loop] done final_len=%s tool_results=%s",
        len(final_response_text or ""),
        len(collected_tool_results),
    )
    return final_response_text, collected_tool_results


__all__ = [
    "invoke_tools_loop",
    "invoke_tools_loop_with_streaming",
    "invoke_tools_streaming",
]
