
from datetime import date, datetime, time, timedelta, timezone
import random

from sqlalchemy import func, text

from app.db.session import SessionLocal
from app.db.models.hospital import Hospital
from app.db.models.department import Department
from app.db.models.bed import Bed
from app.db.models.staff import Staff
from app.db.models.patient import Patient
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission


SEED = 20261030
DAYS = 100
rng = random.Random(SEED)

DEPARTMENTS = [
    ("General Medicine", "GM", 45),
    ("Emergency", "ER", 30),
    ("Cardiology", "CARD", 25),
    ("Pediatrics", "PED", 20),
]

FIRST_NAMES = [
    "Aarav", "Aisha", "Arjun", "Diya", "Ibrahim", "Kavya",
    "Mohammed", "Neha", "Rahul", "Sara", "Zoya", "Aditya",
    "Ananya", "Farhan", "Priya", "Rehan", "Sana", "Vikram",
]
LAST_NAMES = [
    "Khan", "Reddy", "Sharma", "Patel", "Rao", "Ahmed",
    "Singh", "Verma", "Ali", "Das", "Gupta", "Naidu",
]

def random_name():
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"

def random_birth_date(event_date):
    age = rng.randint(1, 90)
    return event_date - timedelta(days=age * 365 + rng.randint(0, 364))

def random_event_time(day):
    return datetime.combine(
        day,
        time(rng.randint(7, 21), rng.choice([0, 15, 30, 45])),
        tzinfo=timezone.utc,
    )

