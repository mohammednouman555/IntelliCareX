
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models.simulation import SimulationRun
from app.db.models.simulation_operations import (
    SimulationAdmissionRecord,
    SimulationAppointmentRecord,
    SimulationBedState,
    SimulationPatientRecord,
    SimulationStaffShiftRecord,
)
from app.services.simulation_errors import SimulationEventRejected
from app.services.simulation_event_queue import enqueue_simulation_event


def _uuid(value, field_name: str) -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid or missing '{field_name}'.") from exc


def _datetime(value, field_name: str) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, str):
        try:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid '{field_name}' datetime.") from exc
    else:
        raise ValueError(f"'{field_name}' must be an ISO datetime string.")

    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError(f"'{field_name}' must include a timezone.")

    return result.astimezone(timezone.utc)


def _payload(event) -> dict:
    value = event.payload or {}
    if not isinstance(value, dict):
        raise ValueError("Simulation event payload must be an object.")
    return value


def _context(db: Session, event):
    run = db.get(SimulationRun, event.run_id)

    if run is None:
        raise ValueError("Simulation run does not exist.")

    hospital_id = run.hospital_id
    if hospital_id is None:
        raise ValueError("Simulation run has no hospital assigned.")

    return run, hospital_id


def _exists(db: Session, query: str, **params) -> bool:
    return db.execute(text(query), params).scalar_one_or_none() is not None


def _validate_department(db: Session, department_id: UUID, hospital_id: UUID):
    valid = _exists(
        db,
        """
        SELECT 1
        FROM departments
        WHERE id = :department_id
          AND hospital_id = :hospital_id
        """,
        department_id=department_id,
        hospital_id=hospital_id,
    )
    if not valid:
        raise ValueError("Department does not belong to this hospital.")


def _validate_bed(db: Session, bed_id: UUID, hospital_id: UUID):
    valid = _exists(
        db,
        """
        SELECT 1
        FROM beds b
        JOIN departments d ON d.id = b.department_id
        WHERE b.id = :bed_id
          AND d.hospital_id = :hospital_id
        """,
        bed_id=bed_id,
        hospital_id=hospital_id,
    )
    if not valid:
        raise ValueError("Bed does not belong to this hospital.")


def _validate_staff(db: Session, staff_id: UUID, hospital_id: UUID):
    valid = _exists(
        db,
        """
        SELECT 1
        FROM staff s
        JOIN departments d ON d.id = s.department_id
        WHERE s.id = :staff_id
          AND d.hospital_id = :hospital_id
        """,
        staff_id=staff_id,
        hospital_id=hospital_id,
    )
    if not valid:
        raise ValueError("Staff member does not belong to this hospital.")


def _get_patient(
    db: Session,
    patient_id: UUID,
    run_id: UUID,
    hospital_id: UUID,
):
    patient = db.get(SimulationPatientRecord, patient_id)

    if (
        patient is None
        or patient.run_id != run_id
        or patient.hospital_id != hospital_id
    ):
        raise ValueError("Simulated patient does not belong to this run.")

    return patient


def _validate_admission_capacity(db, run_id: UUID, patient):
    if patient.department_id is None:
        return
    capacity = db.execute(
        text(
            "SELECT capacity FROM departments WHERE id = :department_id"
        ),
        {"department_id": patient.department_id},
    ).scalar_one()
    active_admissions = db.execute(
        text(
            """
            SELECT count(*)
            FROM simulation_admissions admission
            JOIN simulation_patients admitted_patient
              ON admitted_patient.id = admission.patient_id
            WHERE admission.run_id = :run_id
              AND admitted_patient.department_id = :department_id
              AND admission.status = 'Admitted'
            """
        ),
        {
            "run_id": run_id,
            "department_id": patient.department_id,
        },
    ).scalar_one()
    if active_admissions >= capacity:
        raise SimulationEventRejected(
            "Department admission capacity has been reached."
        )


def _get_bed_state(
    db: Session,
    run_id: UUID,
    hospital_id: UUID,
    bed_id: UUID,
):
    return (
        db.query(SimulationBedState)
        .filter(
            SimulationBedState.run_id == run_id,
            SimulationBedState.hospital_id == hospital_id,
            SimulationBedState.bed_id == bed_id,
        )
        .with_for_update()
        .one_or_none()
    )


