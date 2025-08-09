from __future__ import annotations

# Mutable global flag set during app startup
beanie_initialized: bool = False


def set_beanie_initialized(value: bool) -> None:
    global beanie_initialized
    beanie_initialized = value
    # Optional: could add logging here if needed


def is_beanie_initialized() -> bool:
    """Return current Beanie initialization state.

    Using a function accessor avoids the common pitfall of importing the
    boolean value directly (which would then be a stale copy after mutation).
    """
    return beanie_initialized
