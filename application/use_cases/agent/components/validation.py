from __future__ import annotations

"""Validaciones reutilizables para entradas del agente."""

from domain.exceptions import DomainException


def validate_user_message(content: str, *, min_len: int = 1, max_len: int | None = None) -> None:
    """Valida el mensaje de usuario.

    Reglas:
    - No vacío (tras strip).
    - Longitud mínima configurable.
    - Longitud máxima opcional.
    Lanza DomainException con código semántico.
    """
    if content is None:
        raise DomainException("Mensaje vacío", 400, "empty_message")
    text = content.strip()
    if len(text) < min_len:
        raise DomainException("Mensaje demasiado corto", 400, "short_message")
    if max_len is not None and len(text) > max_len:
        raise DomainException("Mensaje demasiado largo", 400, "long_message")


__all__ = ["validate_user_message"]
