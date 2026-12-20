
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)


class SimulationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class SimulationWorkloadSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    arrival_interval_minutes: float = Field(default=30, ge=1, le=1440)
    emergency_probability: float = Field(default=0.1, ge=0, le=1)
    appointment_probability: float = Field(default=0.7, ge=0, le=1)
    admission_probability: float = Field(default=0.25, ge=0, le=1)
    appointment_lead_minutes: int = Field(default=30, ge=1, le=10080)
    average_stay_minutes: int = Field(default=240, ge=1, le=10080)
    generation_horizon_minutes: int = Field(default=60, ge=1, le=1440)
    shift_duration_minutes: int = Field(default=480, ge=1, le=1440)
    shift_rest_minutes: int = Field(default=960, ge=0, le=10080)


class SimulationSettings(BaseModel):
    model_config = ConfigDict(extra="allow")

    start_at: datetime | None = None
    random_seed: int | None = Field(default=None, ge=-(2**63), le=2**63 - 1)
    workload: SimulationWorkloadSettings = Field(
        default_factory=SimulationWorkloadSettings
    )

    @field_validator("start_at")
    @classmethod
    def validate_start_at(cls, value):
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Historical start_at must include a timezone.")
        if value > datetime.now(value.tzinfo):
            raise ValueError("Historical start_at cannot be in the future.")
        return value


