
import argparse
from datetime import timedelta

from sqlalchemy import text

from app.core.config import settings
from app.db.session import SessionLocal
from app.db.models.hospital import Hospital
from app.db.models.department import Department
from app.db.models.bed import Bed
from app.db.models.patient import Patient
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission


EXPECTED_DATABASE = "intellicarex_test"
HOSPITAL_CODE = "ICX-DEV-FORECAST-001"
OFFSET = timedelta(hours=5, minutes=30)


def main(apply_changes=False, confirmation=None):
    if settings.db_name != EXPECTED_DATABASE:
        raise RuntimeError(
            f"Safety stop: expected configured database "
            f"{EXPECTED_DATABASE!r}, got {settings.db_name!r}."
        )

    if apply_changes and confirmation != HOSPITAL_CODE:
        raise RuntimeError(
            "Safety stop: applying changes requires the exact "
            "hospital code confirmation."
        )

    db = SessionLocal()

    try:
        actual_database = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != EXPECTED_DATABASE:
            raise RuntimeError(
                f"Safety stop: connected to {actual_database!r}; "
                f"expected {EXPECTED_DATABASE!r}."
            )

        hospital = (
            db.query(Hospital)
            .filter(Hospital.code == HOSPITAL_CODE)
            .one_or_none()
        )

        if hospital is None:
            raise RuntimeError("Seed hospital not found.")

        patient_query = db.query(Patient).filter(
            Patient.hospital_id == hospital.id
        )

        patient_count = patient_query.count()

        if patient_count != 1296:
            raise RuntimeError(
                f"Expected 1296 seeded patients; found "
                f"{patient_count}. No changes made."
            )

        patient_rows = patient_query.all()

        appointment_rows = (
            db.query(Appointment)
            .join(
                Department,
                Appointment.department_id == Department.id,
            )
            .filter(Department.hospital_id == hospital.id)
            .all()
        )

        admission_rows = (
            db.query(Admission)
            .join(Bed, Admission.bed_id == Bed.id)
            .join(
                Department,
                Bed.department_id == Department.id,
            )
            .filter(Department.hospital_id == hospital.id)
            .all()
        )

        print("Connected database:", actual_database)
        print("Hospital:", hospital.code)
        print("Patients:", len(patient_rows))
        print("Appointments:", len(appointment_rows))
        print("Admissions:", len(admission_rows))
        print("Timestamp offset:", OFFSET)

        if not apply_changes:
            db.rollback()
            print("\nDRY RUN: no database changes committed.")
            print("Use --apply and the exact confirmation code to apply.")
            return

        # Preserve the original timestamp correction logic.
        for patient in patient_rows:
            patient.created_at -= OFFSET

        for appointment in appointment_rows:
            appointment.appointment_time -= OFFSET

        for admission in admission_rows:
            admission.admission_time -= OFFSET

        db.commit()

        print("\nTimestamp correction committed successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Safely correct generated forecasting timestamps."
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply and commit the timestamp correction.",
    )

    parser.add_argument(
        "--confirm-hospital-code",
        help="Required confirmation when using --apply.",
    )

    args = parser.parse_args()

    main(
        apply_changes=args.apply,
        confirmation=args.confirm_hospital_code,
    )
