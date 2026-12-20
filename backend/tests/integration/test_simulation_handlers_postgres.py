
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models.hospital import Hospital
from app.db.models.admission import Admission
from app.db.models.appointment import Appointment
from app.db.models.patient import Patient
from app.db.models.department import Department
from app.db.models.bed import Bed
from app.db.models.staff import Staff
from app.db.models.simulation import (
    SimulationEventRecord,
)
from app.db.models.simulation_operations import (
    SimulationAdmissionRecord,
    SimulationAppointmentRecord,
    SimulationBedState,
    SimulationPatientRecord,
    SimulationStaffShiftRecord,
)
from app.db.session import engine
from app.schemas.simulation import SimulationConfigurationCreate
from app.services.simulation_service import SimulationService
from app.services.simulation_event_handlers import SimulationEventHandlers
from app.services.simulation_errors import SimulationEventRejected


@pytest.fixture
def db_session():
    connection = engine.connect()
    outer_transaction = connection.begin()

    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != "intellicarex_test":
            pytest.fail(
                "Safety check failed: expected intellicarex_test, "
                f"connected to {database_name!r}."
            )

        yield db

    finally:
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


def create_test_environment(db, capacity=30, settings=None):
    suffix = uuid4().hex[:20]

    hospital = Hospital(
        name=f"Handler Hospital {suffix}",
        code=f"HND-{suffix}",
        city="Hyderabad",
    )
    db.add(hospital)
    db.flush()

    department = Department(
        name=f"Handler Department {suffix}",
        code=f"HND-D-{suffix}",
        capacity=capacity,
        hospital_id=hospital.id,
    )
    db.add(department)
    db.flush()

    bed = Bed(
        bed_code=f"HND-B-{suffix}",
        ward="General Ward",
        bed_type="General",
        status="Available",
        department_id=department.id,
    )

    staff = Staff(
        staff_code=f"HND-S-{suffix}",
        full_name="Simulation Test Doctor",
        role="Doctor",
        specialization="General Medicine",
        department_id=department.id,
        status="Active",
    )

    db.add_all([bed, staff])
    db.flush()

    service = SimulationService(db)

    configuration = service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=str(hospital.id),
            name=f"Handler Configuration {suffix}",
            speed_multiplier=1.0,
            duration_minutes=60,
            settings=settings or {},
        )
    )

    run = service.create_run(
        configuration_id=configuration.id,
        hospital_id=hospital.id,
    )

    run = service.start(run.id, hospital.id)

    return hospital, department, bed, staff, run