def validate_simulation_settings(settings: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(settings, dict):
        raise ValueError("Simulation settings must be an object.")
    try:
        SimulationSettings.model_validate(settings)
    except ValidationError as exc:
        raise ValueError(f"Invalid simulation settings: {exc}") from exc
    return settings


class SimulationConfigurationCreate(BaseModel):
    hospital_id: UUID
    name: str = Field(min_length=2, max_length=150)
    speed_multiplier: float = Field(default=1.0, gt=0, le=100)
    duration_minutes: int = Field(default=60, ge=1, le=10080)
    settings: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_name(self):
        if not self.name.strip():
            raise ValueError("Simulation name must not be blank.")
        self.name = self.name.strip()
        validate_simulation_settings(self.settings)
        return self


class SimulationConfigurationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    speed_multiplier: float | None = Field(default=None, gt=0, le=100)
    duration_minutes: int | None = Field(default=None, ge=1, le=10080)
    settings: dict[str, Any] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_name(self):
        if self.name is not None and not self.name.strip():
            raise ValueError("Simulation name must not be blank.")
        if self.name is not None:
            self.name = self.name.strip()
        if not any(
            getattr(self, field) is not None
            for field in self.model_fields_set
        ):
            raise ValueError("At least one configuration field is required.")
        if self.settings is not None:
            validate_simulation_settings(self.settings)
        return self


class SimulationConfigurationResponse(BaseModel):
    id: UUID
    hospital_id: UUID
    name: str
    speed_multiplier: float
    duration_minutes: int
    settings: dict[str, Any]
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulationRunCreate(BaseModel):
    configuration_id: UUID


class SimulationRunResponse(BaseModel):
    id: UUID
    configuration_id: UUID
    hospital_id: UUID
    status: SimulationStatus
    speed_multiplier: float
    duration_minutes: int
    simulated_time: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    events_generated: int = 0
    error_message: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulationSpeedUpdate(BaseModel):
    speed_multiplier: float = Field(gt=0, le=100)


class TimezoneAwareEventPayload(BaseModel):
    @model_validator(mode="after")
    def validate_datetime_fields(self):
        for field_name in type(self).model_fields:
            value = getattr(self, field_name)
            if (
                isinstance(value, datetime)
                and (
                    value.tzinfo is None
                    or value.utcoffset() is None
                )
            ):
                raise ValueError(
                    f"'{field_name}' must include a timezone."
                )
        return self


class PatientArrivalPayload(TimezoneAwareEventPayload):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    patient_code: str | None = Field(default=None, max_length=80)
    department_id: UUID | None = None
    date_of_birth: datetime | None = None
    gender: str | None = Field(default=None, max_length=30)

    @field_validator("full_name", "patient_code")
    @classmethod
    def reject_blank_values(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Value must not be blank.")
        return value


class AppointmentBookingPayload(TimezoneAwareEventPayload):
    patient_id: UUID
    doctor_id: UUID
    department_id: UUID
    appointment_time: datetime
    appointment_type: str = Field(default="Consultation", max_length=80)

    @field_validator("appointment_type")
    @classmethod
    def reject_blank_appointment_type(cls, value):
        if not value.strip():
            raise ValueError("Appointment type must not be blank.")
        return value


class AppointmentCheckInPayload(TimezoneAwareEventPayload):
    appointment_id: UUID


class BedAllocationPayload(TimezoneAwareEventPayload):
    patient_id: UUID
    bed_id: UUID


class AdmissionPayload(TimezoneAwareEventPayload):
    patient_id: UUID
    bed_id: UUID
    admission_time: datetime
    reason: str | None = Field(default=None, max_length=500)


class DischargePayload(TimezoneAwareEventPayload):
    admission_id: UUID
    discharge_time: datetime


class StaffShiftStartPayload(TimezoneAwareEventPayload):
    staff_id: UUID
    shift_start: datetime


class StaffShiftEndPayload(TimezoneAwareEventPayload):
    shift_id: UUID
    shift_end: datetime


SIMULATION_EVENT_PAYLOADS = {
    "patient_arrival": PatientArrivalPayload,
    "emergency_arrival": PatientArrivalPayload,
    "appointment_booking": AppointmentBookingPayload,
    "appointment_check_in": AppointmentCheckInPayload,
    "bed_allocation": BedAllocationPayload,
    "admission": AdmissionPayload,
    "discharge": DischargePayload,
    "staff_shift_start": StaffShiftStartPayload,
    "staff_shift_end": StaffShiftEndPayload,
}


def validate_simulation_event_payload(
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Simulation event payload must be an object.")
    payload_model = SIMULATION_EVENT_PAYLOADS.get(event_type)
    if payload_model is None:
        raise ValueError("Unsupported simulation event type.")
    try:
        payload_model.model_validate(payload)
    except ValidationError as exc:
        raise ValueError(
            f"Invalid payload for simulation event '{event_type}': {exc}"
        ) from exc
    return payload


class SimulationRunActionResponse(BaseModel):
    run_id: UUID
    status: SimulationStatus
    message: str


class SimulationEventSchedule(BaseModel):
    event_type: str = Field(min_length=1, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any] = Field(default_factory=dict)
    scheduled_at: datetime | None = None
    delay_seconds: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_schedule(self):
        if (self.scheduled_at is None) == (self.delay_seconds is None):
            raise ValueError(
                "Provide exactly one of scheduled_at or delay_seconds."
            )
        if not self.event_type.strip():
            raise ValueError("Event type must not be blank.")
        if not self.idempotency_key.strip():
            raise ValueError("Idempotency key must not be blank.")
        validate_simulation_event_payload(self.event_type, self.payload)
        if (
            self.scheduled_at is not None
            and (
                self.scheduled_at.tzinfo is None
                or self.scheduled_at.utcoffset() is None
            )
        ):
            raise ValueError("Scheduled timestamps must include a timezone.")
        return self


class SimulationEventResponse(BaseModel):
    id: UUID
    run_id: UUID
    hospital_id: UUID
    event_type: str
    idempotency_key: str
    payload: dict[str, Any]
    status: str
    attempts: int
    scheduled_at: datetime
    claimed_at: datetime | None
    processed_at: datetime | None
    error_message: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulationEventRequeueRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=1000)

    @field_validator("reason")
    @classmethod
    def reject_blank_reason(cls, value):
        if not value.strip():
            raise ValueError("Requeue reason must not be blank.")
        return value.strip()


class SimulationEventActionResponse(BaseModel):
    id: UUID
    event_id: UUID
    hospital_id: UUID
    action: str
    actor_user_id: UUID | None
    reason: str
    failure_reason: str | None
    previous_attempts: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimulationWorkerResponse(BaseModel):
    worker_id: str
    hostname: str
    process_id: int
    status: str
    health_status: str
    started_at: datetime
    last_heartbeat_at: datetime
    last_successful_event_at: datetime | None
    last_successful_event_id: UUID | None
    current_event_id: UUID | None
    current_processing_started_at: datetime | None
    last_error: str | None


class SimulationOverviewResponse(BaseModel):
    hospital_id: UUID
    configurations: int
    active_runs: int
    paused_runs: int
    completed_runs: int
    stopped_runs: int
    failed_runs: int
    failed_events: int
    patient_arrivals: int
    emergency_arrivals: int
    appointments: int
    admissions: int
    discharges: int
    occupied_simulated_beds: int
    total_beds: int
    active_staff_shifts: int
    runs: list[SimulationRunResponse]
