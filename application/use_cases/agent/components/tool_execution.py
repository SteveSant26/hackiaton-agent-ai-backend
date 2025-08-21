from __future__ import annotations

from typing import Any, Dict, List, Optional, AsyncGenerator
import inspect
import json

from langchain_core.messages import ToolMessage


async def invoke_tools_loop_with_streaming(logger, llm, messages, tool_map: Dict[str, Any]) -> AsyncGenerator[Dict[str, Any], None]:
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
            "message": f"🤖 Ronda {round_num + 1}: Consultando al modelo..."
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
            yield {
                "type": "progress", 
                "message": "✅ No se necesitan más herramientas"
            }
            break
            
        yield {
            "type": "progress",
            "message": f"🔧 Ejecutando {len(tool_calls)} herramienta(s)..."
        }
        
        # Ejecutar todas las tool calls y acumular sus ToolMessages
        tool_messages: List[ToolMessage] = []
        
        for i, call in enumerate(tool_calls):
            name = call.get("name")
            args = call.get("args") or {}
            
            yield {
                "type": "progress",
                "message": f"⚙️ Ejecutando herramienta '{name}' ({i+1}/{len(tool_calls)})..."
            }
            
            tool = tool_map.get(name)
            if not tool:
                logger.warning("[invoke_tools_loop_with_streaming] tool_not_found name=%s", name)
                yield {
                    "type": "progress",
                    "message": f"❌ Herramienta '{name}' no encontrada"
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
                    "message": f"✅ Herramienta '{name}' completada"
                }
                
            except Exception as te:
                collected_tool_results.append(f"{name} ERROR: {te}")
                logger.exception(
                    "[invoke_tools_loop_with_streaming] tool_error name=%s", name, exc_info=True
                )
                result = {"error": f"Fallo tool {name}: {te}"}
                
                yield {
                    "type": "progress",
                    "message": f"❌ Error en herramienta '{name}': {str(te)[:100]}..."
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
            "message": f"📝 Procesando respuesta de herramientas..."
        }
    
    yield {
        "type": "progress",
        "message": "🎯 Generando respuesta final..."
    }
    
    # Devolver resultado final
    yield {
        "type": "result",
        "final_text": final_response_text,
        "tool_results": collected_tool_results
    }
    
    logger.debug(
        "[invoke_tools_loop_with_streaming] done final_len=%s tool_results=%s",
        len(final_response_text or ""),
        len(collected_tool_results),
    )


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


__all__ = ["invoke_tools_loop", "invoke_tools_loop_with_streaming"]
