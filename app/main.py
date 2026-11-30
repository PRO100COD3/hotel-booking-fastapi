from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import accounts, guest, manager
from app.db.session import engine
from app.services.cache import redis


@asynccontextmanager
async def lifespan(app):
    yield
    await redis.aclose()
    await engine.dispose()


app = FastAPI(title="Бронирование номеров в отелях", version="1.0", lifespan=lifespan)
for router in (accounts.router, guest.router, manager.router):
    app.include_router(router, prefix="/api/v1")
