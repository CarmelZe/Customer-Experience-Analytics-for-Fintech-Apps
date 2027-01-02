"""Local demonstration API for the deterministic support-ticket router."""

from contextlib import asynccontextmanager
import os
from typing import Literal

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.pool import StaticPool

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .triage import TicketValidationError, triage
from .ml_classifier import advise
from .storage_demo.storage import metadata, save_classification, get_classification


class TicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ticket_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class TriageResponse(BaseModel):
    ticket_id: str
    category: Literal["security", "payment", "account_access", "unclassified"]
    priority: Literal["high", "normal"]
    queue: Literal["human_review", "payments", "account_support"]
    requires_human_review: bool
    reason: str


class ModelAdviceResponse(BaseModel):
    baseline: TriageResponse
    model_category: Literal["security", "payment", "account_access", "unclassified"] | None
    model_score: float | None = Field(ge=0, le=1)
    known_terms: int = Field(ge=0)
    suggested_category: Literal["security", "payment", "account_access", "unclassified"]
    requires_human_review: Literal[True]
    reason: str


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ErrorResponse(BaseModel):
    detail: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Optional persistence in a dedicated local demo database."""
    url = os.getenv("SUPPORT_DATABASE_URL")
    engine = None
    try:
        if url:
            # SQLite memory mode shares one connection across the test/client threads.
            options = {"hide_parameters": True, "pool_pre_ping": True}
            if url in ("sqlite://", "sqlite:///:memory:"):
                options.update(poolclass=StaticPool, connect_args={"check_same_thread": False})
            try:
                engine = create_engine(url, **options)
                metadata.create_all(engine)
            except (SQLAlchemyError, ImportError, ValueError):
                raise RuntimeError("Could not initialize the support demo database.") from None
        app.state.engine = engine
        yield
    finally:
        app.state.engine = None
        if engine is not None:
            engine.dispose()


app = FastAPI(
    lifespan=lifespan,
    title="Support Ticket Triage",
    version="0.1.0",
    description="Synthetic-ticket demo; suggests routing only, never executes financial actions.",
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # The default validation response can echo customer-entered text.
    # Return a fixed message instead; do not log the body or exception.
    return JSONResponse(status_code=422, content={"detail": "Invalid ticket payload."})


@app.get("/health", response_model=HealthResponse)
def health():
    return {"status": "ok"}


@app.post(
    "/tickets/triage",
    response_model=TriageResponse,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid ticket payload."},
        409: {"model": ErrorResponse, "description": "Ticket already stored."},
        503: {"model": ErrorResponse, "description": "Storage unavailable."},
    },
)
def route_ticket(ticket: TicketRequest, request: Request):
    try:
        result = triage(ticket.model_dump()).to_dict()
    except TicketValidationError:
        # The shared validator also rejects whitespace-only strings.
        raise HTTPException(status_code=422, detail="Invalid ticket payload.") from None
    engine = getattr(request.app.state, "engine", None)
    if engine is not None:
        if "\x00" in result["ticket_id"]:
            raise HTTPException(status_code=422, detail="Invalid ticket payload.")
        try:
            save_classification(engine, result)
        except IntegrityError:
            raise HTTPException(status_code=409, detail="Ticket already stored.") from None
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="Storage unavailable.") from None
    return result


@app.post(
    "/tickets/triage/assist",
    response_model=ModelAdviceResponse,
    responses={422: {"model": ErrorResponse, "description": "Invalid ticket payload."}},
)
def assist_ticket(ticket: TicketRequest):
    """Advisory ML classification; never dispatches or stores a ticket."""
    try:
        return advise(ticket.model_dump())
    except TicketValidationError:
        raise HTTPException(status_code=422, detail="Invalid ticket payload.") from None


@app.get(
    "/tickets/classification",
    response_model=TriageResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Ticket not found."},
        503: {"model": ErrorResponse, "description": "Storage unavailable."},
    },
)
def read_classification(request: Request, ticket_id: str = Query(min_length=1, max_length=100)):
    engine = getattr(request.app.state, "engine", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Storage unavailable.")
    if not ticket_id.strip() or "\x00" in ticket_id:
        raise HTTPException(status_code=422, detail="Invalid ticket payload.")
    try:
        result = get_classification(engine, ticket_id.strip())
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Storage unavailable.") from None
    if result is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return result
