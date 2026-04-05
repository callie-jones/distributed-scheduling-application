import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.messaging import ensure_worker_queue
from app.seed import seed_if_empty
from app.routers import auth, facilities, health, reservations, resources, users

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    except Exception:
        logger.exception("Seed failed")
        raise
    finally:
        db.close()
    try:
        ensure_worker_queue()
    except Exception:
        logger.warning("RabbitMQ not available; queue setup skipped", exc_info=True)
    yield


settings = get_settings()
app = FastAPI(title="Facility Reservation API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(users.router, prefix=settings.api_prefix)
app.include_router(facilities.router, prefix=settings.api_prefix)
app.include_router(resources.router, prefix=settings.api_prefix)
app.include_router(reservations.router, prefix=settings.api_prefix)


@app.get("/")
def root() -> dict:
    return {"service": "facility-reservation-api", "docs": "/docs"}
