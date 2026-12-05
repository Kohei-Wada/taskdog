"""FastAPI exception handlers.

Registers application-wide handlers that translate domain exceptions into
appropriate HTTP responses, so individual endpoints don't need to repeat
try/except blocks.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from taskdog_core.domain.exceptions.backup_exceptions import (
    BackupNotSupportedError,
    BackupValidationError,
)
from taskdog_core.domain.exceptions.notes_exceptions import NotesTooLargeError
from taskdog_core.domain.exceptions.tag_exceptions import TagNotFoundException
from taskdog_core.domain.exceptions.task_exceptions import (
    ConflictError,
    TaskNotFoundException,
    TaskValidationError,
)


async def _not_found_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map not-found domain exceptions to 404 NOT_FOUND."""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)}
    )


async def _bad_request_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map validation domain exceptions to 400 BAD_REQUEST."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)}
    )


async def _unprocessable_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map oversized-content domain exceptions to 422 UNPROCESSABLE_ENTITY.

    Matches the status FastAPI returns when a request body exceeds
    ``MAX_NOTES_LENGTH`` on ``PUT``.
    """
    return JSONResponse(status_code=422, content={"detail": str(exc)})


async def _not_implemented_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map unsupported-operation domain exceptions to 501 NOT_IMPLEMENTED."""
    return JSONResponse(
        status_code=status.HTTP_501_NOT_IMPLEMENTED, content={"detail": str(exc)}
    )


async def _conflict_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Map optimistic-locking conflict exceptions to 409 CONFLICT."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)}
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register domain exception handlers on the FastAPI app.

    - TaskNotFoundException, TagNotFoundException -> 404 NOT_FOUND
    - TaskValidationError (and subclasses), BackupValidationError -> 400 BAD_REQUEST
    - NotesTooLargeError -> 422 UNPROCESSABLE_ENTITY (more specific than the
      TaskValidationError mapping it would otherwise inherit)
    - ConflictError -> 409 CONFLICT
    - BackupNotSupportedError -> 501 NOT_IMPLEMENTED

    Starlette resolves handlers by walking the exception's MRO, so registering
    TaskValidationError also covers TaskAlreadyFinishedError, TaskNotStartedError,
    and the other validation subclasses.

    Args:
        app: FastAPI application instance
    """
    app.add_exception_handler(TaskNotFoundException, _not_found_handler)
    app.add_exception_handler(TagNotFoundException, _not_found_handler)
    app.add_exception_handler(TaskValidationError, _bad_request_handler)
    app.add_exception_handler(NotesTooLargeError, _unprocessable_handler)
    app.add_exception_handler(ConflictError, _conflict_handler)
    app.add_exception_handler(BackupValidationError, _bad_request_handler)
    app.add_exception_handler(BackupNotSupportedError, _not_implemented_handler)
