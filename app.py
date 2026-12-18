import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes.auth import router as users_route
from api.routes.resume import router as resume_route
from config.settings import settings
from database.migrations import create_tables

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (%s)", settings.APP_NAME, settings.APP_ENV)
    yield 


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

cors_origins = settings.cors_origins
allow_origins = cors_origins or (["*"] if not settings.is_production else [])
if not allow_origins:
    logger.warning("CORS_ORIGINS is empty; browser clients will be blocked.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=bool(cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api")
async def api_root():
    return {"message": "Resume Analyzer API is running"}


app.include_router(users_route)
app.include_router(resume_route)

# Serve the built frontend last so API routes take precedence.
_here = Path(__file__).resolve().parent
_frontend_candidates = [
    _here / "frontend" / "dist",          # when running from backend/ and dist is copied here
    _here.parent / "frontend" / "dist",   # project/frontend/dist (sibling layout)
    Path.cwd() / "frontend" / "dist",     # legacy CWD-relative behavior
]
for _candidate in _frontend_candidates:
    if _candidate.exists():
        app.mount("/", StaticFiles(directory=str(_candidate), html=True), name="frontend")
        logger.info("Serving frontend from %s", _candidate)
        break
else:
    logger.info("Frontend dist not found; running API-only mode.")
