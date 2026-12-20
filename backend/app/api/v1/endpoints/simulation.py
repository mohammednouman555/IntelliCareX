from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.db.models.hospital import Hospital
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.simulation import (
    SimulationConfigurationCreate,
    SimulationConfigurationResponse,
    SimulationConfigurationUpdate,
    SimulationEventResponse,
    SimulationEventActionResponse,
    SimulationEventRequeueRequest,
    SimulationEventSchedule,
    SimulationOverviewResponse,
    SimulationRunCreate,
    SimulationRunResponse,
    SimulationSpeedUpdate,
    SimulationWorkerResponse,
)
from app.services.simulation_scheduler import (
    SimulationScheduler,
    SimulationSchedulerError,
)
from app.services.simulation_service import (
    SimulationService,
    SimulationServiceError,
)

router = APIRouter(prefix="/simulation", tags=["Simulation"])

SIMULATION_VIEW_ROLES = {
    "Admin",
    "HospitalAdmin",
    "Doctor",
    "Nurse",
    "Receptionist",
}
SIMULATION_CONTROL_ROLES = {"Admin", "HospitalAdmin"}
SUPPORTED_EVENT_TYPES = {
    "patient_arrival",
    "emergency_arrival",
    "appointment_booking",
    "appointment_check_in",
    "bed_allocation",
    "admission",
    "discharge",
    "staff_shift_start",
    "staff_shift_end",
}


def get_service(db: Session = Depends(get_db)):
    return SimulationService(db)


def _require_role(user: User, roles: set[str]) -> None:
    if user.role not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access simulation controls.",
        )


def _require_hospital(
    db: Session,
    user: User,
    requested_hospital_id: UUID,
) -> UUID:
    if (
        user.role != "Admin"
        and user.hospital_id != requested_hospital_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found.",
        )
    if db.get(Hospital, requested_hospital_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found.",
        )
    return requested_hospital_id


def _require_configuration_hospital(
    service: SimulationService,
    configuration_id: UUID,
    hospital_id: UUID,
):
    configuration = service.repository.get_configuration(
        configuration_id,
        hospital_id,
        for_update=False,
    )
    if configuration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation configuration not found.",
        )
    return configuration


