from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from domain.exceptions import BadRequestError
from infrastructure.core.settings_config import AppSettings
from infrastructure.logging import get_logger
from infrastructure.middleware import (LoggingMiddleware,
                                       SimpleProxyHeadersMiddleware)


class ValueErrorToBadRequestMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        try:
            return await call_next(request)
        except BadRequestError:
            raise
        except ValueError as ve:
            raise BadRequestError(str(ve)) from ve


# Configurar logger
logger = get_logger("middlewares")


def add_middlewares(app: FastAPI, app_settings: AppSettings) -> None:
    """
    Añadir middlewares a la aplicación FastAPI con configuración mejorada.

    Args:
        app: Aplicación FastAPI
        app_settings: Configuración de la aplicación
    """

    logger.info("Configuring middlewares for FastAPI application")
    app.add_middleware(SimpleProxyHeadersMiddleware)
    # Configurar CORS con seguridad mejorada
    cors_origins = app_settings.allowed_origins or ["*"]
    logger.info(
        f"Configuring CORS middleware for environment: {app_settings.environment}"
    )
    logger.info(f"Allowed origins: {cors_origins}")

    # Don't allow credentials when using wildcard origins (*) to satisfy browser CORS rules
    allow_credentials = not (len(cors_origins) == 1 and cors_origins[0] == "*")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
        max_age=86400,
    )

    # Middleware de logging de requests y tracking de errores
    logger.info("Adding request logging and error tracking middleware")
    app.add_middleware(LoggingMiddleware)
    # Convertir ValueError genéricas a BadRequestError central
    app.add_middleware(ValueErrorToBadRequestMiddleware)

    # Middleware de seguridad (solo en producción)
    if app_settings.is_production():
        trusted_hosts = app_settings.trusted_hosts or ["*"]
        logger.info("Adding production security middlewares")

        # TrustedHost middleware
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)

    elif app_settings.is_development():
        logger.info(
            "Development environment - skipping production security middlewares"
        )
        # En desarrollo, podrías agregar middlewares específicos de debugging
        logger.info("Development mode - enabling detailed request logging")

    logger.info("✅ All middlewares configured successfully")
