from fastapi import status

from src.exceptions import AppError, NotFoundError
from src.transcription.constants import ErrorCode


class JobNotFound(NotFoundError):
    code = ErrorCode.JOB_NOT_FOUND
    message = "The transcription job does not exist."


class TranscriptionNotFound(NotFoundError):
    code = ErrorCode.TRANSCRIPTION_NOT_FOUND
    message = "The transcription does not exist."


class QueueUnavailable(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = ErrorCode.QUEUE_UNAVAILABLE
    message = "Transcription cannot be started right now. Try again in a moment."