def _require_run_hospital(
    service: SimulationService,
    run_id: UUID,
    hospital_id: UUID,
):
    try:
        return service.get_run(run_id, hospital_id)
    except SimulationServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "/configurations",
    response_model=SimulationConfigurationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_configuration(
    data: SimulationConfigurationCreate,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, data.hospital_id)
    try:
        return service.create_configuration(
            data.model_copy(update={"hospital_id": hospital_id})
        )
    except SimulationServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/configurations",
    response_model=list[SimulationConfigurationResponse],
)
def list_configurations(
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    return service.list_configurations(hospital_id)


@router.get(
    "/configurations/{configuration_id}",
    response_model=SimulationConfigurationResponse,
)
def get_configuration(
    configuration_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    return _require_configuration_hospital(
        service,
        configuration_id,
        hospital_id,
    )


@router.patch(
    "/configurations/{configuration_id}",
    response_model=SimulationConfigurationResponse,
)
def update_configuration(
    configuration_id: UUID,
    data: SimulationConfigurationUpdate,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    try:
        return service.update_configuration(
            configuration_id,
            hospital_id,
            data,
        )
    except SimulationServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/runs",
    response_model=SimulationRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run(
    data: SimulationRunCreate,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    try:
        return service.create_run(data.configuration_id, hospital_id)
    except SimulationServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/runs", response_model=list[SimulationRunResponse])
def list_runs(
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    return service.list_runs(hospital_id)


@router.get(
    "/runs/{run_id}",
    response_model=SimulationRunResponse,
)
def get_run(
    run_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    return _require_run_hospital(service, run_id, hospital_id)


def _run_control(
    operation: str,
    run_id: UUID,
    hospital_id: UUID,
    db: Session,
    service: SimulationService,
    current_user: User,
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    try:
        return getattr(service, operation)(run_id, hospital_id)
    except SimulationServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/runs/{run_id}/start", response_model=SimulationRunResponse)
def start_run(
    run_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    return _run_control(
        "start", run_id, hospital_id, db, service, current_user
    )


@router.post("/runs/{run_id}/pause", response_model=SimulationRunResponse)
def pause_run(
    run_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    return _run_control(
        "pause", run_id, hospital_id, db, service, current_user
    )


@router.post("/runs/{run_id}/resume", response_model=SimulationRunResponse)
def resume_run(
    run_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    return _run_control(
        "resume", run_id, hospital_id, db, service, current_user
    )


@router.post("/runs/{run_id}/stop", response_model=SimulationRunResponse)
def stop_run(
    run_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    return _run_control(
        "stop", run_id, hospital_id, db, service, current_user
    )


@router.patch(
    "/runs/{run_id}/speed",
    response_model=SimulationRunResponse,
)
def update_speed(
    run_id: UUID,
    data: SimulationSpeedUpdate,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    try:
        return service.update_speed(
            run_id, hospital_id, data.speed_multiplier
        )
    except SimulationServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/runs/{run_id}/events",
    response_model=list[SimulationEventResponse],
)
def list_events(
    run_id: UUID,
    hospital_id: UUID,
    event_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(pending|processing|processed|failed|cancelled)$",
    ),
    event_type: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    _require_run_hospital(service, run_id, hospital_id)
    return service.list_events(
        run_id,
        hospital_id,
        status=event_status,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/runs/{run_id}/failed-events",
    response_model=list[SimulationEventResponse],
)
def list_failed_events(
    run_id: UUID,
    hospital_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    _require_run_hospital(service, run_id, hospital_id)
    return service.list_events(
        run_id,
        hospital_id,
        status="failed",
        limit=limit,
        offset=offset,
    )


@router.get(
    "/runs/{run_id}/events/{event_id}/actions",
    response_model=list[SimulationEventActionResponse],
)
def list_event_actions(
    run_id: UUID,
    event_id: UUID,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    _require_run_hospital(service, run_id, hospital_id)
    return service.list_event_actions(event_id, run_id, hospital_id)


@router.post(
    "/runs/{run_id}/events/{event_id}/requeue",
    response_model=SimulationEventResponse,
)
def requeue_failed_event(
    run_id: UUID,
    event_id: UUID,
    data: SimulationEventRequeueRequest,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    try:
        return service.requeue_event(
            event_id,
            run_id,
            hospital_id,
            current_user.id,
            data.reason,
        )
    except SimulationServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/workers", response_model=list[SimulationWorkerResponse])
def list_workers(
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, {"Admin"})
    return service.list_workers()


@router.post(
    "/runs/{run_id}/events",
    response_model=SimulationEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def schedule_event(
    run_id: UUID,
    data: SimulationEventSchedule,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_CONTROL_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    _require_run_hospital(service, run_id, hospital_id)
    if data.event_type not in SUPPORTED_EVENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail="Unsupported simulation event type.",
        )
    scheduler = SimulationScheduler(db)
    try:
        if data.scheduled_at is not None:
            return scheduler.schedule_at(
                run_id,
                data.event_type,
                data.idempotency_key,
                data.scheduled_at,
                data.payload,
            )
        return scheduler.schedule_after(
            run_id,
            data.event_type,
            data.idempotency_key,
            data.delay_seconds,
            data.payload,
        )
    except SimulationSchedulerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/overview", response_model=SimulationOverviewResponse)
def hospital_overview(
    hospital_id: UUID,
    db: Session = Depends(get_db),
    service: SimulationService = Depends(get_service),
    current_user: User = Depends(get_current_user),
):
    _require_role(current_user, SIMULATION_VIEW_ROLES)
    hospital_id = _require_hospital(db, current_user, hospital_id)
    return service.hospital_overview(hospital_id)
