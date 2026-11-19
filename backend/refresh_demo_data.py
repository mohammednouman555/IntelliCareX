
"""Safely extend IntelliCareX demonstration data through the current date.

Default mode is DRY RUN. Use --apply to commit the new records.
Existing records, hospitals, departments, beds and staff are preserved.
"""

import argparse
import random
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, text

from app.db.session import SessionLocal
from app.db.models.hospital import Hospital
from app.db.models.department import Department
from app.db.models.bed import Bed
from app.db.models.staff import Staff
from app.db.models.patient import Patient
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission


LOCAL_TZ = ZoneInfo("Asia/Kolkata")
WINDOW_DAYS = 100

FIRST_NAMES = [
    "Aarav", "Aisha", "Arjun", "Diya", "Ibrahim", "Kavya",
    "Mohammed", "Neha", "Rahul", "Sara", "Zoya", "Aditya",
    "Ananya", "Farhan", "Priya", "Rehan", "Sana", "Vikram",
]

LAST_NAMES = [
    "Khan", "Reddy", "Sharma", "Patel", "Rao", "Ahmed",
    "Singh", "Verma", "Ali", "Das", "Gupta", "Naidu",
]


def department_key(name):
    return name.removesuffix(" - ICX Dev").strip()


def random_name(rng):
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def random_birth_date(event_day, rng):
    age = rng.randint(1, 90)
    return event_day - timedelta(
        days=age * 365 + rng.randint(0, 364)
    )


def random_event_time(event_day, rng, now):
    if event_day == now.date():
        latest_hour = min(21, now.hour)
        if latest_hour < 7:
            return None
    else:
        latest_hour = 21

    hour = rng.randint(7, latest_hour)
    minutes = [0, 15, 30, 45]

    if event_day == now.date() and hour == now.hour:
        minutes = [m for m in minutes if m <= now.minute]

    if not minutes:
        return None

    return datetime.combine(
        event_day,
        time(hour, rng.choice(minutes)),
        tzinfo=LOCAL_TZ,
    )


def next_missing_date(last_day, window_start):
    if last_day is None:
        return window_start
    return max(last_day + timedelta(days=1), window_start)


