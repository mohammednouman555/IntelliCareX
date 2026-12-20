from datetime import datetime, timezone
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.api.v1.endpoints import (
    admissions as admissions_api,
    appointments as appointments_api,
    beds as beds_api,
    departments as departments_api,
    staff as staff_api,
)
from app.core.exceptions import AppException
from app.schemas.admission import AdmissionCreate, AdmissionUpdate
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.schemas.bed import BedCreate, BedUpdate
from app.schemas.department import DepartmentCreate, DepartmentUpdate
from app.schemas.staff import StaffCreate, StaffUpdate
from app.services import (
    admission_service,
    appointment_service,
    bed_service,
    department_service,
    staff_service,
)


def make_user(role="HospitalAdmin", hospital_id=None):
    return SimpleNamespace(role=role, hospital_id=hospital_id)


def make_department(hospital_id):
    return SimpleNamespace(id=uuid4(), hospital_id=hospital_id)


def make_patient(hospital_id):
    return SimpleNamespace(id=uuid4(), hospital_id=hospital_id)


def make_bed(department_id, status="Available"):
    return SimpleNamespace(
        id=uuid4(),
        department_id=department_id,
        status=status,
    )


LIST_CASES = [
    (
        "department",
        lambda db, user: department_service.list_departments(
            db, current_user=user
        ),
        "departments.hospital_id",
    ),
    (
        "staff",
        lambda db, user: staff_service.list_staff(
            db, current_user=user
        ),
        "departments.hospital_id",
    ),
    (
        "bed",
        lambda db, user: bed_service.list_beds(
            db, current_user=user
        ),
        "departments.hospital_id",
    ),
    (
        "appointment",
        lambda db, user: appointment_service.list_appointments(
            db, current_user=user
        ),
        "departments.hospital_id",
    ),
    (
        "admission",
        lambda db, user: admission_service.list_admissions(
            db, current_user=user
        ),
        "departments.hospital_id",
    ),
]


API_LIST_CASES = [
    (
        "department",
        departments_api,
        "list_departments",
        departments_api.get_departments,
    ),
    ("staff", staff_api, "list_staff", staff_api.get_staff_list),
    ("bed", beds_api, "list_beds", beds_api.get_beds),
    (
        "appointment",
        appointments_api,
        "list_appointments",
        appointments_api.get_appointments,
    ),
    (
        "admission",
        admissions_api,
        "list_admissions",
        admissions_api.get_admissions,
    ),
]


@pytest.mark.parametrize(
    ("module", "endpoint_module", "service_name", "endpoint"),
    API_LIST_CASES,
    ids=[case[0] for case in API_LIST_CASES],
)
def test_list_endpoints_forward_authenticated_user(
    module, endpoint_module, service_name, endpoint, monkeypatch
):
    user = make_user(hospital_id=uuid4())
    service = MagicMock(return_value=[])
    monkeypatch.setattr(endpoint_module, service_name, service)

    endpoint(db=object(), current_user=user)

    assert service.call_args.kwargs["current_user"] is user


@pytest.mark.parametrize(
    ("module", "list_records", "scope_column"),
    LIST_CASES,
    ids=[case[0] for case in LIST_CASES],
)
def test_list_returns_results_scoped_to_users_hospital(
    module, list_records, scope_column
):
    hospital_id = uuid4()
    rows = [object()]
    db = MagicMock()
    db.scalars.return_value.all.return_value = rows

    result = list_records(db, make_user(hospital_id=hospital_id))

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile()
    assert result == rows
    assert scope_column in str(compiled)
    assert hospital_id in compiled.params.values()


@pytest.mark.parametrize(
    ("module", "list_records", "_scope_column"),
    LIST_CASES,
    ids=[case[0] for case in LIST_CASES],
)
def test_admin_listing_is_not_restricted_to_one_hospital(
    module, list_records, _scope_column
):
    hospital_id = uuid4()
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    list_records(db, make_user(role="Admin", hospital_id=hospital_id))

    compiled = db.scalars.call_args.args[0].compile()
    assert hospital_id not in compiled.params.values()


