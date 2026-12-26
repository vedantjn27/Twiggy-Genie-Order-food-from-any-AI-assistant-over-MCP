"""Liveness is process health; readiness requires a real database response."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.errors import ErrorEnvelope, error_response
from app.db.client import MongoConnection

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "ready"]


@router.get("/healthz", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/readyz", response_model=HealthResponse, responses={503: {"model": ErrorEnvelope}})
async def ready(request: Request) -> HealthResponse | JSONResponse:
    connection: MongoConnection = request.app.state.database
    if not await connection.ping():
        return error_response(503, "NOT_READY", "Database is unavailable.", "Try again later.")
    return HealthResponse(status="ready")
