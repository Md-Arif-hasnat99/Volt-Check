"""Prediction route.

Routes stay thin. The scoring lives in ``app/services/`` so it can be tested
without HTTP.
"""

from fastapi import APIRouter

from app.schemas import PredictRequest, PredictResponse
from app.services.report import build_report

router = APIRouter(tags=["predict"])


@router.post("/predict", response_model=PredictResponse)
def predict(payload: PredictRequest) -> PredictResponse:
    """Turn vehicle details into health, range, price and a verdict."""
    return build_report(payload)
