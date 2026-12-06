import uuid
from typing import Protocol


class ExportQueue(Protocol):
    def enqueue(self, export_id: uuid.UUID) -> None: ...


class CeleryExportQueue:
    def enqueue(self, export_id: uuid.UUID) -> None:
        from src.exports.tasks import run_export  # keeps the API importable without a broker

        run_export.delay(str(export_id))


def get_export_queue() -> ExportQueue:
    """FastAPI dependency. Tests replace it with a fake that records the ids."""
    return CeleryExportQueue()
