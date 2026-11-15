"""
Safely rebuild IntelliCareX operational test data.

Default: DRY RUN (rolls back all changes).
Apply only with:
    python reset_test_database.py --apply --confirm-database intellicarex_test

Run from the backend directory. This script refuses to run unless the configured
database name is exactly intellicarex_test.

Preserved: hospitals, departments, beds, staff, users.
Rebuilt: appointments, admissions, patients.
"""
import argparse
from sqlalchemy import func, text

from app.core.config import settings
from app.db.session import SessionLocal
from app.db.models import Admission, Appointment, Bed, Patient
from refresh_demo_data import main as generate_operational_data


EXPECTED_DATABASE = "intellicarex_test"


def main(apply_changes: bool, confirmed_database: str | None = None) -> None:
    configured_name = settings.db_name.strip()
    if configured_name != EXPECTED_DATABASE:
        raise SystemExit(
            f"SAFETY STOP: configured DB is {configured_name!r}; "
            f"this script only permits {EXPECTED_DATABASE!r}."
        )

    if apply_changes and confirmed_database != EXPECTED_DATABASE:
        raise SystemExit(
            "SAFETY STOP: applying requires "
            "--confirm-database intellicarex_test"
        )

    db = SessionLocal()
    try:
        actual_name = db.execute(text("SELECT current_database()")).scalar_one()
        if actual_name != EXPECTED_DATABASE:
            raise RuntimeError(
                f"Connected to {actual_name!r}, not {EXPECTED_DATABASE!r}. "
                "No changes were made."
            )

        before = {
            "patients": db.query(func.count(Patient.id)).scalar() or 0,
            "appointments": db.query(func.count(Appointment.id)).scalar() or 0,
            "admissions": db.query(func.count(Admission.id)).scalar() or 0,
        }
        print(f"Target database: {actual_name}")
        print(f"Existing operational records: {before}")

        # Delete dependent/transactional records only. Reference and login
        # records (hospitals, departments, beds, staff, users) are retained.
        deleted_appointments = db.query(Appointment).delete(
            synchronize_session=False
        )
        deleted_admissions = db.query(Admission).delete(
            synchronize_session=False
        )
        deleted_patients = db.query(Patient).delete(
            synchronize_session=False
        )

        # Clear stale occupancy flags before regenerating current admissions.
        db.query(Bed).update(
            {Bed.status: "Available"},
            synchronize_session=False,
        )
        db.flush()

        print(
            "Records scheduled for replacement: "
            f"appointments={deleted_appointments}, "
            f"admissions={deleted_admissions}, "
            f"patients={deleted_patients}"
        )

        result = generate_operational_data(
            apply_changes=apply_changes,
            db=db,
            commit_transaction=False,
        )

        if not apply_changes:
            # The generator rolls back its dry run; this is an extra safeguard.
            db.rollback()
            print("\nDRY RUN COMPLETE: database remains unchanged.")
            print("Review the planned counts above. No records were deleted.")
            return

        # Validate before commit so any failure rolls back the entire reset.
        # The generator was asked not to commit; this script owns the transaction.
        active = (
            db.query(Admission.patient_id, Admission.bed_id)
            .filter(
                func.lower(func.trim(Admission.status)) == "admitted",
                Admission.discharge_time.is_(None),
            )
            .all()
        )
        patient_ids = [row.patient_id for row in active]
        bed_ids = [row.bed_id for row in active]
        if len(patient_ids) != len(set(patient_ids)):
            raise RuntimeError("Validation failed: duplicate active patient.")
        if len(bed_ids) != len(set(bed_ids)):
            raise RuntimeError("Validation failed: duplicate active bed.")

        occupied_bed_ids = {
            row[0]
            for row in db.query(Admission.bed_id)
            .filter(
                func.lower(func.trim(Admission.status)) == "admitted",
                Admission.discharge_time.is_(None),
            )
            .distinct()
            .all()
        }
        mismatched_beds = (
            db.query(Bed)
            .filter(
                (Bed.id.in_(occupied_bed_ids) & (func.lower(Bed.status) != "occupied"))
                | (~Bed.id.in_(occupied_bed_ids) & (func.lower(Bed.status) != "available"))
            )
            .count()
        ) if occupied_bed_ids else db.query(Bed).filter(
            func.lower(Bed.status) != "available"
        ).count()

        if mismatched_beds:
            raise RuntimeError(
                f"Validation failed: {mismatched_beds} bed status mismatches."
            )

        after = {
            "patients": db.query(func.count(Patient.id)).scalar() or 0,
            "appointments": db.query(func.count(Appointment.id)).scalar() or 0,
            "admissions": db.query(func.count(Admission.id)).scalar() or 0,
        }
        db.commit()
        print("\nRESET AND RESEED COMMITTED.")
        print(f"New operational records: {after}")
        print(f"Generator summary: {result}")
        print("Integrity checks passed: unique active patients, unique active beds, "
              "bed status matches active admissions.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Reset and regenerate IntelliCareX test operational data."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the reset and fresh seed data. Default is dry-run.",
    )
    parser.add_argument(
        "--confirm-database",
        default=None,
        help="Must equal intellicarex_test when --apply is supplied.",
    )
    args = parser.parse_args()
    main(args.apply, args.confirm_database)
