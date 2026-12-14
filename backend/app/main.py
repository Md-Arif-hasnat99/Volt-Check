"""The FastAPI app: CORS, routers and one readable 500 handler."""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import DEFAULT_ALLOWED_ORIGINS, MODEL_VERSION
from app.routes import health, predict

app = FastAPI(
    title="VoltCheck API",
    description="Battery health, real-world range and a price verdict for used EVs.",
    version=MODEL_VERSION,
)


def _allowed_origins() -> list[str]:
    """Local dev by default, plus anything in ALLOWED_ORIGINS at deploy time."""
    extra = os.getenv("ALLOWED_ORIGINS", "")
    origins = list(DEFAULT_ALLOWED_ORIGINS)
    origins += [o.strip() for o in extra.split(",") if o.strip()]
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(predict.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never leak a stack trace to the browser. The frontend shows this text."""
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our side. Try again."},
    )
