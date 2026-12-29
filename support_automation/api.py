"""Local demonstration API for the deterministic support-ticket router."""

from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .triage import TicketValidationError, triage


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


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ErrorResponse(BaseModel):
    detail: str


app = FastAPI(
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
    responses={422: {"model": ErrorResponse, "description": "Invalid ticket payload."}},
)
def route_ticket(ticket: TicketRequest):
    try:
        return triage(ticket.model_dump()).to_dict()
    except TicketValidationError:
        # The shared validator also rejects whitespace-only strings.
        raise HTTPException(status_code=422, detail="Invalid ticket payload.") from None
