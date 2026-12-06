from fastapi import status

from src.exceptions import AppError, NotFoundError
from src.exports.constants import ErrorCode


class ExportNotFound(NotFoundError):
    code = ErrorCode.EXPORT_NOT_FOUND
    message = "The export does not exist."


class ExportNotReady(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = ErrorCode.EXPORT_NOT_READY
    message = "The export is not ready to download."


class NothingToExport(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = ErrorCode.NOTHING_TO_EXPORT
    message = "The poem has no transcribed text to export yet."


class ExportQueueUnavailable(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = ErrorCode.QUEUE_UNAVAILABLE
    message = "The export cannot be started right now. Try again in a moment."