def _set_bed_state(
    db: Session,
    run_id: UUID,
    hospital_id: UUID,
    bed_id: UUID,
    status: str,
    patient_id: UUID | None,
):
    state = _get_bed_state(
        db,
        run_id,
        hospital_id,
        bed_id,
    )

    if state is None:
        state = SimulationBedState(
            run_id=run_id,
            hospital_id=hospital_id,
            bed_id=bed_id,
            status=status,
            patient_id=patient_id,
        )
        db.add(state)
    else:
        state.status = status
        state.patient_id = patient_id

    db.flush()
    return state


class SimulationEventHandlers:
    """Handlers for isolated, run-scoped hospital simulation events."""

    def patient_arrival(self, db: Session, event):
        return self._create_patient(db, event, emergency=False)

    def emergency_arrival(self, db: Session, event):
        return self._create_patient(db, event, emergency=True)

    def _create_patient(self, db: Session, event, emergency: bool):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        department_id = payload.get("department_id")
        if department_id:
            department_id = _uuid(department_id, "department_id")
            _validate_department(db, department_id, hospital_id)
            capacity = db.execute(
                text(
                    "SELECT capacity FROM departments WHERE id = :department_id"
                ),
                {"department_id": department_id},
            ).scalar_one()
            active_patients = (
                db.query(SimulationPatientRecord)
                .filter(
                    SimulationPatientRecord.run_id == run.id,
                    SimulationPatientRecord.department_id == department_id,
                    SimulationPatientRecord.status != "Discharged",
                )
                .count()
            )
            if active_patients >= capacity:
                raise SimulationEventRejected(
                    "Department patient capacity has been reached."
                )

        patient_name = payload.get("full_name", "Simulated Patient")
        if not isinstance(patient_name, str) or not patient_name.strip():
            raise ValueError("Patient full_name must be a non-empty string.")

        patient = SimulationPatientRecord(
            run_id=run.id,
            hospital_id=hospital_id,
            department_id=department_id,
            source_event_id=event.id,
            patient_code=payload.get(
                "patient_code",
                f"SIM-{str(run.id)[:8]}-{str(event.id)[:8]}",
            ),
            full_name=patient_name.strip(),
            date_of_birth=(
                _datetime(payload["date_of_birth"], "date_of_birth")
                if payload.get("date_of_birth")
                else None
            ),
            gender=payload.get("gender"),
            status="Emergency Waiting" if emergency else "Waiting",
        )

        db.add(patient)
        db.flush()
        self._schedule_workload_followups(
            db, run, event, patient, payload, department_id, emergency
        )
        return patient

    def _schedule_workload_followups(
        self,
        db,
        run,
        event,
        patient,
        payload,
        department_id,
        emergency,
    ):
        workload = payload.get("_simulation_workload")
        if workload is None:
            return
        if not isinstance(workload, dict):
            raise ValueError("Invalid generated workload metadata.")

        event_time = _datetime(event.scheduled_at, "scheduled_at")
        if workload.get("appointment") and department_id is not None:
            doctor_id = db.execute(
                text(
                    """
                    SELECT s.id
                    FROM staff s
                    WHERE s.department_id = :department_id
                      AND s.status = 'Active'
                      AND lower(s.role) IN ('doctor', 'physician')
                    ORDER BY s.id
                    LIMIT 1
                    """
                ),
                {"department_id": department_id},
            ).scalar_one_or_none()
            if doctor_id is not None:
                appointment_time = event_time + timedelta(
                    minutes=int(
                        workload.get("appointment_lead_minutes", 30)
                    )
                )
                enqueue_simulation_event(
                    db,
                    run,
                    "appointment_booking",
                    f"workload:{event.id}:appointment",
                    event_time,
                    {
                        "patient_id": str(patient.id),
                        "doctor_id": str(doctor_id),
                        "department_id": str(department_id),
                        "appointment_time": appointment_time.isoformat(),
                        "_simulation_workload": {"check_in": True},
                    },
                )

        if not workload.get("admission") or department_id is None:
            return

        available_bed_id = db.execute(
            text(
                """
                SELECT b.id
                FROM beds b
                JOIN departments d ON d.id = b.department_id
                LEFT JOIN simulation_bed_states state
                  ON state.bed_id = b.id
                 AND state.run_id = :run_id
                WHERE d.id = :department_id
                  AND d.hospital_id = :hospital_id
                  AND b.status = 'Available'
                  AND (state.id IS NULL OR state.status = 'Available')
                ORDER BY b.id
                LIMIT 1
                """
            ),
            {
                "run_id": run.id,
                "department_id": department_id,
                "hospital_id": run.hospital_id,
            },
        ).scalar_one_or_none()
        if available_bed_id is None:
            return

        capacity = db.execute(
            text(
                "SELECT capacity FROM departments WHERE id = :department_id"
            ),
            {"department_id": department_id},
        ).scalar_one()
        active_admissions = db.execute(
            text(
                """
                SELECT count(*)
                FROM simulation_admissions admission
                JOIN simulation_patients patient
                  ON patient.id = admission.patient_id
                WHERE admission.run_id = :run_id
                  AND patient.department_id = :department_id
                  AND admission.status = 'Admitted'
                """
            ),
            {"run_id": run.id, "department_id": department_id},
        ).scalar_one()
        if active_admissions >= capacity:
            return

        bed_payload = {
            "patient_id": str(patient.id),
            "bed_id": str(available_bed_id),
        }
        enqueue_simulation_event(
            db,
            run,
            "bed_allocation",
            f"workload:{event.id}:bed",
            event_time,
            bed_payload,
        )
        enqueue_simulation_event(
            db,
            run,
            "admission",
            f"workload:{event.id}:admission",
            event_time,
            {
                **bed_payload,
                "admission_time": event_time.isoformat(),
                "reason": (
                    "Emergency admission" if emergency
                    else "Generated hospital workload"
                ),
                "_simulation_workload": workload,
            },
        )

    def appointment_booking(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        patient_id = _uuid(payload.get("patient_id"), "patient_id")
        doctor_id = _uuid(payload.get("doctor_id"), "doctor_id")
        department_id = _uuid(payload.get("department_id"), "department_id")

        _get_patient(db, patient_id, run.id, hospital_id)
        _validate_staff(db, doctor_id, hospital_id)
        _validate_department(db, department_id, hospital_id)

        appointment = SimulationAppointmentRecord(
            run_id=run.id,
            hospital_id=hospital_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            department_id=department_id,
            source_event_id=event.id,
            appointment_time=_datetime(
                payload.get("appointment_time"), "appointment_time"
            ),
            appointment_type=payload.get(
                "appointment_type", "Consultation"
            ),
            status="Scheduled",
        )

        db.add(appointment)
        db.flush()
        workload = payload.get("_simulation_workload")
        if workload is not None:
            if not isinstance(workload, dict):
                raise ValueError("Invalid generated workload metadata.")
            if workload.get("check_in"):
                enqueue_simulation_event(
                    db,
                    run,
                    "appointment_check_in",
                    f"workload:{event.id}:check-in",
                    appointment.appointment_time,
                    {"appointment_id": str(appointment.id)},
                )
        return appointment

    def appointment_check_in(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        appointment_id = _uuid(
            payload.get("appointment_id"), "appointment_id"
        )

        appointment = (
            db.query(SimulationAppointmentRecord)
            .filter(
                SimulationAppointmentRecord.id == appointment_id,
                SimulationAppointmentRecord.run_id == run.id,
                SimulationAppointmentRecord.hospital_id == hospital_id,
            )
            .with_for_update()
            .one_or_none()
        )

        if appointment is None:
            raise ValueError("Appointment not found in this simulation run.")

        if appointment.status != "Scheduled":
            raise ValueError("Only scheduled appointments can be checked in.")

        appointment.status = "Checked In"
        db.flush()
        return appointment

    def bed_allocation(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        bed_id = _uuid(payload.get("bed_id"), "bed_id")
        patient_id = _uuid(payload.get("patient_id"), "patient_id")

        patient = _get_patient(db, patient_id, run.id, hospital_id)
        _validate_bed(db, bed_id, hospital_id)
        _validate_admission_capacity(db, run.id, patient)

        state = _get_bed_state(db, run.id, hospital_id, bed_id)
        if state is None:
            physical_status = _physical_bed_status(
                db,
                bed_id,
                hospital_id,
            )

            if physical_status != "Available":
                raise SimulationEventRejected(
                    "The physical bed is not available in the hospital baseline."
                )
        if state is not None and state.status != "Available":
            raise SimulationEventRejected(
                "Bed is not available in this simulation run."
            )

        return _set_bed_state(
            db,
            run.id,
            hospital_id,
            bed_id,
            "Reserved",
            patient_id,
        )

    def admission(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        patient_id = _uuid(payload.get("patient_id"), "patient_id")
        bed_id = _uuid(payload.get("bed_id"), "bed_id")

        patient = _get_patient(db, patient_id, run.id, hospital_id)
        _validate_bed(db, bed_id, hospital_id)

        state = _get_bed_state(
            db,
            run.id,
            hospital_id,
            bed_id,
        )

        if state is None:
            physical_status = _physical_bed_status(
                db,
                bed_id,
                hospital_id,
            )

            if physical_status != "Available":
                raise SimulationEventRejected(
                    "The physical bed is not available in the hospital baseline."
                )

        elif state.status == "Occupied":
            raise SimulationEventRejected(
                "Cannot admit patient: simulated bed is occupied."
            )

        elif state.status == "Reserved":
            if state.patient_id != patient_id:
                raise SimulationEventRejected(
                    "This bed is reserved for another simulated patient."
                )

        elif state.status != "Available":
            raise SimulationEventRejected(
                "This simulated bed cannot be allocated."
            )

        _validate_admission_capacity(db, run.id, patient)

        admission_time = _datetime(
            payload.get("admission_time"), "admission_time"
        )
        admission = SimulationAdmissionRecord(
            run_id=run.id,
            hospital_id=hospital_id,
            patient_id=patient_id,
            bed_id=bed_id,
            source_event_id=event.id,
            admission_time=admission_time,
            status="Admitted",
            reason=payload.get("reason"),
        )

        db.add(admission)
        _set_bed_state(
            db,
            run.id,
            hospital_id,
            bed_id,
            "Occupied",
            patient_id,
        )
        patient.status = "Admitted"
        db.flush()
        workload = payload.get("_simulation_workload")
        if workload is not None:
            if not isinstance(workload, dict):
                raise ValueError("Invalid generated workload metadata.")
            discharge_time = admission_time + timedelta(
                minutes=int(workload.get("average_stay_minutes", 240))
            )
            enqueue_simulation_event(
                db,
                run,
                "discharge",
                f"workload:{event.id}:discharge",
                discharge_time,
                {
                    "admission_id": str(admission.id),
                    "discharge_time": discharge_time.isoformat(),
                },
            )
        return admission

    def discharge(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        admission_id = _uuid(
            payload.get("admission_id"), "admission_id"
        )

        admission = (
            db.query(SimulationAdmissionRecord)
            .filter(
                SimulationAdmissionRecord.id == admission_id,
                SimulationAdmissionRecord.run_id == run.id,
                SimulationAdmissionRecord.hospital_id == hospital_id,
            )
            .with_for_update()
            .one_or_none()
        )

        if admission is None:
            raise ValueError("Admission not found in this simulation run.")

        if admission.status != "Admitted":
            raise ValueError("Only active simulated admissions can be discharged.")

        discharge_time = _datetime(
            payload.get("discharge_time"), "discharge_time"
        )
        if discharge_time < admission.admission_time:
            raise ValueError("Discharge time cannot precede admission time.")

        admission.status = "Discharged"
        admission.discharge_time = discharge_time
        patient = _get_patient(
            db, admission.patient_id, run.id, hospital_id
        )
        patient.status = "Discharged"

        _set_bed_state(
            db, run.id, hospital_id, admission.bed_id, "Available",None,
        )

        db.flush()
        return admission

    def staff_shift_start(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        staff_id = _uuid(payload.get("staff_id"), "staff_id")
        _validate_staff(db, staff_id, hospital_id)

        shift_start = _datetime(
            payload.get("shift_start"), "shift_start"
        )

        active_shift = (
            db.query(SimulationStaffShiftRecord)
            .filter(
                SimulationStaffShiftRecord.run_id == run.id,
                SimulationStaffShiftRecord.staff_id == staff_id,
                SimulationStaffShiftRecord.status == "On Duty",
                SimulationStaffShiftRecord.shift_end.is_(None),
            )
            .with_for_update()
            .first()
        )

        if active_shift is not None:
            raise ValueError("Staff member already has an active simulated shift.")

        shift = SimulationStaffShiftRecord(
            run_id=run.id,
            hospital_id=hospital_id,
            staff_id=staff_id,
            source_event_id=event.id,
            shift_start=shift_start,
            status="On Duty",
        )

        db.add(shift)
        db.flush()
        workload = payload.get("_simulation_workload")
        if workload is not None:
            if not isinstance(workload, dict):
                raise ValueError("Invalid generated workload metadata.")
            duration = int(workload.get("shift_duration_minutes", 480))
            rest = int(workload.get("shift_rest_minutes", 960))
            shift_end = shift_start + timedelta(minutes=duration)
            enqueue_simulation_event(
                db,
                run,
                "staff_shift_end",
                f"workload:{event.id}:end",
                shift_end,
                {
                    "shift_id": str(shift.id),
                    "shift_end": shift_end.isoformat(),
                    "_simulation_workload": {
                        "shift_duration_minutes": duration,
                        "shift_rest_minutes": rest,
                    },
                },
            )
        return shift

    def staff_shift_end(self, db: Session, event):
        payload = _payload(event)
        run, hospital_id = _context(db, event)

        shift_id = _uuid(payload.get("shift_id"), "shift_id")

        shift = (
            db.query(SimulationStaffShiftRecord)
            .filter(
                SimulationStaffShiftRecord.id == shift_id,
                SimulationStaffShiftRecord.run_id == run.id,
                SimulationStaffShiftRecord.hospital_id == hospital_id,
            )
            .with_for_update()
            .one_or_none()
        )

        if shift is None:
            raise ValueError("Staff shift not found in this simulation run.")

        if shift.status != "On Duty" or shift.shift_end is not None:
            raise ValueError("This simulated staff shift is already closed.")

        shift_end = _datetime(payload.get("shift_end"), "shift_end")
        if shift_end < shift.shift_start:
            raise ValueError("Shift end cannot precede shift start.")

        shift.shift_end = shift_end
        shift.status = "Completed"

        db.flush()
        workload = payload.get("_simulation_workload")
        if workload is not None:
            if not isinstance(workload, dict):
                raise ValueError("Invalid generated workload metadata.")
            rest = int(workload.get("shift_rest_minutes", 960))
            next_start = shift_end + timedelta(minutes=rest)
            enqueue_simulation_event(
                db,
                run,
                "staff_shift_start",
                f"workload:{event.id}:next",
                next_start,
                {
                    "staff_id": str(shift.staff_id),
                    "shift_start": next_start.isoformat(),
                    "_simulation_workload": workload,
                },
            )
        return shift


def register_simulation_handlers(worker):
    """Register all supported event handlers on a SimulationWorker."""
    handlers = SimulationEventHandlers()

    worker.register_handler("patient_arrival", handlers.patient_arrival)
    worker.register_handler("emergency_arrival", handlers.emergency_arrival)
    worker.register_handler("appointment_booking", handlers.appointment_booking)
    worker.register_handler("appointment_check_in", handlers.appointment_check_in)
    worker.register_handler("bed_allocation", handlers.bed_allocation)
    worker.register_handler("admission", handlers.admission)
    worker.register_handler("discharge", handlers.discharge)
    worker.register_handler("staff_shift_start", handlers.staff_shift_start)
    worker.register_handler("staff_shift_end", handlers.staff_shift_end)

    return handlers


def _physical_bed_status(db: Session, bed_id: UUID, hospital_id: UUID):
    return db.execute(
        text(
            """
            SELECT b.status
            FROM beds b
            JOIN departments d ON d.id = b.department_id
            WHERE b.id = :bed_id
              AND d.hospital_id = :hospital_id
            """
        ),
        {"bed_id": bed_id, "hospital_id": hospital_id},
    ).scalar_one_or_none()