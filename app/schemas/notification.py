"""Schemas Pydantic para notificações (requests/responses)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    message: str
    is_read: bool
    created_at: datetime
