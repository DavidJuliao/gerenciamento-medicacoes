"""Rotas de medicamentos."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_current_user, get_medication_service
from app.domain import MedicationData, User
from app.schemas.medication import MedicationIn, MedicationOut, WriteResponse
from app.services.medication_service import MedicationService, WriteOutcome

router = APIRouter(prefix="/medications", tags=["medications"])

ServiceDep = Annotated[MedicationService, Depends(get_medication_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def _write_response(outcome: WriteOutcome, response: Response) -> WriteResponse:
    if outcome.ticket_id is not None:
        response.status_code = status.HTTP_202_ACCEPTED
        return WriteResponse(status="pending", ticket_id=outcome.ticket_id)
    medication = (
        MedicationOut.model_validate(outcome.applied) if outcome.applied else None
    )
    return WriteResponse(status="applied", medication=medication)


@router.get("", response_model=list[MedicationOut])
async def list_medications(
    service: ServiceDep,
    _: CurrentUser,
    query: Annotated[str | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[MedicationOut]:
    meds = await service.search(query, offset, limit)
    return [MedicationOut.model_validate(m) for m in meds]


@router.get("/{medication_id}", response_model=MedicationOut)
async def get_medication(
    medication_id: str, service: ServiceDep, _: CurrentUser
) -> MedicationOut:
    med = await service.get(medication_id)
    return MedicationOut.model_validate(med)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=WriteResponse)
async def create_medication(
    body: MedicationIn, service: ServiceDep, actor: CurrentUser, response: Response
) -> WriteResponse:
    outcome = await service.create(MedicationData(**body.model_dump()), actor)
    return _write_response(outcome, response)


@router.put("/{medication_id}", response_model=WriteResponse)
async def update_medication(
    medication_id: str,
    body: MedicationIn,
    service: ServiceDep,
    actor: CurrentUser,
    response: Response,
) -> WriteResponse:
    outcome = await service.update(
        medication_id, MedicationData(**body.model_dump()), actor
    )
    return _write_response(outcome, response)


@router.delete("/{medication_id}", response_model=WriteResponse)
async def delete_medication(
    medication_id: str, service: ServiceDep, actor: CurrentUser, response: Response
) -> WriteResponse:
    outcome = await service.delete(medication_id, actor)
    return _write_response(outcome, response)
