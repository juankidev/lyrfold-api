import os
import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from obstore.store import MemoryStore
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from src.database import get_db
from src.exports import models as exports_models  # noqa: F401
from src.exports.queue import get_export_queue
from src.main import app
from src.manuscripts import models as manuscripts_models  # noqa: F401  (registers the tables)
from src.models import Base
from src.poems import models as poems_models  # noqa: F401
from src.storage.service import ObjectStorage, get_storage
from src.transcription import models as transcription_models  # noqa: F401
from src.transcription.queue import get_job_queue

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://lyrfold:lyrfold@localhost:5433/lyrfold_test",
)


class FakeJobQueue:
    """Records what would be sent to a worker. Tests that need the work done call
    `processing.process` themselves: a real broker is not part of the API tests."""

    def __init__(self) -> None:
        self.enqueued: list[uuid.UUID] = []
        self.error: Exception | None = None

    def enqueue(self, job_id: uuid.UUID) -> None:
        if self.error is not None:
            raise self.error
        self.enqueued.append(job_id)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def engine():
    """A real PostgreSQL, as in production: mocked databases hide real bugs."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def sessions(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def storage() -> ObjectStorage:
    # Photos go to memory in tests; the database is a real PostgreSQL.
    return ObjectStorage(MemoryStore())


@pytest.fixture
def export_queue() -> FakeJobQueue:
    return FakeJobQueue()


@pytest.fixture
def queue() -> FakeJobQueue:
    return FakeJobQueue()


@pytest_asyncio.fixture(loop_scope="session")
async def client(engine, sessions, storage, queue, export_queue) -> AsyncIterator[AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_job_queue] = lambda: queue
    app.dependency_overrides[get_export_queue] = lambda: export_queue
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()

    # Every test starts from an empty database.
    async with engine.begin() as connection:
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
