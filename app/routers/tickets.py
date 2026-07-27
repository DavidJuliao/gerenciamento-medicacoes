"""Rotas de chamados de aprovação."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import (
    get_current_user,
    get_ticket_service,
    require_admin,
)
from app.domain import User
from app.schemas.ticket import RejectRequest, TicketOut
from app.services.ticket_service import TicketService

router = APIRouter(prefix="/tickets", tags=["tickets"])

ServiceDep = Annotated[TicketService, Depends(get_ticket_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


@router.get("", response_model=list[TicketOut])
async def list_tickets(service: ServiceDep, actor: CurrentUser) -> list[TicketOut]:
    tickets = await service.list_for(actor)
    return [TicketOut.model_validate(t) for t in tickets]


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(
    ticket_id: UUID, service: ServiceDep, actor: CurrentUser
) -> TicketOut:
    ticket = await service.get_for(ticket_id, actor)
    return TicketOut.model_validate(ticket)


@router.post("/{ticket_id}/approve", response_model=TicketOut)
async def approve_ticket(
    ticket_id: UUID, service: ServiceDep, admin: AdminUser
) -> TicketOut:
    ticket = await service.approve(ticket_id, admin)
    return TicketOut.model_validate(ticket)


@router.post("/{ticket_id}/reject", response_model=TicketOut)
async def reject_ticket(
    ticket_id: UUID, body: RejectRequest, service: ServiceDep, admin: AdminUser
) -> TicketOut:
    ticket = await service.reject(ticket_id, admin, body.reason)
    return TicketOut.model_validate(ticket)
