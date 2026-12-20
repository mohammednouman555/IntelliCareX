from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from app.core.exceptions import AppException
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentUpdate,
)
from app.services.appointment_service import (
    ACTIVE_APPOINTMENT_STATUSES,
    ALLOWED_APPOINTMENT_STATUSES,
    APPOINTMENT_STATUS_TRANSITIONS,
    NO_SHOW_GRACE_PERIOD,
    ensure_no_appointment_conflict,
    get_appointment,
    validate_appointment_status_transition,
)
import app.services.appointment_service as appointment_service

def make_appointment_data(**overrides):
    data = {
        "patient_id": uuid4(),
        "doctor_id": uuid4(),
        "department_id": uuid4(),
        "appointment_time": datetime.now(timezone.utc),
    }
    data.update(overrides)
    return data
# ---------------------------------------------------------
# Duration schema validation
# ---------------------------------------------------------
def test_appointment_duration_defaults_to_30_minutes():
    appointment = AppointmentCreate(**make_appointment_data())
    assert appointment.duration_minutes == 30
@pytest.mark.parametrize("duration", [5, 10, 30, 60, 120, 240])
def test_appointment_accepts_valid_durations(duration):
    appointment = AppointmentCreate(
        **make_appointment_data(duration_minutes=duration)
    )
    assert appointment.duration_minutes == duration
@pytest.mark.parametrize("duration", [0, 1, 4, 245, 300])
def test_appointment_rejects_duration_outside_allowed_range(duration):
    with pytest.raises(ValidationError):
        AppointmentCreate(
            **make_appointment_data(duration_minutes=duration)
        )
@pytest.mark.parametrize("duration", [6, 11, 29, 31, 239])
def test_appointment_rejects_duration_not_multiple_of_five(duration):
    with pytest.raises(ValidationError):
        AppointmentCreate(
            **make_appointment_data(duration_minutes=duration)
        )
def test_appointment_update_accepts_optional_valid_duration():
    update = AppointmentUpdate(duration_minutes=45)
    assert update.duration_minutes == 45
def test_appointment_update_allows_duration_to_remain_unchanged():
    update = AppointmentUpdate(notes="Updated notes")
    assert update.duration_minutes is None
def test_appointment_update_rejects_invalid_duration():
    with pytest.raises(ValidationError):
        AppointmentUpdate(duration_minutes=7)
# ---------------------------------------------------------
# Appointment conflict query construction
# ---------------------------------------------------------
def test_conflict_check_builds_expected_query_and_locks_resources():
    executed_locks = []
    captured_queries = []
    def capture_lock(statement, params=None):
        executed_locks.append(params["lock_key"])
    def capture_query(statement):
        captured_queries.append(statement)
        return None
    db = SimpleNamespace(
        execute=capture_lock,
        scalar=capture_query,
    )
    patient_id = uuid4()
    doctor_id = uuid4()
    appointment_id = uuid4()
    ensure_no_appointment_conflict(
        db=db,
        patient_id=patient_id,
        doctor_id=doctor_id,
        appointment_time=datetime.now(timezone.utc),
        duration_minutes=30,
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
        exclude_appointment_id=appointment_id,
    )
    assert len(executed_locks) == 2
    assert executed_locks == sorted(executed_locks)
    assert len(captured_queries) == 1
    sql = str(
        captured_queries[0].compile(
            dialect=postgresql.dialect()
        )
    )
    assert "appointments.status IN" in sql
    assert "appointments.appointment_time" in sql
    assert "make_interval" in sql
    assert "appointments.doctor_id" in sql
    assert "appointments.patient_id" in sql
    assert "appointments.id !=" in sql
def test_conflict_check_raises_when_conflicting_appointment_exists():
    conflicting_appointment = SimpleNamespace(
        doctor_id=uuid4(),
        patient_id=uuid4(),
    )
    db = SimpleNamespace(
        execute=lambda *args, **kwargs: None,
        scalar=lambda statement: conflicting_appointment,
    )
    with pytest.raises(AppException) as exc_info:
        ensure_no_appointment_conflict(
            db=db,
            patient_id=uuid4(),
            doctor_id=uuid4(),
            appointment_time=datetime.now(timezone.utc),
            duration_minutes=30,
            current_user=SimpleNamespace(
                role="Admin",
                hospital_id=None,
            ),
        )
    assert exc_info.value.status_code == 409
