"""Prediction route.

Routes stay thin. The scoring lives in ``app/services/`` so it can be tested
without HTTP.
"""

from fastapi import APIRouter

from app.schemas import PredictRequest, PredictResponse
from app.services.stub import build_stub_response

router = APIRouter(tags=["predict"])


@router.post("/predict", response_model=PredictResponse)
def predict(payload: PredictRequest) -> PredictResponse:
    """Return the full report shape.

    Step A1: values are placeholders in the contract shape. Step A4 swaps this
    for the trained model and the range, pricing and verdict services.
    """
    return build_stub_response(payload)
