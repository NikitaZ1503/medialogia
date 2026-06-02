from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.db.session import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Media Analysis Service",
    description="URL → download → transcribe → analyze → JSON report",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(api_router)
