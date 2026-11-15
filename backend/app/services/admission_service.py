from uuid import UUID

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.admission import Admission
from app.db.models.bed import Bed
from app.db.models.patient import Patient
from app.schemas.admission import (
    AdmissionCreate,
    AdmissionUpdate,
)


def list_admissions(
    db: Session,
    status: str = "",
    patient_id: UUID | None = None,
) -> list[Admission]:

    query = select(Admission).order_by(
        Admission.admission_time.desc()
    )

    if status:
        query = query.where(
            Admission.status == status
        )

    if patient_id:
        query = query.where(
            Admission.patient_id == patient_id
        )

    return list(db.scalars(query).all())


def get_admission(
    db: Session,
    admission_id: UUID,
) -> Admission:

    admission = db.get(
        Admission,
        admission_id,
    )

    if not admission:
        raise AppException(
            "Admission not found.",
            404,
            "ADMISSION_NOT_FOUND",
        )

    return admission


def validate_patient(
    db: Session,
    patient_id: UUID,
) -> None:

    if not db.get(Patient, patient_id):
        raise AppException(
            "Patient not found.",
            404,
            "PATIENT_NOT_FOUND",
        )


def get_available_bed(
    db: Session,
    bed_id: UUID,
    *,
    lock: bool = False,
) -> Bed:
    statement = select(Bed).where(Bed.id == bed_id)
    if lock:
        statement = statement.with_for_update()
    bed = db.scalar(statement)

    if not bed:
        raise AppException(
            "Bed not found.",
            404,
            "BED_NOT_FOUND",
        )

    active_assignment = db.scalar(
        select(Admission.id).where(
            Admission.bed_id == bed_id,
            func.lower(func.trim(Admission.status)) == "admitted",
            Admission.discharge_time.is_(None),
        ).limit(1)
    )
    if bed.status != "Available" or active_assignment is not None:
        raise AppException(
            "Selected bed is not available.",
            409,
            "BED_NOT_AVAILABLE",
        )

    return bed


def _get_active_patient_admission(
    db: Session,
    patient_id: UUID,
    *,
    exclude_admission_id: UUID | None = None,
) -> Admission | None:
    statement = select(Admission).where(
        Admission.patient_id == patient_id,
        func.lower(func.trim(Admission.status)) == "admitted",
        Admission.discharge_time.is_(None),
    )
    if exclude_admission_id is not None:
        statement = statement.where(Admission.id != exclude_admission_id)
    return db.scalar(statement.limit(1))


def _sync_bed_status(db: Session, bed_id: UUID) -> None:
    bed = db.scalar(
        select(Bed).where(Bed.id == bed_id).with_for_update()
    )
    if bed is None:
        return
    active_assignment = db.scalar(
        select(Admission.id).where(
            Admission.bed_id == bed_id,
            func.lower(func.trim(Admission.status)) == "admitted",
            Admission.discharge_time.is_(None),
        ).limit(1)
    )
    bed.status = "Occupied" if active_assignment else "Available"


def create_admission(
    db: Session,
    data: AdmissionCreate,
) -> Admission:
    if data.status.casefold() != "admitted" or data.discharge_time is not None:
        raise AppException(
            "New admissions must start in Admitted status without a discharge time.",
            422,
            "INVALID_NEW_ADMISSION_STATE",
        )

    try:
        # Lock patient and bed rows to prevent concurrent duplicate admissions
        # and concurrent allocation of the same bed.
        patient = db.scalar(
            select(Patient)
            .where(Patient.id == data.patient_id)
            .with_for_update()
        )
        if patient is None:
            raise AppException(
                "Patient not found.",
                404,
                "PATIENT_NOT_FOUND",
            )

        if _get_active_patient_admission(db, data.patient_id):
            raise AppException(
                "Patient already has an active admission.",
                409,
                "PATIENT_ALREADY_ADMITTED",
            )

        bed = get_available_bed(db, data.bed_id, lock=True)
        admission = Admission(**data.model_dump())
        bed.status = "Occupied"
        db.add(admission)
        db.commit()
        db.refresh(admission)
        return admission
    except Exception:
        db.rollback()
        raise


def update_admission(
    db: Session,
    admission_id: UUID,
    data: AdmissionUpdate,
) -> Admission:
    try:
        admission = db.scalar(
            select(Admission)
            .where(Admission.id == admission_id)
            .with_for_update()
        )
        if admission is None:
            raise AppException(
                "Admission not found.",
                404,
                "ADMISSION_NOT_FOUND",
            )

        update_data = data.model_dump(exclude_unset=True)
        if "bed_id" in update_data and update_data["bed_id"] is None:
            raise AppException(
                "Bed assignment cannot be cleared. Select another bed or discharge the patient.",
                422,
                "INVALID_BED_ASSIGNMENT",
            )
        if "status" in update_data and update_data["status"] is None:
            raise AppException(
                "Admission status cannot be null.",
                422,
                "INVALID_ADMISSION_STATUS",
            )

        old_bed_id = admission.bed_id
        requested_bed_id = update_data.get("bed_id", old_bed_id)
        requested_status = update_data.get("status") or admission.status
        was_active = (
            admission.status.casefold() == "admitted"
            and admission.discharge_time is None
        )
        is_discharging = (
            str(requested_status).casefold() == "discharged"
            or update_data.get("discharge_time") is not None
        )
        is_activating = (
            str(requested_status).casefold() == "admitted"
            and not was_active
            and not is_discharging
        )

        if is_activating or requested_bed_id != old_bed_id:
            db.scalar(
                select(Patient)
                .where(Patient.id == admission.patient_id)
                .with_for_update()
            )
            existing_patient_admission = _get_active_patient_admission(
                db,
                admission.patient_id,
                exclude_admission_id=admission.id,
            )
            if existing_patient_admission is not None:
                raise AppException(
                    "Patient already has an active admission.",
                    409,
                    "PATIENT_ALREADY_ADMITTED",
                )

        if (is_activating or requested_bed_id != old_bed_id) and not is_discharging:
            # A bed transfer updates the existing admission; it does not create
            # a second active admission for the same patient.
            new_bed = get_available_bed(db, requested_bed_id, lock=True)
            new_bed.status = "Occupied"
            update_data["bed_id"] = new_bed.id

        if is_discharging:
            update_data["status"] = "Discharged"
            if update_data.get("discharge_time") is None:
                update_data["discharge_time"] = datetime.now(timezone.utc)

        for field, value in update_data.items():
            setattr(admission, field, value)

        if is_activating and requested_bed_id == old_bed_id:
            bed = get_available_bed(db, old_bed_id, lock=True)
            bed.status = "Occupied"

        if is_discharging or requested_bed_id != old_bed_id:
            _sync_bed_status(db, old_bed_id)

        db.commit()
        db.refresh(admission)
        return admission
    except Exception:
        db.rollback()
        raise


def delete_admission(
    db: Session,
    admission_id: UUID,
) -> None:
    try:
        admission = db.scalar(
            select(Admission)
            .where(Admission.id == admission_id)
            .with_for_update()
        )
        if admission is None:
            raise AppException(
                "Admission not found.",
                404,
                "ADMISSION_NOT_FOUND",
            )

        bed_id = admission.bed_id
        if (
            admission.status.casefold() == "admitted"
            and admission.discharge_time is None
        ):
            raise AppException(
                "Discharge the patient before deleting an active admission.",
                409,
                "ACTIVE_ADMISSION_CANNOT_BE_DELETED",
            )

        db.delete(admission)
        _sync_bed_status(db, bed_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
