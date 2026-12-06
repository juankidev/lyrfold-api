from fastapi import status

from src.exceptions import AppError, NotFoundError
from src.manuscripts.constants import ErrorCode


class PageNotFound(NotFoundError):
    code = ErrorCode.PAGE_NOT_FOUND
    message = "The page does not exist."


class ImageEmpty(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = ErrorCode.IMAGE_EMPTY
    message = "The image is empty."


class ImageTooLarge(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = ErrorCode.IMAGE_TOO_LARGE
    message = "The image is larger than the allowed size."


class ImageTypeNotSupported(AppError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = ErrorCode.IMAGE_TYPE_NOT_SUPPORTED
    message = "Only JPEG, PNG and WebP images are accepted."


class ReplacedPageInvalid(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = ErrorCode.REPLACED_PAGE_INVALID
    message = "The page to replace does not belong to this poem."


class PageNumberOutOfRange(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = ErrorCode.PAGE_NUMBER_OUT_OF_RANGE
    message = "The page number is outside the poem's pages."


class ImageUnavailable(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = ErrorCode.IMAGE_UNAVAILABLE
    message = "The image of this page is not available."