def main():
    db = SessionLocal()

    try:
        actual_database = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if actual_database != "intellicarex_test":
            raise RuntimeError(
                f"SAFETY STOP: connected to {actual_database!r}; "
                "forecasting seed is permitted only on 'intellicarex_test'."
            )
        # Safety guard: never add a second copy of this dataset.
        if db.query(Hospital).filter(
            Hospital.code == "ICX-DEV-FORECAST-001"
        ).first():
            raise RuntimeError(
                "Seed hospital already exists. No data was changed. "
                "Inspect the existing dataset before rerunning."
            )

        # This script is intended for an empty test database.
        counts = {
            "departments": db.query(Department).count(),
            "beds": db.query(Bed).count(),
            "staff": db.query(Staff).count(),
            "patients": db.query(Patient).count(),
            "appointments": db.query(Appointment).count(),
            "admissions": db.query(Admission).count(),
        }
        if any(counts.values()):
            raise RuntimeError(
                f"Expected empty related tables; found {counts}. "
                "No data was changed."
            )

        today = date.today()
        first_day = today - timedelta(days=DAYS - 1)

        hospital = Hospital(
            name="IntelliCareX Development Hospital",
            code="ICX-DEV-FORECAST-001",
            city="Hyderabad",
        )
        db.add(hospital)
        db.flush()

        departments = {}
        for name, code, capacity in DEPARTMENTS:
            department = Department(
                name=f"{name} - ICX Dev",
                code=f"ICX-{code}",
                description="Generated development/testing department",
                capacity=capacity,
                hospital_id=hospital.id,
            )
            db.add(department)
            db.flush()
            departments[name] = department

        beds_by_department = {}
        for name, _, _ in DEPARTMENTS:
            department = departments[name]
            beds = []
            bed_count = 12 if name == "Emergency" else 10

            for i in range(1, bed_count + 1):
                bed = Bed(
                    bed_code=f"ICX-{department.code}-B{i:03d}",
                    ward=f"{name} Ward",
                    bed_type="General",
                    status="Available",
                    department_id=department.id,
                )
                db.add(bed)
                beds.append(bed)

            beds_by_department[name] = beds

        doctors_by_department = {}
        for name, _, _ in DEPARTMENTS:
            department = departments[name]
            doctors = []

            for i in range(1, 4):
                doctor = Staff(
                    staff_code=f"ICX-{department.code}-D{i:02d}",
                    full_name=f"Dr. {random_name()}",
                    role="Doctor",
                    specialization=name,
                    department_id=department.id,
                    status="Active",
                )
                db.add(doctor)
                doctors.append(doctor)

            doctors_by_department[name] = doctors

        db.flush()

        patients_by_department = {name: [] for name, _, _ in DEPARTMENTS}
        daily_patients = []
        patient_number = 0

        # Generate daily registrations with weekly and gradual demand variation.
        for offset in range(DAYS):
            event_day = first_day + timedelta(days=offset)
            weekend_factor = 0.78 if event_day.weekday() >= 5 else 1.0
            trend_factor = 1.0 + 0.0025 * offset
            busy_wave = 1.35 if 35 <= offset <= 47 else 1.0

            total = max(
                3,
                round(rng.randint(8, 15) * weekend_factor
                      * trend_factor * busy_wave),
            )

            weights = [0.42, 0.30, 0.16, 0.12]
            for _ in range(total):
                dept_name = rng.choices(
                    [d[0] for d in DEPARTMENTS],
                    weights=weights,
                    k=1,
                )[0]
                patient_number += 1

                patient = Patient(
                    patient_code=f"ICX-DEV-P{patient_number:05d}",
                    full_name=random_name(),
                    date_of_birth=random_birth_date(event_day),
                    gender=rng.choice(["Male", "Female"]),
                    department=dept_name,
                    status="Registered",
                    hospital_id=hospital.id,
                    created_at=random_event_time(event_day),
                )
                db.add(patient)
                db.flush()

                patients_by_department[dept_name].append(patient)
                daily_patients.append((event_day, patient))

        # Appointments use their own event dates and reference existing patients,
        # doctors, and departments.
        appointment_number = 0
        for offset in range(DAYS):
            event_day = first_day + timedelta(days=offset)
            weekend_factor = 0.65 if event_day.weekday() >= 5 else 1.0
            demand = max(2, round(rng.randint(6, 12) * weekend_factor))

            for _ in range(demand):
                dept_name = rng.choices(
                    [d[0] for d in DEPARTMENTS],
                    weights=[0.40, 0.28, 0.18, 0.14],
                    k=1,
                )[0]
                candidates = patients_by_department[dept_name]
                if not candidates:
                    continue

                patient = rng.choice(candidates)
                doctor = rng.choice(doctors_by_department[dept_name])
                appointment_number += 1

                db.add(Appointment(
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    department_id=departments[dept_name].id,
                    appointment_time=random_event_time(event_day),
                    appointment_type=rng.choice([
                        "Consultation", "Follow-up", "Review"
                    ]),
                    status=rng.choices(
                        ["Completed", "Scheduled", "Cancelled"],
                        weights=[0.60, 0.30, 0.10],
                        k=1,
                    )[0],
                    notes="Generated development/test record",
                ))

        # Admissions are generated without overlapping active patients or beds.
        # Historical discharged admissions may reuse a bed; active admissions may not.
        admission_number = 0
        used_patient_ids = set()
        active_bed_ids = set()
        bed_release_at = {}
        for offset in range(DAYS):
            event_day = first_day + timedelta(days=offset)
            admission_count = rng.randint(1, 3)
            for _ in range(admission_count):
                dept_name = rng.choice([
                    "General Medicine", "Emergency", "Cardiology"
                ])
                admission_time = random_event_time(event_day)
                if admission_time is None:
                    continue

                candidates = [
                    patient
                    for patient in patients_by_department[dept_name]
                    if patient.id not in used_patient_ids
                ]
                available_beds = [
                    bed
                    for bed in beds_by_department[dept_name]
                    if (
                        bed.id not in active_bed_ids
                        and (
                            bed_release_at.get(bed.id) is None
                            or bed_release_at[bed.id] <= admission_time
                        )
                    )
                ]
                if not candidates or not available_beds:
                    continue

                patient = rng.choice(candidates)
                bed = rng.choice(available_beds)
                duration = rng.randint(1, 9)
                discharge_time = admission_time + timedelta(days=duration)

                if discharge_time.date() > today or rng.random() < 0.18:
                    status = "Admitted"
                    discharge_time = None
                    active_bed_ids.add(bed.id)
                    bed.status = "Occupied"
                    bed_release_at[bed.id] = None
                else:
                    status = "Discharged"
                    bed_release_at[bed.id] = discharge_time

                used_patient_ids.add(patient.id)

                admission_number += 1
                db.add(Admission(
                    patient_id=patient.id,
                    bed_id=bed.id,
                    admission_time=admission_time,
                    discharge_time=discharge_time,
                    status=status,
                    reason="Generated development/test admission",
                ))

        db.commit()

        print("\nDevelopment dataset created successfully.")
        print(f"Database configured: {__import__('app.core.config', fromlist=['settings']).settings.db_name}")
        print(f"Date range: {first_day} through {today}")
        print(f"Hospital ID: {hospital.id}")

        for model in [
            Hospital, Department, Bed, Staff,
            Patient, Appointment, Admission,
        ]:
            print(f"{model.__tablename__}: {db.query(model).count()}")

        print("\nDaily registrations:")
        rows = (
            db.query(
                func.date(Patient.created_at),
                func.count(Patient.id),
            )
            .filter(Patient.hospital_id == hospital.id)
            .group_by(func.date(Patient.created_at))
            .order_by(func.date(Patient.created_at))
            .all()
        )
        print(f"Days with registrations: {len(rows)}")
        print(f"Minimum daily registrations: {min(r[1] for r in rows)}")
        print(f"Maximum daily registrations: {max(r[1] for r in rows)}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
