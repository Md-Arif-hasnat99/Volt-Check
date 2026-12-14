"""Health check route. Also the target of the uptime pinger."""

from fastapi import APIRouter

from app.config import MODEL_VERSION
from app.schemas import HealthResponse

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", model_version=MODEL_VERSION)
