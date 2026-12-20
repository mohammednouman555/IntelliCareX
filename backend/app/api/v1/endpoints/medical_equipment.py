from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.medical_equipment import (
    MedicalEquipmentCreate,
    MedicalEquipmentResponse,
    MedicalEquipmentUpdate,
)
from app.services.medical_equipment_service import (
    create_medical_equipment,
    delete_medical_equipment,
    get_medical_equipment,
    list_medical_equipment,
    update_medical_equipment,
)


router = APIRouter(
    prefix="/medical-equipment",
    tags=["Medical Equipment"],
)


@router.get("/", response_model=list[MedicalEquipmentResponse])
def get_medical_equipment_records(
    search: str = Query(default=""),
    category: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
            "Receptionist",
        )
    ),
):
    return list_medical_equipment(
        db,
        search,
        category,
        status_filter,
        current_user=current_user,
    )


@router.get("/{equipment_id}", response_model=MedicalEquipmentResponse)
def get_medical_equipment_by_id(
    equipment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
            "Receptionist",
        )
    ),
):
    return get_medical_equipment(db, equipment_id, current_user)


@router.post(
    "/",
    response_model=MedicalEquipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_medical_equipment_endpoint(
    data: MedicalEquipmentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Nurse",
        )
    ),
):
    return create_medical_equipment(db, data, current_user)


@router.patch("/{equipment_id}", response_model=MedicalEquipmentResponse)
def update_medical_equipment_endpoint(
    equipment_id: UUID,
    data: MedicalEquipmentUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Nurse",
        )
    ),
):
    return update_medical_equipment(
        db,
        equipment_id,
        data,
        current_user,
    )


@router.delete(
    "/{equipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_medical_equipment_endpoint(
    equipment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    delete_medical_equipment(db, equipment_id, current_user)