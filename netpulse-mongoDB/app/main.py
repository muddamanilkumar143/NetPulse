from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.db.collections import ensure_indexes
from app.db.mongo import close_client, get_db
from app.routes.devices import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        ensure_indexes(get_db())
        yield
    finally:
        close_client()


app = FastAPI(
    title="NetPulse MongoDB",
    description="MongoDB-backed network device monitoring API",
    lifespan=lifespan,
)
app.include_router(router)
