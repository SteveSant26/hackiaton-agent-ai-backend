from fastapi import FastAPI

from infrastructure.logging import get_logger

# Configurar logger
logger = get_logger("exception_handlers")


def setup_exception_handlers(app: FastAPI) -> None:
    """Configurar manejo global de excepciones estandarizado"""
    logger.info("Setting up standardized global exception handlers")
    # Import diferido para evitar problemas de path durante carga temprana de tests
    from api.http.common.exception_handler import \
        GlobalExceptionHandler  # type: ignore

    GlobalExceptionHandler.setup_error_handlers(app)
