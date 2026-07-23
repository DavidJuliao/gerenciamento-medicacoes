"""Schemas Pydantic para medicamentos (requests/responses)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MedicationIn(BaseModel):
    nome: str = Field(min_length=1, max_length=200)
    descricao: str = Field(min_length=1)
    laboratorio: str = Field(min_length=1, max_length=200)
    composicao: str = Field(min_length=1)


class MedicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    nome: str
    descricao: str
    laboratorio: str
    composicao: str
    created_at: datetime
    updated_at: datetime


class WriteResponse(BaseModel):
    status: Literal["applied", "pending"]
    medication: MedicationOut | None = None
    ticket_id: UUID | None = None
