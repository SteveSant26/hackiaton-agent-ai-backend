from __future__ import annotations

import re
from typing import List


def _kv_run_to_table(lines: List[str]) -> str:
    """Convert a run of key: value lines into a 2-col Markdown table.

    Assumes each line matches something like:
    - "- Key: Value"
    - "* Key: Value"
    - "Key: Value"
    """
    rows = []
    for ln in lines:
        # Strip bullet prefixes
        s = ln.strip()
        if s[:2] in ("- ", "* "):
            s = s[2:].strip()
        # Split on the first colon
        parts = s.split(":", 1)
        if len(parts) != 2:
            continue
        k = parts[0].strip()
        v = parts[1].strip()
        if not k:
            continue
        rows.append((k, v))
    if not rows:
        return "\n".join(lines)
    # Build a simple GFM table
    out = ["| Campo | Valor |", "|:------|:------|"]
    for k, v in rows:
        # Escape pipes to avoid breaking table
        k = k.replace("|", "\\|")
        v = v.replace("|", "\\|")
        out.append(f"| {k} | {v} |")
    return "\n".join(out)


def _maybe_convert_key_value_blocks(md: str) -> str:
    """Find clusters of key: value lines and convert them into tables.

    Heuristic: 3+ consecutive lines matching the pattern.
    Conservative so we don't over-convert casual prose.
    """
    pat = re.compile(
        r"^(?:[\-*]\s*)?([A-Za-zÁÉÍÓÚáéíóú0-9_\.\-/ %]+)\s*:\s+(.+)$"
    )
    lines = md.splitlines()
    res: List[str] = []
    buf: List[str] = []

    def flush():
        nonlocal buf
        if len(buf) >= 3 and all(pat.match(x.strip()) for x in buf):
            res.append(_kv_run_to_table(buf))
        else:
            res.extend(buf)
        buf = []

    for ln in lines:
        if pat.match(ln.strip()):
            buf.append(ln)
        else:
            if buf:
                flush()
            res.append(ln)
    if buf:
        flush()
    return "\n".join(res)


def _normalize_ordered_lists(md: str) -> str:
    """Normalize lists like '1) item' to '1. item'."""
    return re.sub(r"^(\s*)(\d+)\)\s+", r"\1\2. ", md, flags=re.MULTILINE)


def _ensure_heading_spacing(md: str) -> str:
    """Ensure a blank line before headings and collapse excessive blank lines."""
    # Ensure blank line before headings (except at top)
    md = re.sub(r"([^\n])\n(#{1,6} )", r"\1\n\n\2", md)
    # Collapse 3+ newlines into 2
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _promote_simple_section_labels(md: str) -> str:
    """Turn lines like 'Resumen:' into a heading '### Resumen' with the body below.

    Only when the label is at the start of a paragraph.
    """
    def repl(m: re.Match[str]) -> str:
        title = m.group(1).strip()
        rest = m.group(2).strip()
        if not rest:
            return f"### {title}"
        return f"### {title}\n\n{rest}"

    labels = [
        # Core
        "Resumen",
        "Conclusiones",
        "Recomendaciones",
        "Datos clave",
        "Datos claves",
        "Referencias",
        # Common sections seen in outputs
        "Fuentes",
        "Fuentes detalladas",
        "Vacíos / Inconsistencias",
        "Inconsistencias",
        "Comparación",
        "Comparaciones",
        "Alertas",
        "Siguiente paso",
        "Siguiente paso sugerido",
    ]
    # Allow label optionally wrapped in simple HTML tags (common in rich editors)
    # and capture the trailing content after the colon.
    pattern = (
        r"^(?:(?:\*|-)?\s*)"  # optional bullet
        r"(?:<[^>]+>\s*)?"      # optional opening HTML tag
        r"((?:" + "|".join(labels) + r"))"  # the label
        r"(?:\s*<[^>]+>)?"      # optional closing HTML tag
        r"\s*:\s*(.+)$"
    )
    return re.sub(pattern, repl, md, flags=re.MULTILINE)


def prettify_markdown(text: str) -> str:
    """Best-effort Markdown cleanup/structuring without changing semantics.

    - Converts key:value clusters to simple 2-col tables (Campo | Valor)
    - Normalizes ordered list markers
    - Promotes common section labels to headings
    - Ensures reasonable spacing around headings
    """
    if not text:
        return text

    # Mask fenced code blocks (```lang ... ```), so inner content is not transformed
    code_pat = re.compile(r"```[ \t]*[A-Za-z0-9_-]*[ \t]*\n[\s\S]*?\n```", re.MULTILINE)
    code_blocks: List[str] = []

    def _mask(m: re.Match[str]) -> str:
        code_blocks.append(m.group(0))
        return f"@@CODE_BLOCK_{len(code_blocks)-1}@@"

    def _unmask(s: str) -> str:
        for idx, block in enumerate(code_blocks):
            s = s.replace(f"@@CODE_BLOCK_{idx}@@", block)
        return s

    t = text.strip()
    masked = code_pat.sub(_mask, t)
    masked = _maybe_convert_key_value_blocks(masked)
    masked = _normalize_ordered_lists(masked)
    masked = _promote_simple_section_labels(masked)
    masked = _ensure_heading_spacing(masked)
    return _unmask(masked)


__all__ = ["prettify_markdown"]
