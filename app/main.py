import logging
import re
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, field_validator

from .config import Settings, get_settings
from .vodafone import send_sms

log = logging.getLogger("sms-api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if not settings.api_keys:
        raise RuntimeError("API_KEYS is empty: set at least one key in .env")
    async with httpx.AsyncClient() as client:
        app.state.http = client
        yield


_docs = get_settings().enable_docs
app = FastAPI(
    title="Vodafone Web2SMS API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(
    key: Annotated[str | None, Security(api_key_header)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    if key and any(secrets.compare_digest(key, k) for k in settings.api_keys):
        return key
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key")


def normalize_msisdn(v: str) -> str:
    """Accept 01xxxxxxxxx, +201xxxxxxxxx, 00201xxxxxxxxx, 201xxxxxxxxx -> 201xxxxxxxxx."""
    d = re.sub(r"[\s\-()]", "", v)
    if d.startswith("+"):
        d = d[1:]
    elif d.startswith("00"):
        d = d[2:]
    if d.startswith("0"):
        d = "20" + d[1:]
    if not re.fullmatch(r"\d{8,15}", d):
        raise ValueError("invalid phone number")
    return d


class SMSIn(BaseModel):
    to: str = Field(..., examples=["01012345678"])
    text: str = Field(..., min_length=1, max_length=1000, examples=["Your code is 1234"])

    @field_validator("to")
    @classmethod
    def _to(cls, v: str) -> str:
        return normalize_msisdn(v)


class BulkIn(BaseModel):
    messages: list[SMSIn] = Field(..., min_length=1, max_length=100)


class SMSOut(BaseModel):
    success: bool
    to: str
    result_status: str | None = None
    sms_status: str | None = None
    sms_id: str | None = None
    description: str | None = None
    provider_http_status: int | None = None


async def _send(request: Request, settings: Settings, msg: SMSIn) -> SMSOut:
    try:
        r = await send_sms(request.app.state.http, settings, msg.to, msg.text)
    except httpx.HTTPError as e:
        log.error("provider error to=%s: %s", msg.to, e)
        return SMSOut(success=False, to=msg.to, description=f"provider unreachable: {e.__class__.__name__}")
    log.info("sms to=%s success=%s status=%s sms_status=%s", msg.to, r.success, r.result_status, r.sms_status)
    if not r.success:
        log.warning("provider response: %s", r.raw[:1000])
    return SMSOut(
        success=r.success,
        to=msg.to,
        result_status=r.result_status,
        sms_status=r.sms_status,
        sms_id=r.sms_id,
        description=r.description,
        provider_http_status=r.http_status,
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/sms/send", response_model=SMSOut, dependencies=[Depends(require_api_key)])
async def send_one(msg: SMSIn, request: Request, settings: Annotated[Settings, Depends(get_settings)]):
    out = await _send(request, settings, msg)
    if not out.success:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, out.model_dump())
    return out


@app.post("/sms/send-bulk", response_model=list[SMSOut], dependencies=[Depends(require_api_key)])
async def send_bulk(body: BulkIn, request: Request, settings: Annotated[Settings, Depends(get_settings)]):
    return [await _send(request, settings, m) for m in body.messages]
