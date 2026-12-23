import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.mongodb import mongo_manager
from app.routes import auth, calendar, gmail, meetings, webhooks
from app.workers.email_worker import background_maintenance_loop

logging.basicConfig(
    level=logging.INFO if not settings.debug else logging.DEBUG,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logging.getLogger("pymongo").setLevel(logging.WARNING)
for name in ("requests_oauthlib", "urllib3", "googleapiclient"):
    logging.getLogger(name).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mongo_manager.connect()
    stop_event = asyncio.Event()
    worker_task = None
    if settings.enable_background_worker:
        worker_task = asyncio.create_task(background_maintenance_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass
        mongo_manager.disconnect()


app = FastAPI(
    title=settings.app_name,
    description=(
        "MeetMind AI – Intelligent Automatic Meeting Scheduler powered by "
        "Google Gemini AI, Gmail API, Google Calendar API, Pub/Sub, and MongoDB."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(meetings.router)
app.include_router(gmail.router)
app.include_router(calendar.router)
app.include_router(webhooks.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "name": settings.app_name,
        "status": "running",
        "docs_url": "/docs",
        "health_url": "/api/health",
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    db_status = mongo_manager.status()
    return {
        "status": "ok" if db_status["connected"] else "degraded",
        "app": settings.app_name,
        "environment": settings.app_env,
        "default_timezone": settings.default_timezone,
        "services": {
            "mongodb": db_status,
            "gemini": {
                "configured": settings.is_gemini_configured,
                "model": settings.gemini_model,
            },
            "google_oauth": {
                "configured": settings.is_google_oauth_configured,
                "redirect_uri": settings.google_redirect_uri,
            },
            "pubsub": {
                "configured": settings.is_pubsub_configured,
            },
            "encryption_key": {
                "configured": settings.is_encryption_key_configured,
            },
            "background_worker_enabled": settings.enable_background_worker,
        },
    }