def main(apply_changes=False, db=None, commit_transaction=True):
    """Generate missing operational records using a caller-owned or local session.

    When a session is supplied, this function never closes it. The caller owns
    transaction completion. The standalone CLI retains its own session.
    """
    owns_session = db is None
    if owns_session:
        db = SessionLocal()

    now = datetime.now(LOCAL_TZ)
    today = now.date()
    window_start = today - timedelta(days=WINDOW_DAYS - 1)

    totals = {
        "patients": 0,
        "appointments": 0,
        "admissions": 0,
    }

    try:
        if apply_changes:
            actual_database = db.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != "intellicarex_test":
                raise RuntimeError(
                    f"SAFETY STOP: connected to {actual_database!r}; "
                    "refresh apply is permitted only on 'intellicarex_test'."
                )

        hospitals = (
            db.query(Hospital)
            .join(Department, Department.hospital_id == Hospital.id)
            .distinct()
            .order_by(Hospital.name)
            .all()
        )

        if not hospitals:
            raise RuntimeError(
                "No hospital with assigned departments was found."
            )

        for hospital_index, hospital in enumerate(hospitals, start=1):
            departments = (
                db.query(Department)
                .filter(Department.hospital_id == hospital.id)
                .order_by(Department.name)
                .all()
            )

            # Refuse to extend a dataset that already contains overlapping
            # active assignments. This avoids compounding known data corruption.
            active_rows = (
                db.query(Admission.patient_id, Admission.bed_id)
                .join(Patient, Admission.patient_id == Patient.id)
                .filter(
                    Patient.hospital_id == hospital.id,
                    func.lower(func.trim(Admission.status)) == "admitted",
                    Admission.discharge_time.is_(None),
                )
                .all()
            )
            active_patient_ids = [row.patient_id for row in active_rows]
            active_bed_ids = [row.bed_id for row in active_rows]
            if len(active_patient_ids) != len(set(active_patient_ids)):
                raise RuntimeError(
                    f"Hospital {hospital.name!r} already has patients with "
                    "multiple active admissions. No data was committed. "
                    "Repair/reseed this development dataset before refreshing."
                )
            if len(active_bed_ids) != len(set(active_bed_ids)):
                raise RuntimeError(
                    f"Hospital {hospital.name!r} already has beds assigned "
                    "to multiple active admissions. No data was committed. "
                    "Repair/reseed this development dataset before refreshing."
                )
            active_patient_ids = set(active_patient_ids)
            active_bed_ids = set(active_bed_ids)
            used_patient_ids = {
                row[0]
                for row in (
                    db.query(Admission.patient_id)
                    .join(Patient, Admission.patient_id == Patient.id)
                    .filter(Patient.hospital_id == hospital.id)
                    .all()
                )
            }
            bed_release_at = {
                row[0]: row[1]
                for row in (
                    db.query(
                        Admission.bed_id,
                        func.max(Admission.discharge_time),
                    )
                    .join(Patient, Admission.patient_id == Patient.id)
                    .filter(
                        Patient.hospital_id == hospital.id,
                        Admission.discharge_time.is_not(None),
                    )
                    .group_by(Admission.bed_id)
                    .all()
                )
            }

            department_data = {}

            for department in departments:
                key = department_key(department.name)

                doctors = (
                    db.query(Staff)
                    .filter(
                        Staff.department_id == department.id,
                        Staff.status == "Active",
                    )
                    .all()
                )
                doctors = [
                    s for s in doctors
                    if "doctor" in s.role.casefold()
                    or "physician" in s.role.casefold()
                ]

                beds = (
                    db.query(Bed)
                    .filter(Bed.department_id == department.id)
                    .all()
                )

                department_data[key] = {
                    "department": department,
                    "doctors": doctors,
                    "beds": beds,
                }
                for bed in beds:
                    bed.status = (
                        "Occupied" if bed.id in active_bed_ids else "Available"
                    )

            # Patients: append only dates after the latest registration.
            last_patient_day = (
                db.query(func.max(func.date(Patient.created_at)))
                .filter(Patient.hospital_id == hospital.id)
                .scalar()
            )

            patient_start = next_missing_date(
                last_patient_day, window_start
            )

            new_patients = []

            for day_offset in range((today - patient_start).days + 1):
                event_day = patient_start + timedelta(days=day_offset)
                rng = random.Random(
                    int(event_day.strftime("%Y%m%d")) + hospital_index
                )

                weekend_factor = (
                    0.78 if event_day.weekday() >= 5 else 1.0
                )
                trend_factor = 1.0 + 0.0025 * (
                    (event_day - window_start).days
                )

                daily_count = max(
                    3,
                    round(
                        rng.randint(8, 15)
                        * weekend_factor
                        * trend_factor
                    ),
                )

                keys = list(department_data)
                weights = [1] * len(keys)

                for sequence in range(1, daily_count + 1):
                    key = rng.choices(keys, weights=weights, k=1)[0]
                    event_time = random_event_time(
                        event_day, rng, now
                    )

                    if event_time is None:
                        continue

                    department = department_data[key]["department"]

                    code = (
                        f"ICXR{event_day:%y%m%d}"
                        f"{hospital_index:02d}{sequence:03d}"
                    )

                    patient = Patient(
                        patient_code=code,
                        full_name=random_name(rng),
                        date_of_birth=random_birth_date(event_day, rng),
                        gender=rng.choice(["Male", "Female"]),
                        department=key,
                        status="Registered",
                        hospital_id=hospital.id,
                        created_at=event_time,
                    )

                    db.add(patient)
                    new_patients.append(patient)
                    totals["patients"] += 1

            db.flush()

            # Build department-specific patient pools.
            patients_by_department = {}

            for key in department_data:
                patients_by_department[key] = (
                    db.query(Patient)
                    .filter(
                        Patient.hospital_id == hospital.id,
                        Patient.department == key,
                    )
                    .all()
                )

            # Appointments: independently extend appointment history.
            last_appointment_day = (
                db.query(func.max(func.date(Appointment.appointment_time)))
                .join(Patient, Patient.id == Appointment.patient_id)
                .filter(Patient.hospital_id == hospital.id)
                .scalar()
            )

            appointment_start = next_missing_date(
                last_appointment_day, window_start
            )

            for day_offset in range(
                (today - appointment_start).days + 1
            ):
                event_day = appointment_start + timedelta(days=day_offset)
                rng = random.Random(
                    int(event_day.strftime("%Y%m%d")) + hospital_index + 1000
                )

                weekend_factor = (
                    0.65 if event_day.weekday() >= 5 else 1.0
                )
                daily_count = max(
                    2,
                    round(rng.randint(6, 12) * weekend_factor),
                )

                keys = list(department_data)

                for sequence in range(1, daily_count + 1):
                    key = rng.choice(keys)
                    data = department_data[key]
                    candidates = patients_by_department[key]

                    if not candidates or not data["doctors"]:
                        continue

                    event_time = random_event_time(
                        event_day, rng, now
                    )
                    if event_time is None:
                        continue

                    db.add(Appointment(
                        patient_id=rng.choice(candidates).id,
                        doctor_id=rng.choice(data["doctors"]).id,
                        department_id=data["department"].id,
                        appointment_time=event_time,
                        appointment_type=rng.choice([
                            "Consultation", "Follow-up", "Review"
                        ]),
                        status=rng.choices(
                            ["Completed", "Scheduled", "Cancelled"],
                            weights=[0.60, 0.30, 0.10],
                            k=1,
                        )[0],
                        notes=(
                            f"Generated development/test record "
                            f"| ICX_REFRESH:{event_day}:{sequence}"
                        ),
                    ))
                    totals["appointments"] += 1

            # Admissions: independently extend admission history.
            last_admission_day = (
                db.query(func.max(func.date(Admission.admission_time)))
                .join(Patient, Patient.id == Admission.patient_id)
                .filter(Patient.hospital_id == hospital.id)
                .scalar()
            )

            admission_start = next_missing_date(
                last_admission_day, window_start
            )

            admission_keys = [
                key for key, data in department_data.items()
                if data["beds"] and patients_by_department[key]
            ]

            for day_offset in range(
                (today - admission_start).days + 1
            ):
                event_day = admission_start + timedelta(days=day_offset)
                rng = random.Random(
                    int(event_day.strftime("%Y%m%d")) + hospital_index + 2000
                )

                for sequence in range(1, rng.randint(1, 3) + 1):
                    if not admission_keys:
                        continue

                    event_time = random_event_time(
                        event_day, rng, now
                    )
                    if event_time is None:
                        continue

                    eligible_keys = [
                        candidate_key
                        for candidate_key in admission_keys
                        if any(
                            patient.id not in used_patient_ids
                            for patient in patients_by_department[candidate_key]
                        )
                        and any(
                            bed.id not in active_bed_ids
                            and (
                                bed_release_at.get(bed.id) is None
                                or bed_release_at[bed.id] <= event_time
                            )
                            for bed in department_data[candidate_key]["beds"]
                        )
                    ]
                    if not eligible_keys:
                        break

                    key = rng.choice(eligible_keys)
                    data = department_data[key]
                    eligible_patients = [
                        patient
                        for patient in patients_by_department[key]
                        if patient.id not in used_patient_ids
                    ]
                    eligible_beds = [
                        bed for bed in data["beds"]
                        if (
                            bed.id not in active_bed_ids
                            and (
                                bed_release_at.get(bed.id) is None
                                or bed_release_at[bed.id] <= event_time
                            )
                        )
                    ]

                    discharge_time = event_time + timedelta(
                        days=rng.randint(1, 9)
                    )

                    if discharge_time > now or rng.random() < 0.18:
                        status = "Admitted"
                        discharge_time = None
                    else:
                        status = "Discharged"

                    selected_patient = rng.choice(eligible_patients)
                    selected_bed = rng.choice(eligible_beds)
                    db.add(Admission(
                        patient_id=selected_patient.id,
                        bed_id=selected_bed.id,
                        admission_time=event_time,
                        discharge_time=discharge_time,
                        status=status,
                        reason=(
                            f"Generated development/test admission "
                            f"| ICX_REFRESH:{event_day}:{sequence}"
                        ),
                    ))
                    used_patient_ids.add(selected_patient.id)
                    if status == "Admitted":
                        active_patient_ids.add(selected_patient.id)
                        active_bed_ids.add(selected_bed.id)
                        selected_bed.status = "Occupied"
                        bed_release_at[selected_bed.id] = None
                    else:
                        bed_release_at[selected_bed.id] = discharge_time
                    totals["admissions"] += 1

            print(f"\nHospital: {hospital.name}")
            print(f"Departments: {len(departments)}")

        if apply_changes and commit_transaction:
            db.commit()
            print("\nChanges committed.")
        elif apply_changes:
            print("\nChanges prepared; caller owns the transaction commit.")
        else:
            if owns_session:
                db.rollback()
            print("\nDRY RUN: no database changes were committed.")

        print(f"Reference time: {now.isoformat()}")
        print(f"100-day window starts: {window_start}")
        print(f"100-day window ends: {today}")
        print(f"New patients planned: {totals['patients']}")
        print(f"New appointments planned: {totals['appointments']}")
        print(f"New admissions planned: {totals['admissions']}")
        return {
            "reference_time": now.isoformat(),
            "historical_window_start": window_start.isoformat(),
            "historical_window_days": WINDOW_DAYS,
            "patients_added": totals["patients"],
            "appointments_added": totals["appointments"],
            "admissions_added": totals["admissions"],
            "committed": bool(apply_changes and commit_transaction),
        }

    except Exception:
        if owns_session:
            db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit generated records. Without this flag, only preview.",
    )
    args = parser.parse_args()
    main(apply_changes=args.apply)
