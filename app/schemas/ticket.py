"""Schemas Pydantic para tickets (requests/responses)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain import TicketAction, TicketStatus


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: TicketAction
    medication_id: str | None
    payload: dict[str, object]
    status: TicketStatus
    requested_by: UUID
    reviewed_by: UUID | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1)
