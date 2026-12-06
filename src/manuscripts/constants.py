MAX_IMAGE_BYTES = 10 * 1024 * 1024
ROTATIONS = (0, 90, 180, 270)
# Same floor the frontend's crop panel enforces: a crop never collapses into nothing.
MIN_CROP_SIDE = 0.1

# What the user may upload. The type is decided by looking at the bytes, never by the
# filename or the Content-Type header the client claims.
EXTENSION_BY_CONTENT_TYPE = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class ErrorCode:
    PAGE_NOT_FOUND = "PAGE_NOT_FOUND"
    IMAGE_EMPTY = "IMAGE_EMPTY"
    IMAGE_TOO_LARGE = "IMAGE_TOO_LARGE"
    IMAGE_TYPE_NOT_SUPPORTED = "IMAGE_TYPE_NOT_SUPPORTED"
    REPLACED_PAGE_INVALID = "REPLACED_PAGE_INVALID"
    PAGE_NUMBER_OUT_OF_RANGE = "PAGE_NUMBER_OUT_OF_RANGE"
    IMAGE_UNAVAILABLE = "IMAGE_UNAVAILABLE"