def test_generated_workload_stays_simulation_scoped_and_respects_capacity(
    db_session,
):
    settings = {
        "random_seed": 17,
        "workload": {
            "enabled": True,
            "arrival_interval_minutes": 1,
            "generation_horizon_minutes": 15,
            "emergency_probability": 1,
            "appointment_probability": 1,
            "admission_probability": 1,
            "appointment_lead_minutes": 5,
            "average_stay_minutes": 10,
            "shift_duration_minutes": 8,
            "shift_rest_minutes": 16,
        },
    }
    hospital, department, bed, staff, run = create_test_environment(
        db_session, capacity=1, settings=settings
    )

    generated_events = (
        db_session.query(SimulationEventRecord)
        .filter(SimulationEventRecord.run_id == run.id)
        .all()
    )
    arrivals = [
        event
        for event in generated_events
        if event.event_type in ("patient_arrival", "emergency_arrival")
    ]
    assert len(arrivals) == 1
    assert arrivals[0].event_type == "emergency_arrival"
    second_run = SimulationService(db_session).create_run(
        run.configuration_id, hospital.id
    )
    second_run = SimulationService(db_session).start(
        second_run.id, hospital.id
    )
    second_run_arrivals = (
        db_session.query(SimulationEventRecord)
        .filter(
            SimulationEventRecord.run_id == second_run.id,
            SimulationEventRecord.event_type == "emergency_arrival",
        )
        .all()
    )
    assert len(second_run_arrivals) == 1
    assert (
        arrivals[0].payload["_simulation_workload"]
        == second_run_arrivals[0].payload["_simulation_workload"]
    )

    other_hospital, _other_department, _other_bed, _other_staff, other_run = (
        create_test_environment(
            db_session, capacity=1, settings=settings
        )
    )
    other_hospital_arrivals = (
        db_session.query(SimulationEventRecord)
        .filter(SimulationEventRecord.run_id == other_run.id)
        .all()
    )
    assert all(
        event.hospital_id == other_hospital.id
        for event in other_hospital_arrivals
    )
    assert other_hospital.id != hospital.id

    assert db_session.query(SimulationPatientRecord).filter(
        SimulationPatientRecord.run_id == run.id
    ).count() == 0
    assert db_session.query(Patient).filter(
        Patient.hospital_id == hospital.id
    ).count() == 0
    assert db_session.query(Appointment).join(
        Patient, Patient.id == Appointment.patient_id
    ).filter(Patient.hospital_id == hospital.id).count() == 0
    assert db_session.query(Admission).join(
        Patient, Patient.id == Admission.patient_id
    ).filter(Patient.hospital_id == hospital.id).count() == 0
    handlers = SimulationEventHandlers()
    patient = handlers.emergency_arrival(db_session, arrivals[0])
    assert patient.status == "Emergency Waiting"

    generated_events = (
        db_session.query(SimulationEventRecord)
        .filter(SimulationEventRecord.run_id == run.id)
        .order_by(
            SimulationEventRecord.scheduled_at,
            SimulationEventRecord.created_at,
        )
        .all()
    )
    assert any(
        event.event_type == "staff_shift_start"
        for event in generated_events
    )
    for event_type in (
        "staff_shift_start",
        "appointment_booking",
        "bed_allocation",
        "admission",
    ):
        event = next(
            event
            for event in generated_events
            if event.event_type == event_type
        )
        getattr(handlers, event_type)(db_session, event)

    admission = (
        db_session.query(SimulationAdmissionRecord)
        .filter(SimulationAdmissionRecord.run_id == run.id)
        .one()
    )
    appointment = (
        db_session.query(SimulationAppointmentRecord)
        .filter(SimulationAppointmentRecord.run_id == run.id)
        .one()
    )
    assert patient.status == "Admitted"
    assert appointment.status == "Scheduled"
    assert bed.status == "Available"
    shift_end_event = (
        db_session.query(SimulationEventRecord)
        .filter(
            SimulationEventRecord.run_id == run.id,
            SimulationEventRecord.event_type == "staff_shift_end",
        )
        .one()
    )

    check_in = (
        db_session.query(SimulationEventRecord)
        .filter(
            SimulationEventRecord.run_id == run.id,
            SimulationEventRecord.event_type == "appointment_check_in",
        )
        .one()
    )
    discharge = (
        db_session.query(SimulationEventRecord)
        .filter(
            SimulationEventRecord.run_id == run.id,
            SimulationEventRecord.event_type == "discharge",
        )
        .one()
    )
    run.simulated_time = discharge.scheduled_at + timedelta(minutes=1)
    handlers.appointment_check_in(db_session, check_in)
    handlers.discharge(db_session, discharge)
    shift = (
        db_session.query(SimulationStaffShiftRecord)
        .filter(SimulationStaffShiftRecord.run_id == run.id)
        .one()
    )
    handlers.staff_shift_end(db_session, shift_end_event)

    assert appointment.status == "Checked In"
    assert admission.status == "Discharged"
    assert patient.status == "Discharged"
    assert shift.status == "Completed"
    assert db_session.query(SimulationEventRecord).filter(
        SimulationEventRecord.run_id == run.id,
        SimulationEventRecord.event_type == "staff_shift_start",
    ).count() == 2
    assert db_session.query(Patient).filter(
        Patient.hospital_id == hospital.id
    ).count() == 0
    assert db_session.query(Appointment).join(
        Patient, Patient.id == Appointment.patient_id
    ).filter(Patient.hospital_id == hospital.id).count() == 0
    assert db_session.query(Admission).join(
        Patient, Patient.id == Admission.patient_id
    ).filter(Patient.hospital_id == hospital.id).count() == 0
    db_session.refresh(bed)
    assert bed.status == "Available"


def create_event(db, run, event_type, payload):
    event = SimulationEventRecord(
        run_id=run.id,
        hospital_id=run.hospital_id,
        event_type=event_type,
        idempotency_key=f"{event_type}-{uuid4().hex}",
        payload=payload,
        scheduled_at=run.simulated_time,
    )

    db.add(event)
    db.flush()

    return event


