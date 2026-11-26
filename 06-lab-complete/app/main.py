"""Production-ready mock AI agent for Day 14."""
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from redis import RedisError

from utils.mock_llm import MOCK_RESPONSES, ask as llm_ask

from .auth import verify_api_key
from .config import settings
from .cost_guard import check_budget, record_cost
from .rate_limiter import check_rate_limit
from .redis_client import r, redis_healthy

logger = logging.getLogger("day14.agent")
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(message)s"))
logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False


def log_event(event: str, **fields) -> None:
    logger.info(json.dumps({
        "ts": datetime.now(timezone.utc).isoformat(),
        "lvl": "INFO",
        "event": event,
        **fields,
    }, ensure_ascii=False))


def estimate_tokens(content: str) -> int:
    return max(1, (len(content) + 3) // 4)


MAX_OUTPUT_TOKENS = max(
    estimate_tokens(response) for variants in MOCK_RESPONSES.values() for response in variants
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_event("startup", environment=settings.environment)
    try:
        yield
    finally:
        r.close()
        log_event("shutdown")


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


@app.middleware("http")
async def log_request(request: Request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        log_event(
            "request",
            method=request.method,
            path=request.url.path,
            status=status,
            ms=round((perf_counter() - start) * 1000, 2),
        )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if not redis_healthy():
        return JSONResponse(status_code=503, content={"ready": False, "redis": "unavailable"})
    return {"ready": True}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    input_tokens = estimate_tokens(body.question)
    try:
        check_rate_limit(api_key)
        reservation = check_budget(input_tokens, MAX_OUTPUT_TOKENS)
        try:
            answer = llm_ask(body.question)
        except Exception:
            record_cost(reservation, 0, 0)
            raise
        cost_usd = record_cost(reservation, input_tokens, estimate_tokens(answer))
    except RedisError as exc:
        log_event("redis_unavailable", error_type=type(exc).__name__)
        raise HTTPException(status_code=503, detail="Agent state unavailable") from exc
    log_event("llm_call", cost_usd=cost_usd)
    return {"question": body.question, "answer": answer}