def test_active_appointment_statuses_are_explicit():
    assert ACTIVE_APPOINTMENT_STATUSES == (
        "Scheduled",
        "Confirmed",
        "In Progress",
    )
# ---------------------------------------------------------
# Appointment row-lock query
# ---------------------------------------------------------
def test_get_appointment_uses_row_lock_when_requested():
    appointment = SimpleNamespace(id=uuid4())
    captured_queries = []
    def capture_query(statement):
        captured_queries.append(statement)
        return appointment
    db = SimpleNamespace(scalar=capture_query)
    result = get_appointment(
        db,
        appointment.id,
        SimpleNamespace(role="Admin", hospital_id=None),
        for_update=True,
    )
    assert result is appointment
    assert len(captured_queries) == 1
    statement = captured_queries[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE OF appointments" in sql
    assert statement.get_execution_options()["populate_existing"] is True
def test_get_appointment_does_not_lock_when_not_requested():
    appointment = SimpleNamespace(id=uuid4())
    captured_queries = []
    def capture_query(statement):
        captured_queries.append(statement)
        return appointment
    db = SimpleNamespace(scalar=capture_query)
    result = get_appointment(
        db,
        appointment.id,
        SimpleNamespace(role="Admin", hospital_id=None),
    )
    assert result is appointment
    assert len(captured_queries) == 1
    sql = str(
        captured_queries[0].compile(
            dialect=postgresql.dialect()
        )
    )
    assert "FOR UPDATE" not in sql
def test_get_appointment_raises_when_record_does_not_exist():
    db = SimpleNamespace(scalar=lambda statement: None)
    with pytest.raises(AppException) as exc_info:
        get_appointment(
            db,
            uuid4(),
            SimpleNamespace(role="Admin", hospital_id=None),
        )
    assert exc_info.value.status_code == 404


# ---------------------------------------------------------
# Additional appointment scheduling rule tests
# ---------------------------------------------------------

@pytest.mark.parametrize(
    "conflict_type",
    ["doctor", "patient"],
)
def test_conflict_check_detects_doctor_and_patient_conflicts(
    conflict_type,
):
    patient_id = uuid4()
    doctor_id = uuid4()

    if conflict_type == "doctor":
        # Same doctor, different patient.
        conflicting_appointment = SimpleNamespace(
            doctor_id=doctor_id,
            patient_id=uuid4(),
        )
    else:
        # Same patient, different doctor.
        conflicting_appointment = SimpleNamespace(
            doctor_id=uuid4(),
            patient_id=patient_id,
        )

    db = SimpleNamespace(
        execute=lambda *args, **kwargs: None,
        scalar=lambda statement: conflicting_appointment,
    )

    with pytest.raises(AppException) as exc_info:
        ensure_no_appointment_conflict(
            db=db,
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_time=datetime.now(timezone.utc),
            duration_minutes=30,
            current_user=SimpleNamespace(
                role="Admin",
                hospital_id=None,
            ),
        )

    assert exc_info.value.status_code == 409


def test_conflict_query_only_includes_blocking_statuses():
    captured_queries = []

    db = SimpleNamespace(
        execute=lambda *args, **kwargs: None,
        scalar=lambda statement: (
            captured_queries.append(statement) or None
        ),
    )

    ensure_no_appointment_conflict(
        db=db,
        patient_id=uuid4(),
        doctor_id=uuid4(),
        appointment_time=datetime.now(timezone.utc),
        duration_minutes=30,
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
    )

    compiled = captured_queries[0].compile(
        dialect=postgresql.dialect()
    )

    assert list(ACTIVE_APPOINTMENT_STATUSES) in compiled.params.values()
    assert "Completed" not in ACTIVE_APPOINTMENT_STATUSES
    assert "Cancelled" not in ACTIVE_APPOINTMENT_STATUSES
    assert "No Show" not in ACTIVE_APPOINTMENT_STATUSES


def test_conflict_check_excludes_current_appointment_during_update():
    captured_queries = []
    appointment_id = uuid4()

    db = SimpleNamespace(
        execute=lambda *args, **kwargs: None,
        scalar=lambda statement: (
            captured_queries.append(statement) or None
        ),
    )

    ensure_no_appointment_conflict(
        db=db,
        patient_id=uuid4(),
        doctor_id=uuid4(),
        appointment_time=datetime.now(timezone.utc),
        duration_minutes=30,
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
        exclude_appointment_id=appointment_id,
    )

    assert len(captured_queries) == 1

    sql = str(
        captured_queries[0].compile(
            dialect=postgresql.dialect()
        )
    )

    assert "appointments.id !=" in sql


def test_rescheduling_locks_old_and_new_patient_and_doctor():
    executed_locks = []

    old_patient_id = uuid4()
    new_patient_id = uuid4()
    old_doctor_id = uuid4()
    new_doctor_id = uuid4()

    db = SimpleNamespace(
        execute=lambda statement, params=None: (
            executed_locks.append(params["lock_key"])
        ),
        scalar=lambda statement: None,
    )

    ensure_no_appointment_conflict(
        db=db,
        patient_id=new_patient_id,
        doctor_id=new_doctor_id,
        appointment_time=datetime.now(timezone.utc),
        duration_minutes=30,
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
        exclude_appointment_id=uuid4(),
        additional_patient_ids={old_patient_id},
        additional_doctor_ids={old_doctor_id},
    )

    expected_locks = sorted([
        f"appointment:patient:{old_patient_id}",
        f"appointment:patient:{new_patient_id}",
        f"appointment:doctor:{old_doctor_id}",
        f"appointment:doctor:{new_doctor_id}",
    ])

    assert executed_locks == expected_locks

# ---------------------------------------------------------
# Appointment lifecycle validation
# ---------------------------------------------------------

def test_appointment_allowed_statuses_are_correct():
    assert ALLOWED_APPOINTMENT_STATUSES == {
        "Scheduled",
        "Confirmed",
        "In Progress",
        "Completed",
        "Cancelled",
        "No Show",
    }


def test_appointment_active_statuses_remain_unchanged():
    assert ACTIVE_APPOINTMENT_STATUSES == (
        "Scheduled",
        "Confirmed",
        "In Progress",
    )


def test_appointment_transition_rules_are_correct():
    assert APPOINTMENT_STATUS_TRANSITIONS == {
        "Scheduled": {"Confirmed", "Cancelled", "No Show"},
        "Confirmed": {"In Progress", "Cancelled", "No Show"},
        "In Progress": {"Completed"},
        "Completed": set(),
        "Cancelled": set(),
        "No Show": set(),
    }


@pytest.mark.parametrize(
    ("current_status", "new_status"),
    [
        ("Scheduled", "Confirmed"),
        ("Scheduled", "Cancelled"),
        ("Confirmed", "In Progress"),
        ("Confirmed", "Cancelled"),
        ("In Progress", "Completed"),
    ],
)
def test_appointment_accepts_valid_status_transitions(
    current_status,
    new_status,
):
    appointment_time = datetime.now(timezone.utc)

    validate_appointment_status_transition(
        current_status=current_status,
        new_status=new_status,
        appointment_time=appointment_time,
    )


@pytest.mark.parametrize(
    ("current_status", "new_status"),
    [
        ("Scheduled", "Completed"),
        ("Scheduled", "In Progress"),
        ("Confirmed", "Scheduled"),
        ("Confirmed", "Completed"),
        ("In Progress", "Cancelled"),
        ("Completed", "Scheduled"),
        ("Cancelled", "Confirmed"),
        ("No Show", "Scheduled"),
    ],
)
def test_appointment_rejects_invalid_status_transitions(
    current_status,
    new_status,
):
    appointment_time = datetime.now(timezone.utc)

    with pytest.raises(AppException):
        validate_appointment_status_transition(
            current_status=current_status,
            new_status=new_status,
            appointment_time=appointment_time,
        )


def test_appointment_allows_unchanged_status():
    appointment_time = datetime.now(timezone.utc)

    validate_appointment_status_transition(
        current_status="Confirmed",
        new_status="Confirmed",
        appointment_time=appointment_time,
    )


def test_appointment_rejects_unknown_status():
    with pytest.raises(AppException):
        validate_appointment_status_transition(
            current_status="Scheduled",
            new_status="Invalid Status",
            appointment_time=datetime.now(timezone.utc),
        )


def test_no_show_grace_period_is_15_minutes():
    assert NO_SHOW_GRACE_PERIOD == timedelta(minutes=15)


@pytest.mark.parametrize(
    "current_status",
    ["Scheduled", "Confirmed"],
)
def test_appointment_rejects_no_show_before_grace_period(
    current_status,
):
    appointment_time = (
        datetime.now(timezone.utc) - timedelta(minutes=14)
    )

    with pytest.raises(AppException):
        validate_appointment_status_transition(
            current_status=current_status,
            new_status="No Show",
            appointment_time=appointment_time,
        )


@pytest.mark.parametrize(
    "current_status",
    ["Scheduled", "Confirmed"],
)
def test_appointment_accepts_no_show_after_grace_period(
    current_status,
):
    appointment_time = (
        datetime.now(timezone.utc) - timedelta(minutes=16)
    )

    validate_appointment_status_transition(
        current_status=current_status,
        new_status="No Show",
        appointment_time=appointment_time,
    )


# ---------------------------------------------------------
# Appointment lifecycle schema validation
# ---------------------------------------------------------

def test_new_appointment_defaults_to_scheduled_status():
    appointment = AppointmentCreate(**make_appointment_data())

    assert appointment.status == "Scheduled"


@pytest.mark.parametrize(
    "status",
    [
        "Confirmed",
        "In Progress",
        "Completed",
        "Cancelled",
        "No Show",
    ],
)
def test_new_appointment_rejects_non_scheduled_initial_status(status):
    with pytest.raises(ValidationError):
        AppointmentCreate(
            **make_appointment_data(status=status)
        )


@pytest.mark.parametrize(
    "status",
    [
        "Scheduled",
        "Confirmed",
        "In Progress",
        "Completed",
        "Cancelled",
        "No Show",
    ],
)
def test_appointment_update_accepts_allowed_statuses(status):
    update = AppointmentUpdate(status=status)

    assert update.status == status


def test_appointment_update_rejects_unknown_status():
    with pytest.raises(ValidationError):
        AppointmentUpdate(status="Invalid Status")


def test_update_appointment_rejects_invalid_lifecycle_transition(
    monkeypatch,
):
    appointment_id = uuid4()
    appointment = SimpleNamespace(
        id=appointment_id,
        status="Completed",
        appointment_time=datetime.now(timezone.utc),
        department_id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        duration_minutes=30,
    )

    committed = []

    db = SimpleNamespace(
        commit=lambda: committed.append(True),
        rollback=lambda: None,
        refresh=lambda obj: None,
    )

    current_user = SimpleNamespace(
        role="Admin",
        hospital_id=None,
    )

    monkeypatch.setattr(
        appointment_service,
        "get_appointment",
        lambda *args, **kwargs: appointment,
    )
    monkeypatch.setattr(
        appointment_service,
        "get_accessible_department",
        lambda *args, **kwargs: SimpleNamespace(
            hospital_id=uuid4()
        ),
    )

    with pytest.raises(AppException):
        appointment_service.update_appointment(
            db=db,
            appointment_id=appointment_id,
            data=AppointmentUpdate(status="Scheduled"),
            current_user=current_user,
        )

    assert appointment.status == "Completed"
    assert committed == []


def test_update_appointment_commits_valid_lifecycle_transition(
    monkeypatch,
):
    appointment_id = uuid4()
    hospital_id = uuid4()

    appointment = SimpleNamespace(
        id=appointment_id,
        status="Confirmed",
        appointment_time=datetime.now(timezone.utc),
        department_id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        duration_minutes=30,
    )

    committed = []

    db = SimpleNamespace(
        commit=lambda: committed.append(True),
        rollback=lambda: None,
        refresh=lambda obj: None,
    )

    current_user = SimpleNamespace(
        role="Admin",
        hospital_id=None,
    )

    monkeypatch.setattr(
        appointment_service,
        "get_appointment",
        lambda *args, **kwargs: appointment,
    )
    monkeypatch.setattr(
        appointment_service,
        "get_accessible_department",
        lambda *args, **kwargs: SimpleNamespace(
            hospital_id=hospital_id
        ),
    )
    monkeypatch.setattr(
        appointment_service,
        "validate_references",
        lambda *args, **kwargs: SimpleNamespace(
            hospital_id=hospital_id
        ),
    )
    monkeypatch.setattr(
        appointment_service,
        "require_same_hospital",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        appointment_service,
        "ensure_no_appointment_conflict",
        lambda *args, **kwargs: None,
    )

    result = appointment_service.update_appointment(
        db=db,
        appointment_id=appointment_id,
        data=AppointmentUpdate(status="In Progress"),
        current_user=current_user,
    )

    assert result.status == "In Progress"
    assert committed == [True]
@pytest.mark.parametrize(
    "field",
    [
        "patient_id",
        "doctor_id",
        "department_id",
        "appointment_time",
        "duration_minutes",
        "appointment_type",
        "status",
    ],
)

def test_appointment_update_rejects_null_required_fields(field):
    with pytest.raises(ValidationError):
        AppointmentUpdate(**{field: None})


def test_appointment_update_allows_null_notes():
    update = AppointmentUpdate(notes=None)

    assert update.notes is None


def test_list_appointments_applies_valid_status_filter(monkeypatch):
    appointments = [SimpleNamespace(status="Confirmed")]
    captured_queries = []

    monkeypatch.setattr(
        appointment_service,
        "apply_hospital_scope",
        lambda query, *args: query,
    )

    def capture_scalars(query):
        captured_queries.append(query)
        return SimpleNamespace(all=lambda: appointments)

    db = SimpleNamespace(scalars=capture_scalars)

    result = appointment_service.list_appointments(
        db=db,
        status="Confirmed",
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
    )

    assert result == appointments
    assert len(captured_queries) == 1

    sql = str(
        captured_queries[0].compile(
            dialect=postgresql.dialect()
        )
    )

    assert "appointments.status =" in sql


def test_list_appointments_rejects_invalid_status_filter():
    db = SimpleNamespace(
        scalars=lambda query: pytest.fail(
            "Database should not be queried for an invalid status."
        )
    )

    with pytest.raises(AppException) as exc_info:
        appointment_service.list_appointments(
            db=db,
            status="Invalid Status",
            current_user=SimpleNamespace(
                role="Admin",
                hospital_id=None,
            ),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "INVALID_APPOINTMENT_STATUS"


def test_list_appointments_allows_empty_status_filter(monkeypatch):
    appointments = [SimpleNamespace(status="Scheduled")]
    captured_queries = []

    monkeypatch.setattr(
        appointment_service,
        "apply_hospital_scope",
        lambda query, *args: query,
    )

    def capture_scalars(query):
        captured_queries.append(query)
        return SimpleNamespace(all=lambda: appointments)

    db = SimpleNamespace(scalars=capture_scalars)

    result = appointment_service.list_appointments(
        db=db,
        status="",
        current_user=SimpleNamespace(
            role="Admin",
            hospital_id=None,
        ),
    )

    assert result == appointments
    assert len(captured_queries) == 1

    sql = str(
        captured_queries[0].compile(
            dialect=postgresql.dialect()
        )
    )

    assert "appointments.status =" not in sql



# ---------------------------------------------------------
# Doctor appointment assignment permissions
# ---------------------------------------------------------

def test_doctor_cannot_create_appointment_for_another_doctor(
    monkeypatch,
):
    own_staff_id = uuid4()
    other_staff_id = uuid4()
    validation_called = []

    current_user = SimpleNamespace(
        role="Doctor",
        hospital_id=uuid4(),
        staff_id=own_staff_id,
    )

    db = SimpleNamespace(
        add=lambda obj: None,
        commit=lambda: pytest.fail("Commit must not occur"),
    )

    monkeypatch.setattr(
        appointment_service,
        "get_authorized_doctor_staff_id",
        lambda *args: own_staff_id,
    )
    monkeypatch.setattr(
        appointment_service,
        "validate_references",
        lambda *args: validation_called.append(True),
    )

    data = AppointmentCreate(
        **make_appointment_data(doctor_id=other_staff_id)
    )

    with pytest.raises(AppException) as exc_info:
        appointment_service.create_appointment(
            db=db,
            data=data,
            current_user=current_user,
        )

    assert exc_info.value.status_code == 403
    assert (
        exc_info.value.code
        == "DOCTOR_APPOINTMENT_ASSIGNMENT_FORBIDDEN"
    )
    assert validation_called == []


def test_doctor_can_create_appointment_for_self(
    monkeypatch,
):
    own_staff_id = uuid4()

    current_user = SimpleNamespace(
        role="Doctor",
        hospital_id=uuid4(),
        staff_id=own_staff_id,
    )

    committed = []

    db = SimpleNamespace(
        add=lambda obj: None,
        commit=lambda: committed.append(True),
        rollback=lambda: None,
        refresh=lambda obj: None,
    )

    monkeypatch.setattr(
        appointment_service,
        "get_authorized_doctor_staff_id",
        lambda *args: own_staff_id,
    )
    monkeypatch.setattr(
        appointment_service,
        "validate_references",
        lambda *args: None,
    )
    monkeypatch.setattr(
        appointment_service,
        "ensure_no_appointment_conflict",
        lambda **kwargs: None,
    )

    data = AppointmentCreate(
        **make_appointment_data(doctor_id=own_staff_id)
    )

    result = appointment_service.create_appointment(
        db=db,
        data=data,
        current_user=current_user,
    )

    assert result.doctor_id == own_staff_id
    assert committed == [True]


def test_doctor_cannot_reassign_appointment_to_another_doctor(
    monkeypatch,
):
    appointment_id = uuid4()
    own_staff_id = uuid4()
    other_staff_id = uuid4()
    hospital_id = uuid4()

    appointment = SimpleNamespace(
        id=appointment_id,
        status="Scheduled",
        appointment_time=datetime.now(timezone.utc),
        department_id=uuid4(),
        patient_id=uuid4(),
        doctor_id=own_staff_id,
        duration_minutes=30,
    )

    current_user = SimpleNamespace(
        role="Doctor",
        hospital_id=hospital_id,
        staff_id=own_staff_id,
    )

    committed = []

    db = SimpleNamespace(
        commit=lambda: committed.append(True),
    )

    monkeypatch.setattr(
        appointment_service,
        "get_appointment",
        lambda *args, **kwargs: appointment,
    )
    monkeypatch.setattr(
        appointment_service,
        "get_accessible_department",
        lambda *args, **kwargs: SimpleNamespace(
            hospital_id=hospital_id
        ),
    )
    monkeypatch.setattr(
        appointment_service,
        "get_authorized_doctor_staff_id",
        lambda *args: own_staff_id,
    )
    monkeypatch.setattr(
        appointment_service,
        "validate_references",
        lambda *args: pytest.fail(
            "Reference validation must not occur"
        ),
    )

    with pytest.raises(AppException) as exc_info:
        appointment_service.update_appointment(
            db=db,
            appointment_id=appointment_id,
            data=AppointmentUpdate(
                doctor_id=other_staff_id
            ),
            current_user=current_user,
        )

    assert exc_info.value.status_code == 403
    assert (
        exc_info.value.code
        == "DOCTOR_APPOINTMENT_ASSIGNMENT_FORBIDDEN"
    )
    assert appointment.doctor_id == own_staff_id
    assert committed == []


def test_doctor_can_update_own_appointment_without_reassignment(
    monkeypatch,
):
    appointment_id = uuid4()
    own_staff_id = uuid4()
    hospital_id = uuid4()

    appointment = SimpleNamespace(
        id=appointment_id,
        status="Confirmed",
        appointment_time=datetime.now(timezone.utc),
        department_id=uuid4(),
        patient_id=uuid4(),
        doctor_id=own_staff_id,
        duration_minutes=30,
        notes=None,
    )

    current_user = SimpleNamespace(
        role="Doctor",
        hospital_id=hospital_id,
        staff_id=own_staff_id,
    )

    committed = []

    db = SimpleNamespace(
        commit=lambda: committed.append(True),
        rollback=lambda: None,
        refresh=lambda obj: None,
    )

    monkeypatch.setattr(
        appointment_service,
        "get_appointment",
        lambda *args, **kwargs: appointment,
    )
    monkeypatch.setattr(
        appointment_service,
        "get_accessible_department",
        lambda *args, **kwargs: SimpleNamespace(
            hospital_id=hospital_id
        ),
    )
    monkeypatch.setattr(
        appointment_service,
        "get_authorized_doctor_staff_id",
        lambda *args: own_staff_id,
    )
    monkeypatch.setattr(
        appointment_service,
        "validate_references",
        lambda *args: SimpleNamespace(
            hospital_id=hospital_id
        ),
    )
    monkeypatch.setattr(
        appointment_service,
        "require_same_hospital",
        lambda *args: None,
    )
    monkeypatch.setattr(
        appointment_service,
        "ensure_no_appointment_conflict",
        lambda **kwargs: None,
    )

    result = appointment_service.update_appointment(
        db=db,
        appointment_id=appointment_id,
        data=AppointmentUpdate(notes="Updated by assigned doctor"),
        current_user=current_user,
    )

    assert result.doctor_id == own_staff_id
    assert result.notes == "Updated by assigned doctor"
    assert committed == [True]
