import traceback
from typing import Dict, List

from beanie.exceptions import CollectionWasNotInitialized
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError, PyMongoError

from domain.exceptions import DomainException
from infrastructure.logging import get_logger

logger = get_logger("exception_handler")


class ErrorHandler:
    """Middleware para manejo de errores - Adaptado para Beanie/MongoDB"""

    @staticmethod
    def handle_domain_exception(request: Request, exc: DomainException) -> JSONResponse:
        logger.warning(f"[{exc.identifier}] {exc.message} - Path: {request.url}")
        error_response = {
            "message": exc.message,
            "errors": {exc.identifier: [exc.message]},
            "detail": [
                {"identifier": exc.identifier, "message": exc.message}
            ],
            "code": exc.code,
        }
        return JSONResponse(status_code=exc.code, content=error_response)

    @staticmethod
    def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        raw_errors = exc.errors()
        logger.warning(
            f"Validation error: {len(raw_errors)} field(s) - Path: {request.url}"
        )
        errors: Dict[str, List[str]] = {}
        details: List[Dict[str, str]] = []
        for error in raw_errors:
            loc = error.get("loc", [])
            # Typical loc: ("body", "user_data", "email") or ("body", "email")
            simple_field = str(loc[-1]) if loc else "validation"
            errors.setdefault(simple_field, []).append(error.get("msg", "Invalid"))
            details.append(
                {
                    "field": simple_field,
                    "message": error.get("msg", "Invalid"),
                    "type": error.get("type", "value_error"),
                }
            )

        error_response = {
            "errors": errors,
            "detail": details,
            "code": 400,
        }

        return JSONResponse(status_code=400, content=error_response)

    @staticmethod
    def handle_database_error(request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, DuplicateKeyError):
            msg = "Resource already exists (duplicate key)"
            error_response = {
                "message": msg,
                "errors": {"database": [msg]},
                "detail": [{"identifier": "duplicate_key", "message": msg}],
                "code": 409,
            }
            status_code = 409
        elif isinstance(exc, PyMongoError):
            msg = "Database error occurred"
            error_response = {
                "message": msg,
                "errors": {"database": [msg]},
                "detail": [{"identifier": "database_error", "message": msg}],
                "code": 500,
            }
            status_code = 500
        else:
            msg = "Unexpected database error"
            error_response = {
                "message": msg,
                "errors": {"database": [msg]},
                "detail": [{"identifier": "unexpected_db_error", "message": msg}],
                "code": 500,
            }
            status_code = 500

        logger.error(f"Database error: {str(exc)} - Path: {request.url}")
        return JSONResponse(status_code=status_code, content=error_response)

    @staticmethod
    def handle_generic_exception(request: Request, exc: Exception) -> JSONResponse:
        msg = str(exc)
        error_response = {
            "message": msg,
            "errors": {"internal_server_error": [msg]},
            "detail": [{"identifier": "internal_server_error", "message": msg}],
            "code": 500,
        }
        logger.error(
            f"Unhandled exception: {type(exc).__name__}: {str(exc)} - Path: {request.url}"
        )
        logger.error(f"Traceback: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content=error_response)


def setup_exception_handlers(app: FastAPI):
    handler = ErrorHandler()

    @app.exception_handler(DomainException)
    async def domain_exception_handler(request: Request, exc: DomainException):
        return handler.handle_domain_exception(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ):
        return handler.handle_validation_error(request, exc)

    @app.exception_handler(DuplicateKeyError)
    async def duplicate_key_error_handler(request: Request, exc: DuplicateKeyError):
        return handler.handle_database_error(request, exc)

    @app.exception_handler(PyMongoError)
    async def pymongo_error_handler(request: Request, exc: PyMongoError):
        return handler.handle_database_error(request, exc)

    @app.exception_handler(CollectionWasNotInitialized)
    async def beanie_not_initialized_handler(
        request: Request, exc: CollectionWasNotInitialized
    ):
        # Return a clearer message when DB isn't up
        error_response = {
            "errors": {"database": ["Database not initialized or unavailable"]},
            "code": 503,
        }
        logger.warning(
            f"Beanie collection not initialized - Path: {request.url} - Returning 503"
        )
        return JSONResponse(status_code=503, content=error_response)

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        return handler.handle_generic_exception(request, exc)

    logger.info("✅ Exception handlers configured (Beanie/MongoDB style)")


class GlobalExceptionHandler:
    @staticmethod
    def setup_error_handlers(app: FastAPI):
        setup_exception_handlers(app)
