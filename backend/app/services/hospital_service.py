from app.db.models.user import User

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.hospital import Hospital
from app.schemas.hospital import HospitalCreate
from app.services.hospital_access import apply_hospital_scope


def list_hospitals(db: Session, current_user: User) -> list[Hospital]:
    query = apply_hospital_scope(
        select(Hospital),
        current_user,
        Hospital.id,
    ).order_by(Hospital.name)

    return list(db.scalars(query).all())


def create_hospital(db: Session, hospital_data: HospitalCreate) -> Hospital:
    existing = db.scalar(
        select(Hospital).where(Hospital.code == hospital_data.code)
    )
    if existing is not None:
        raise ValueError("A hospital with this code already exists")

    hospital = Hospital(
        name=hospital_data.name.strip(),
        code=hospital_data.code.strip(),
        city=hospital_data.city.strip(),
    )

    db.add(hospital)
    db.commit()
    db.refresh(hospital)
    return hospital
