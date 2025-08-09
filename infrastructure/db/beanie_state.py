from __future__ import annotations

# Mutable global flag set during app startup
beanie_initialized: bool = False

def set_beanie_initialized(value: bool) -> None:
    global beanie_initialized
    beanie_initialized = value
