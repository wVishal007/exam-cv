import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from api.routes.auth import router as users_route
from api.routes.chat import router as chat_route
from api.routes.resume import router as resume_route
from api.routes.job_search import router as job_search_route
from job_finder.services.job_search import run_all_searches
from config.settings import settings
from database.migrations.create_tables import create_all_tables

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (%s)", settings.APP_NAME, settings.APP_ENV)
    try:
        create_all_tables()
    except SQLAlchemyError:
        logger.exception("Database schema setup failed; requests need a reachable database.")

    if settings.SCHEDULER_INTERVAL_HOURS > 0:
        scheduler.add_job(
            run_all_searches,
            trigger=IntervalTrigger(hours=settings.SCHEDULER_INTERVAL_HOURS),
            id="scheduled_job_search_scrape",
            replace_existing=True,
            max_instances=1,
        )
        scheduler.start()
        logger.info(f"Job search scheduler started: scrape every {settings.SCHEDULER_INTERVAL_HOURS} hours")

    yield

    scheduler.shutdown()
    logger.info("Scheduler shut down") 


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
app.include_router(chat_route)
app.include_router(job_search_route)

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
