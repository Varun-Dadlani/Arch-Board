from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import engine
from app.models.base import Base
from app.models import boards, chat_messages, users
from app.routes import auth, boards as board_routes


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.execute(text("SELECT pg_advisory_xact_lock(27182818)"))
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text(
            "ALTER TABLE boards ADD COLUMN IF NOT EXISTS live_document JSONB, "
            "ADD COLUMN IF NOT EXISTS revision BIGINT NOT NULL DEFAULT 0"
        ))
    yield
    await engine.dispose()


app = FastAPI(title="ARCH-BOARD API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(board_routes.router)
app.include_router(auth.router)
