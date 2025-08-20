from __future__ import annotations

from typing import Any, Dict, List, Optional
import inspect
import json

from langchain_core.messages import ToolMessage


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


__all__ = ["invoke_tools_loop"]
