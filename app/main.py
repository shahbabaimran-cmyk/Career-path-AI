import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.agent_api import router as agent_router
from app.youtube_oauth_api import router as youtube_oauth_router
from services.market.scheduler import run_market_refresh_scheduler

load_dotenv()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler_task = asyncio.create_task(run_market_refresh_scheduler())
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="CareerPath AI",
    description="CareerPath AI API with modular market and assessment agents.",
    version="0.1.0",
    lifespan=lifespan,
)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(agent_router)
app.include_router(youtube_oauth_router)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