@pytest.mark.parametrize(
    ("module", "list_records", "_scope_column"),
    LIST_CASES,
    ids=[case[0] for case in LIST_CASES],
)
def test_unassigned_hospital_user_cannot_list_records(
    module, list_records, _scope_column
):
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        list_records(db, make_user(hospital_id=None))

    assert exc_info.value.status_code == 403
    db.scalars.assert_not_called()


DETAIL_CASES = [
    (
        "department",
        lambda db, record_id, user: department_service.get_department(
            db, record_id, user
        ),
        "departments.hospital_id",
    ),
    (
        "staff",
        lambda db, record_id, user: staff_service.get_staff(
            db, record_id, user
        ),
        "departments.hospital_id",
    ),
    (
        "bed",
        lambda db, record_id, user: bed_service.get_bed(
            db, record_id, user
        ),
        "departments.hospital_id",
    ),
    (
        "appointment",
        lambda db, record_id, user: appointment_service.get_appointment(
            db, record_id, user
        ),
        "departments.hospital_id",
    ),
    (
        "admission",
        lambda db, record_id, user: admission_service.get_admission(
            db, record_id, user
        ),
        "departments.hospital_id",
    ),
]


@pytest.mark.parametrize(
    ("module", "get_record", "scope_column"),
    DETAIL_CASES,
    ids=[case[0] for case in DETAIL_CASES],
)
def test_detail_hides_records_outside_users_hospital(
    module, get_record, scope_column
):
    hospital_id = uuid4()
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        get_record(db, uuid4(), make_user(hospital_id=hospital_id))

    assert exc_info.value.status_code == 404
    compiled = db.scalar.call_args.args[0].compile()
    assert scope_column in str(compiled)
    assert hospital_id in compiled.params.values()


UPDATE_DELETE_CASES = [
    (
        "department",
        lambda db, record_id, user: department_service.update_department(
            db,
            record_id,
            DepartmentUpdate(name="Updated unit"),
            user,
        ),
        lambda db, record_id, user: department_service.delete_department(
            db, record_id, user
        ),
    ),
    (
        "staff",
        lambda db, record_id, user: staff_service.update_staff(
            db,
            record_id,
            StaffUpdate(full_name="Updated staff"),
            user,
        ),
        lambda db, record_id, user: staff_service.delete_staff(
            db, record_id, user
        ),
    ),
    (
        "bed",
        lambda db, record_id, user: bed_service.update_bed(
            db,
            record_id,
            BedUpdate(status="Unavailable"),
            user,
        ),
        lambda db, record_id, user: bed_service.delete_bed(
            db, record_id, user
        ),
    ),
    (
        "appointment",
        lambda db, record_id, user: appointment_service.update_appointment(
            db,
            record_id,
            AppointmentUpdate(notes="Updated appointment"),
            user,
        ),
        lambda db, record_id, user: appointment_service.delete_appointment(
            db, record_id, user
        ),
    ),
    (
        "admission",
        lambda db, record_id, user: admission_service.update_admission(
            db,
            record_id,
            AdmissionUpdate(reason="Updated reason"),
            user,
        ),
        lambda db, record_id, user: admission_service.delete_admission(
            db, record_id, user
        ),
    ),
]


@pytest.mark.parametrize(
    ("module", "update_record", "delete_record"),
    UPDATE_DELETE_CASES,
    ids=[case[0] for case in UPDATE_DELETE_CASES],
)
def test_cross_hospital_update_and_delete_are_rejected(
    module, update_record, delete_record
):
    for operation in (update_record, delete_record):
        hospital_id = uuid4()
        db = MagicMock()
        db.scalar.return_value = None

        with pytest.raises(AppException) as exc_info:
            operation(db, uuid4(), make_user(hospital_id=hospital_id))

        assert exc_info.value.status_code == 404
        compiled = db.scalar.call_args.args[0].compile()
        assert "departments.hospital_id" in str(compiled)
        assert hospital_id in compiled.params.values()
        db.commit.assert_not_called()
        db.delete.assert_not_called()


