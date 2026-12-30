from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.realtime import ws_manager
from app.routers import ai_and_portal, auth, banquet, dashboard, finance, hotel, operations, reservations, restaurant
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} ({settings.APP_ENV})...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        res = seed_database(db)
        logger.info(f"Database ready: {res}")
    finally:
        db.close()
    yield
    logger.info(f"Shutting down {settings.APP_NAME}...")


app = FastAPI(
    title="HOTEL OS AI API",
    description="Single-property Indian Hotel Management & AI Automation Operating System",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "app": settings.APP_NAME, "currency": settings.DEFAULT_CURRENCY, "timezone": settings.DEFAULT_TIMEZONE}


prefix = settings.API_V1_STR
app.include_router(auth.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(hotel.router, prefix=prefix)
app.include_router(reservations.router, prefix=prefix)
app.include_router(restaurant.router, prefix=prefix)
app.include_router(banquet.router, prefix=prefix)
app.include_router(operations.router, prefix=prefix)
app.include_router(finance.router, prefix=prefix)
app.include_router(ai_and_portal.router, prefix=prefix)


@app.websocket("/api/v1/ws/{channel}")
async def websocket_endpoint(websocket: WebSocket, channel: str = "global"):
    await ws_manager.connect(websocket, channel)
    try:
        await websocket.send_json({"event": "connected", "channel": channel})
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong", "channel": channel})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, channel)
