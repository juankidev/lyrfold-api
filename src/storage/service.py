from functools import lru_cache

import obstore
from obstore.exceptions import NotFoundError as ObstoreNotFound
from obstore.store import LocalStore, ObjectStore, S3Store

from src.storage.config import StorageConfig, storage_settings


class StoredObjectNotFound(Exception):
    """The key has no object. Callers decide what that means for the client."""


class ObjectStorage:
    """The only door to object storage. The rest of the app never touches obstore directly,
    so swapping the client (or the provider) means changing this file.

    Keys are built by the app from UUIDs, never from user-provided names.
    """

    def __init__(self, store: ObjectStore, *, tag_content_type: bool = False) -> None:
        self._store = store
        # Local disk stores no attributes; the content type is also kept in the database.
        self._tag_content_type = tag_content_type

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        attributes = {"Content-Type": content_type} if self._tag_content_type else None
        await obstore.put_async(self._store, key, data, attributes=attributes)

    async def get(self, key: str) -> bytes:
        try:
            result = await obstore.get_async(self._store, key)
        except (ObstoreNotFound, FileNotFoundError) as exc:
            raise StoredObjectNotFound(key) from exc
        return bytes(await result.bytes_async())

    async def delete(self, key: str) -> None:
        """Deleting something that is already gone is not an error."""
        try:
            await obstore.delete_async(self._store, key)
        except (ObstoreNotFound, FileNotFoundError):
            return


def build_store(config: StorageConfig) -> ObjectStore:
    if config.BACKEND == "s3":
        if not config.S3_BUCKET:
            raise RuntimeError("STORAGE_S3_BUCKET is required when STORAGE_BACKEND=s3")
        options = {
            "endpoint": config.S3_ENDPOINT,
            "region": config.S3_REGION,
            "access_key_id": config.S3_ACCESS_KEY_ID,
            "secret_access_key": config.S3_SECRET_ACCESS_KEY,
        }
        return S3Store(config.S3_BUCKET, **{k: v for k, v in options.items() if v is not None})
    config.LOCAL_ROOT.mkdir(parents=True, exist_ok=True)
    return LocalStore(config.LOCAL_ROOT)


@lru_cache
def get_storage() -> ObjectStorage:
    """FastAPI dependency. Tests replace it with an in-memory store."""
    return ObjectStorage(
        build_store(storage_settings), tag_content_type=storage_settings.BACKEND == "s3"
    )