def test_department_creation_uses_authenticated_hospital():
    hospital_id = uuid4()
    db = MagicMock()
    db.scalar.return_value = None
    db.get.return_value = object()

    department = department_service.create_department(
        db,
        DepartmentCreate(
            name="Local unit",
            code="LOCAL",
            hospital_id=hospital_id,
        ),
        make_user(hospital_id=hospital_id),
    )

    assert department.hospital_id == hospital_id
    db.commit.assert_called_once()


def test_department_creation_rejects_requested_foreign_hospital():
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        department_service.create_department(
            db,
            DepartmentCreate(
                name="Foreign unit",
                code="FOREIGN",
                hospital_id=uuid4(),
            ),
            make_user(hospital_id=uuid4()),
        )

    assert exc_info.value.status_code == 404
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_department_update_cannot_transfer_hospital_ownership():
    hospital_id = uuid4()
    department = make_department(hospital_id)
    db = MagicMock()
    db.scalar.return_value = department

    with pytest.raises(AppException) as exc_info:
        department_service.update_department(
            db,
            department.id,
            DepartmentUpdate(hospital_id=uuid4()),
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 422
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    ("module", "create_record", "data"),
    [
        (
            "staff",
            staff_service.create_staff,
            StaffCreate(
                staff_code="S-01",
                full_name="Test Doctor",
                role="Doctor",
                department_id=uuid4(),
            ),
        ),
        (
            "bed",
            bed_service.create_bed,
            BedCreate(
                bed_code="B-01",
                ward="Ward A",
                bed_type="General",
                department_id=uuid4(),
            ),
        ),
    ],
)
def test_staff_and_bed_reject_foreign_department_assignment(
    module, create_record, data
):
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        create_record(db, data, make_user(hospital_id=uuid4()))

    assert exc_info.value.status_code == 404
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_staff_and_bed_same_hospital_creation_remain_available():
    hospital_id = uuid4()
    department = make_department(hospital_id)
    user = make_user(hospital_id=hospital_id)

    staff_db = MagicMock()
    staff_db.scalar.side_effect = [department, None]
    staff = staff_service.create_staff(
        staff_db,
        StaffCreate(
            staff_code="S-02",
            full_name="Local Doctor",
            role="Doctor",
            department_id=department.id,
        ),
        user,
    )

    bed_db = MagicMock()
    bed_db.scalar.side_effect = [department, None]
    bed = bed_service.create_bed(
        bed_db,
        BedCreate(
            bed_code="B-02",
            ward="Ward B",
            bed_type="General",
            department_id=department.id,
        ),
        user,
    )

    assert staff.department_id == department.id
    assert bed.department_id == department.id
    staff_db.commit.assert_called_once()
    bed_db.commit.assert_called_once()


