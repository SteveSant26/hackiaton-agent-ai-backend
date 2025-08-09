from __future__ import annotations

from typing import Optional


def yn_to_bool(value: str) -> Optional[bool]:
    v = (value or "").strip().upper()
    if v == "SI":
        return True
    if v == "NO":
        return False
    return None


def none_if_no_aplica(value: str):
    v = (value or "").strip()
    return None if not v or v.upper() == "NO APLICA" else v


def normalize_date(dd_mm_yyyy: str) -> str:
    raw = (dd_mm_yyyy or "").strip()
    if raw.count("/") != 2:
        return raw
    parts = raw.split("/")
    if len(parts) != 3 or not all(parts):
        return raw
    dd, mm, yyyy = parts
    if len(yyyy) != 4:
        return raw
    return f"{yyyy}-{mm.zfill(2)}-{dd.zfill(2)}"
