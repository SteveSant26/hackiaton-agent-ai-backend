from __future__ import annotations

from .base import DomainException


class SocialNotFoundError(DomainException):
    def __init__(self, message: str = "Social profile not found"):
        super().__init__(message, 404, "not_found")


class SocialAuthError(DomainException):
    def __init__(self, message: str = "Auth error contacting social upstream"):
        super().__init__(message, 401, "auth_error")


class SocialTimeoutError(DomainException):
    def __init__(self, message: str = "Timeout contacting social upstream"):
        super().__init__(message, 504, "timeout")


class SocialUpstreamError(DomainException):
    def __init__(self, message: str = "Unexpected upstream error"):
        super().__init__(message, 502, "upstream_error")


__all__ = [
    "SocialNotFoundError",
    "SocialAuthError",
    "SocialTimeoutError",
    "SocialUpstreamError",
]