@pytest.mark.parametrize(
    ("module", "update_record", "record_factory", "update_factory"),
    [
        (
            "staff",
            staff_service.update_staff,
            lambda department: SimpleNamespace(
                id=uuid4(),
                department_id=department.id,
            ),
            lambda department: StaffUpdate(department_id=department.id),
        ),
        (
            "bed",
            bed_service.update_bed,
            lambda department: SimpleNamespace(
                id=uuid4(),
                department_id=department.id,
            ),
            lambda department: BedUpdate(department_id=department.id),
        ),
    ],
)
def test_staff_and_bed_updates_reject_foreign_department(
    module, update_record, record_factory, update_factory
):
    hospital_id = uuid4()
    old_department = make_department(hospital_id)
    record = record_factory(old_department)
    db = MagicMock()
    db.scalar.side_effect = [record, old_department, None]

    with pytest.raises(AppException) as exc_info:
        update_record(
            db,
            record.id,
            update_factory(make_department(uuid4())),
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 404
    db.commit.assert_not_called()


def test_appointment_rejects_patient_from_another_hospital():
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        appointment_service.validate_references(
            db,
            uuid4(),
            uuid4(),
            uuid4(),
            make_user(hospital_id=uuid4()),
        )

    assert exc_info.value.status_code == 404


def test_admin_cannot_create_appointment_across_hospitals():
    patient = make_patient(uuid4())
    department = make_department(uuid4())
    doctor = SimpleNamespace(
        department_id=department.id,
        role="Doctor",
        status="Active",
    )
    db = MagicMock()
    db.scalar.side_effect = [patient, doctor, department]

    with pytest.raises(AppException) as exc_info:
        appointment_service.validate_references(
            db,
            patient.id,
            uuid4(),
            department.id,
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 422


def test_appointment_update_rejects_patient_from_another_hospital():
    hospital_id = uuid4()
    department = make_department(hospital_id)
    appointment = SimpleNamespace(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        department_id=department.id,
        appointment_time=datetime.now(timezone.utc),
        duration_minutes=30,
        status="Cancelled",
    )
    db = MagicMock()
    db.scalar.side_effect = [appointment, department, None]

    with pytest.raises(AppException) as exc_info:
        appointment_service.update_appointment(
            db,
            appointment.id,
            AppointmentUpdate(patient_id=uuid4()),
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 404
    db.commit.assert_not_called()


def test_same_hospital_appointment_creation_remains_available():
    hospital_id = uuid4()
    department = make_department(hospital_id)
    patient = make_patient(hospital_id)
    doctor = SimpleNamespace(
        department_id=department.id,
        role="Doctor",
        status="Active",
    )
    db = MagicMock()
    db.scalar.side_effect = [patient, doctor, department, None]

    appointment = appointment_service.create_appointment(
        db,
        AppointmentCreate(
            patient_id=patient.id,
            doctor_id=uuid4(),
            department_id=department.id,
            appointment_time=datetime.now(timezone.utc),
        ),
        make_user(hospital_id=hospital_id),
    )

    assert appointment.patient_id == patient.id
    assert appointment.department_id == department.id
    db.commit.assert_called_once()


def test_admission_rejects_bed_from_another_hospital_even_for_admin():
    patient = make_patient(uuid4())
    department = make_department(uuid4())
    bed = make_bed(department.id)
    db = MagicMock()
    db.scalar.side_effect = [patient, None, bed, None]
    db.get.return_value = department

    with pytest.raises(AppException) as exc_info:
        admission_service.create_admission(
            db,
            AdmissionCreate(
                patient_id=patient.id,
                bed_id=bed.id,
                admission_time=datetime.now(timezone.utc),
            ),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 422
    db.add.assert_not_called()
    db.rollback.assert_called_once()


def test_admin_cannot_transfer_admission_bed_to_another_hospital():
    hospital_a = uuid4()
    old_department = make_department(hospital_a)
    new_department = make_department(uuid4())
    patient = make_patient(hospital_a)
    old_bed = make_bed(old_department.id, status="Occupied")
    new_bed = make_bed(new_department.id)
    admission = SimpleNamespace(
        id=uuid4(),
        patient_id=patient.id,
        bed_id=old_bed.id,
        status="Admitted",
        discharge_time=None,
    )
    db = MagicMock()
    db.scalar.side_effect = [
        admission,
        patient,
        old_bed,
        None,
        new_bed,
        None,
    ]
    db.get.side_effect = [old_department, new_department]

    with pytest.raises(AppException) as exc_info:
        admission_service.update_admission(
            db,
            admission.id,
            AdmissionUpdate(bed_id=new_bed.id),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 422
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_same_hospital_admission_creation_remains_available():
    hospital_id = uuid4()
    patient = make_patient(hospital_id)
    department = make_department(hospital_id)
    bed = make_bed(department.id)
    db = MagicMock()
    db.scalar.side_effect = [patient, None, bed, None]
    db.get.return_value = department

    admission = admission_service.create_admission(
        db,
        AdmissionCreate(
            patient_id=patient.id,
            bed_id=bed.id,
            admission_time=datetime.now(timezone.utc),
        ),
        make_user(hospital_id=hospital_id),
    )

    assert admission.patient_id == patient.id
    assert admission.bed_id == bed.id
    db.commit.assert_called_once()
