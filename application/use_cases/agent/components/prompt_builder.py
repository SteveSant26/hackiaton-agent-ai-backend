from __future__ import annotations

from typing import Any, Dict, List

from domain.entities.agent.agent_message import AgentMessageEntity

TRUNCATION_SUFFIX = "\n...[texto recortado]"


def format_history_line(m: AgentMessageEntity, max_chars: int = 300) -> str:
    content = (m.content or "").replace("\n", " ").strip()
    if len(content) > max_chars:
        content = content[: max_chars - 15] + "... (recortado)"
    return f"{m.role}: {content}"


def build_llm_parts(
    *,
    persona: str,
    summary_text: str,
    history: List[AgentMessageEntity],
    agent_cfg,
    attachments_text_blocks: List[str],
    attachments_image_parts: List[Dict[str, Any]],
    user_content: str,
) -> List[Dict[str, Any]]:
    parts: List[Dict[str, Any]] = []
    instructions = (
        "[Instrucciones]\n"
        "Responde SIEMPRE en Markdown bien estructurado (GFM).\n"
        "- Usa títulos y subtítulos (##, ###) para secciones claras como Resumen, Hallazgos, Recomendaciones.\n"
    "  Cuando detectes textos tipo 'Fuentes detalladas:', 'Fuentes:', 'Vacíos / Inconsistencias:', 'Comparación:', 'Alertas:' o 'Siguiente paso:', trátalos como subtítulos (###) sin los dos puntos.\n"
        "- Cuando encuentres listas de 'Campo: Valor' o varios atributos homogéneos, conviértelos en TABLAS Markdown con encabezados (Campo | Valor).\n"
        "- Para comparativas o múltiples elementos similares, usa tablas con columnas claras.\n"
        "- Usa listas con viñetas o numeradas para pasos o puntos clave.\n"
        "- No uses HTML, solo Markdown. No inventes datos; marca lo no disponible con '-'.\n"
        "- Mantén el español del usuario.\n\n"
    "Opcional (si aporta claridad): puedes incluir pequeños gráficos incrustados usando bloques de código Markdown con lenguaje 'chart' o 'chartjs'.\n"
    "Formato: ```chart {\n  \"type\": \"bar|line|radar|doughnut\",\n  \"data\": { ... },\n  \"options\": { ... }\n}```\n"
    "Usa datasets compactos (<= 8 puntos) y evita datos sensibles. Si no aplica, no incluyas gráficos.\n"
        "Tienes fragmentos de documentos ya extraídos como texto plano. "
        "No respondas que no puedes ver/abrir archivos. Usa el texto dado para responder o resumir. "
        "Si falta información específica, pide clarificación concreta."
    )
    parts.append({"type": "text", "text": instructions})
    parts.append({"type": "text", "text": f"[Persona]\n{persona}"})
    if summary_text:
        parts.append({"type": "text", "text": f"[Resumen previo]\n{summary_text}"})
    last_k = agent_cfg.last_messages_for_context
    structured_history = [format_history_line(m) for m in history[-last_k:]]
    if structured_history:
        parts.append(
            {
                "type": "text",
                "text": "[Historial reciente]\n" + "\n".join(structured_history),
            }
        )
    if attachments_text_blocks:
        parts.append(
            {
                "type": "text",
                "text": "Contexto de archivos adjuntos:\n"
                + "\n\n".join(attachments_text_blocks),
            }
        )
    parts.append({"type": "text", "text": user_content})
    parts.extend(attachments_image_parts)
    return parts
