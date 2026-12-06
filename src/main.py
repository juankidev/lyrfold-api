from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import settings
from src.exceptions import register_exception_handlers
from src.exports.router import router as exports_router
from src.manuscripts.router import router as manuscripts_router
from src.poems.router import router as poems_router
from src.transcription.router import router as transcription_router

SHOW_DOCS_IN = {"local", "staging"}

app = FastAPI(
    title="Lyrfold API",
    # No interactive docs outside local and staging.
    openapi_url="/openapi.json" if settings.ENVIRONMENT in SHOW_DOCS_IN else None,
    docs_url="/docs" if settings.ENVIRONMENT in SHOW_DOCS_IN else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)
register_exception_handlers(app)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(poems_router)
api_v1.include_router(manuscripts_router)
api_v1.include_router(transcription_router)
api_v1.include_router(exports_router)
app.include_router(api_v1)


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}
