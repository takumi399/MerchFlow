"""FastAPI application entrypoint with lifespan-managed DB & LangGraph checkpointer."""

from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.db.init_db import init_db
from app.graph.checkpointer import get_checkpointer
from app.graph.workflow import build_workflow


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize database, knowledge seed data, checkpointer, and compiled workflow."""
    await init_db()
    bg_tasks: set[asyncio.Task] = set()
    app.state.bg_tasks = bg_tasks

    async with get_checkpointer() as checkpointer:
        app.state.checkpointer = checkpointer
        app.state.workflow = build_workflow(checkpointer=checkpointer)
        try:
            yield
        finally:
            pending = list(bg_tasks)
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)


app = FastAPI(
    title="MerchFlow 品效工坊 API",
    version="0.1.0",
    description="LangGraph multi-channel e-commerce marketing workflow with RAG, compliance audit loop, and HITL review.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _sanitize_non_finite_floats(obj: Any) -> Any:
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_non_finite_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_non_finite_floats(v) for v in obj]
    if isinstance(obj, tuple):
        return [_sanitize_non_finite_floats(v) for v in obj]
    return obj


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return 422 JSON even when request payload contains non-finite floats (NaN/Infinity)."""
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(_sanitize_non_finite_floats(exc.errors()))},
    )


app.include_router(api_router)
