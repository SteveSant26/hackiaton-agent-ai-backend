"""Global Beanie initialization state.

This module provides a simple flag that can be checked across the app to know
whether Beanie (Mongo ODM) was initialized successfully. Use it to gracefully
degrade when the database is unavailable.
"""

from __future__ import annotations

# Mutable global flag set during app startup
beanie_initialized: bool = False

def set_beanie_initialized(value: bool) -> None:
    global beanie_initialized
    beanie_initialized = value
