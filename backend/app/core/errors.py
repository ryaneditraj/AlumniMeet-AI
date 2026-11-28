"""Unified error handling."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from jwt import PyJWTError


class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "error", details=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class NotFoundError(AppError):
    def __init__(self, message="Resource not found", details=None):
        super().__init__(message, 404, "not_found", details)


class ForbiddenError(AppError):
    def __init__(self, message="You do not have permission to perform this action", details=None):
        super().__init__(message, 403, "forbidden", details)


class UnauthorizedError(AppError):
    def __init__(self, message="Authentication required", details=None):
        super().__init__(message, 401, "unauthorized", details)


class ConflictError(AppError):
    def __init__(self, message="Resource already exists", details=None):
        super().__init__(message, 409, "conflict", details)


class ValidationAppError(AppError):
    def __init__(self, message="Validation failed", details=None):
        super().__init__(message, 422, "validation_error", details)


class RateLimitError(AppError):
    def __init__(self, message="Too many requests, please slow down", details=None):
        super().__init__(message, 429, "rate_limited", details)


class ProviderError(AppError):
    """AI provider call failed. Surfaced to admins/users — never silently swallowed."""

    def __init__(self, message="AI provider request failed", details=None):
        super().__init__(message, 502, "provider_error", details)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(PyJWTError)
    async def _jwt_error(_: Request, exc: PyJWTError):
        return JSONResponse(
            status_code=401,
            content={"error": {"code": "unauthorized", "message": "Invalid or expired token"}},
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "An unexpected error occurred"}},
        )
