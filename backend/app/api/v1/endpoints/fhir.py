from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fhir.resources.bundle import Bundle
from fhir.resources.patient import Patient as FHIRPatient
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.services import patient_service
from app.schemas.patient import PatientCreate
from app.interoperability.fhir.patient import patient_to_fhir


router = APIRouter(
    prefix="/fhir",
    tags=["FHIR Interoperability"],
)


def ensure_hospital_assigned(current_user) -> None:
    if current_user.role != "Admin" and current_user.hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a hospital.",
        )


@router.get("/Patient/{patient_id}")
def get_fhir_patient(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin", "Doctor")
    ),
):
    ensure_hospital_assigned(current_user)
    patient = patient_service.get_patient(
        db,
        patient_id,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient not found.",
        )

    fhir_patient = patient_to_fhir(patient)

    return fhir_patient.model_dump(
        mode="json",
        exclude_none=True,
    )


@router.get("/Patient")
def get_fhir_patients(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin", "Doctor")
    ),
):
    ensure_hospital_assigned(current_user)
    patients = patient_service.list_patients(
        db,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    entries = []

    for patient in patients:
        fhir_patient = patient_to_fhir(patient)

        entries.append(
            {
                "fullUrl": f"urn:uuid:{patient.id}",
                "resource": fhir_patient.model_dump(
                    mode="json",
                    exclude_none=True,
                ),
            }
        )

    bundle = Bundle(
        type="searchset",
        total=len(entries),
        entry=entries,
    )

    return bundle.model_dump(
        mode="json",
        exclude_none=True,
    )


@router.post(
    "/Patient",
    status_code=status.HTTP_201_CREATED,
)
def create_fhir_patient(
    fhir_patient: FHIRPatient,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin", "Doctor")
    ),
):
    ensure_hospital_assigned(current_user)
    if not fhir_patient.identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient must contain an identifier.",
        )

    patient_code = fhir_patient.identifier[0].value

    if not patient_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient identifier must contain a value.",
        )

    if not fhir_patient.name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient must contain a name.",
        )

    fhir_name = fhir_patient.name[0]
    full_name = fhir_name.text

    if not full_name:
        given = " ".join(fhir_name.given or [])
        family = fhir_name.family or ""
        full_name = f"{given} {family}".strip()

    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient must contain a usable name.",
        )

    if not fhir_patient.birthDate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient must contain a birthDate.",
        )

    if not fhir_patient.gender:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FHIR Patient must contain a gender.",
        )

    phone = None

    if fhir_patient.telecom:
        for telecom in fhir_patient.telecom:
            if telecom.system == "phone":
                phone = telecom.value
                break

    status_value = "Registered"

    if fhir_patient.active is False:
        status_value = "Inactive"

    patient_data = PatientCreate(
        patient_code=patient_code,
        full_name=full_name,
        date_of_birth=fhir_patient.birthDate,
        gender=fhir_patient.gender,
        phone=phone,
        department="External",
        status=status_value,
    )

    try:
        patient = patient_service.create_patient(
            db,
            patient_data,
            user_role=current_user.role,
            user_hospital_id=current_user.hospital_id,
        )
    except patient_service.DuplicatePatientCodeError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A patient with this FHIR identifier already exists.",
        ) from None
    except patient_service.PatientAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except patient_service.InvalidHospitalAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return patient_to_fhir(patient).model_dump(
        mode="json",
        exclude_none=True,
    )
