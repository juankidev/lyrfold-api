from fastapi import status

from src.exceptions import AppError, NotFoundError
from src.poems.constants import ErrorCode


class PoemNotFound(NotFoundError):
    code = ErrorCode.POEM_NOT_FOUND
    message = "The poem does not exist."


class PoemNotArchived(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = ErrorCode.POEM_NOT_ARCHIVED
    message = "Only an archived poem can be deleted. Archive it first."