def test_patient_bed_admission_and_discharge_workflow(db_session):
    hospital, department, bed, staff, run = (
        create_test_environment(db_session)
    )

    handlers = SimulationEventHandlers()

    # 1. Patient arrival
    arrival_event = create_event(
        db_session,
        run,
        "patient_arrival",
        {
            "full_name": "Test Simulation Patient",
            "patient_code": f"SIM-{uuid4().hex[:12]}",
            "department_id": str(department.id),
        },
    )

    patient = handlers.patient_arrival(
        db_session,
        arrival_event,
    )

    assert patient.id is not None
    assert patient.run_id == run.id
    assert patient.hospital_id == hospital.id
    assert patient.status == "Waiting"

    # 2. Bed allocation
    allocation_event = create_event(
        db_session,
        run,
        "bed_allocation",
        {
            "patient_id": str(patient.id),
            "bed_id": str(bed.id),
        },
    )

    bed_state = handlers.bed_allocation(
        db_session,
        allocation_event,
    )

    assert bed_state.status == "Reserved"
    assert bed_state.patient_id == patient.id

    # 3. Admission
    admission_time = datetime.now(timezone.utc)

    admission_event = create_event(
        db_session,
        run,
        "admission",
        {
            "patient_id": str(patient.id),
            "bed_id": str(bed.id),
            "admission_time": admission_time.isoformat(),
            "reason": "Integration test admission",
        },
    )

    admission = handlers.admission(
        db_session,
        admission_event,
    )

    assert admission.status == "Admitted"
    assert admission.patient_id == patient.id
    assert admission.bed_id == bed.id

    db_session.refresh(bed_state)
    assert bed_state.status == "Occupied"

    second_patient_event = create_event(
        db_session,
        run,
        "patient_arrival",
        {
            "patient_code": f"SIM-{uuid4().hex[:12]}",
            "department_id": str(department.id),
        },
    )
    second_patient = handlers.patient_arrival(
        db_session, second_patient_event
    )
    conflict_event = create_event(
        db_session,
        run,
        "bed_allocation",
        {
            "patient_id": str(second_patient.id),
            "bed_id": str(bed.id),
        },
    )
    with pytest.raises(SimulationEventRejected, match="not available"):
        handlers.bed_allocation(db_session, conflict_event)

    # 4. Discharge
    discharge_event = create_event(
        db_session,
        run,
        "discharge",
        {
            "admission_id": str(admission.id),
            "discharge_time": (
                admission_time + timedelta(hours=4)
            ).isoformat(),
        },
    )

    discharged = handlers.discharge(
        db_session,
        discharge_event,
    )

    assert discharged.status == "Discharged"
    assert discharged.discharge_time is not None

    db_session.refresh(bed_state)
    assert bed_state.status == "Available"
    assert bed_state.patient_id is None

    # 5. Verify physical hospital bed was never modified.
    db_session.refresh(bed)

    assert bed.status == "Available"

    # 6. Verify simulation records exist.
    assert db_session.query(SimulationPatientRecord).filter(
        SimulationPatientRecord.run_id == run.id
    ).count() == 2

    assert db_session.query(SimulationAdmissionRecord).filter(
        SimulationAdmissionRecord.run_id == run.id
    ).count() == 1

    assert db_session.query(SimulationBedState).filter(
        SimulationBedState.run_id == run.id
    ).count() == 1


def test_appointment_and_staff_shift_workflows(db_session):
    hospital, department, bed, staff, run = (
        create_test_environment(db_session)
    )

    handlers = SimulationEventHandlers()

    # Create a simulated patient.
    arrival_event = create_event(
        db_session,
        run,
        "patient_arrival",
        {
            "full_name": "Appointment Test Patient",
            "patient_code": f"SIM-{uuid4().hex[:12]}",
            "department_id": str(department.id),
        },
    )

    patient = handlers.patient_arrival(
        db_session,
        arrival_event,
    )

    # 1. Appointment booking.
    appointment_time = datetime.now(timezone.utc)

    booking_event = create_event(
        db_session,
        run,
        "appointment_booking",
        {
            "patient_id": str(patient.id),
            "doctor_id": str(staff.id),
            "department_id": str(department.id),
            "appointment_time": appointment_time.isoformat(),
            "appointment_type": "Consultation",
        },
    )

    appointment = handlers.appointment_booking(
        db_session,
        booking_event,
    )

    assert appointment.status == "Scheduled"
    assert appointment.patient_id == patient.id
    assert appointment.doctor_id == staff.id

    # 2. Appointment check-in.
    checkin_event = create_event(
        db_session,
        run,
        "appointment_check_in",
        {
            "appointment_id": str(appointment.id),
        },
    )

    checked_in = handlers.appointment_check_in(
        db_session,
        checkin_event,
    )

    assert checked_in.status == "Checked In"

    # 3. Staff shift start.
    shift_start = datetime.now(timezone.utc)

    shift_start_event = create_event(
        db_session,
        run,
        "staff_shift_start",
        {
            "staff_id": str(staff.id),
            "shift_start": shift_start.isoformat(),
        },
    )

    shift = handlers.staff_shift_start(
        db_session,
        shift_start_event,
    )

    assert shift.status == "On Duty"
    assert shift.staff_id == staff.id
    assert shift.shift_end is None

    # 4. Staff shift end.
    shift_end_event = create_event(
        db_session,
        run,
        "staff_shift_end",
        {
            "shift_id": str(shift.id),
            "shift_end": (
                shift_start + timedelta(hours=8)
            ).isoformat(),
        },
    )

    completed_shift = handlers.staff_shift_end(
        db_session,
        shift_end_event,
    )

    assert completed_shift.status == "Completed"
    assert completed_shift.shift_end is not None

    # 5. Verify operational staff and appointment records
    # were not changed.
    db_session.refresh(staff)

    assert staff.status == "Active"

    # 6. Verify simulation records.
    assert db_session.query(SimulationAppointmentRecord).filter(
        SimulationAppointmentRecord.run_id == run.id
    ).count() == 1

    assert db_session.query(SimulationStaffShiftRecord).filter(
        SimulationStaffShiftRecord.run_id == run.id
    ).count() == 1
