from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import hospital_operations_service


class FakeResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


class FakeDB:
    def __init__(self, department):
        self.department = department
        self.execute_calls = 0
        self.scalar_statements = []

    def execute(self, statement):
        self.execute_calls += 1
        if self.execute_calls == 1:
            return FakeResult([self.department])
        return FakeResult([])

    def scalar(self, statement):
        self.scalar_statements.append(statement)
        return 0


def test_hospital_operations_uses_shared_bounded_historical_window(monkeypatch):
    reference = datetime(2026, 11, 9, 16, 30, tzinfo=timezone.utc)
    expected_start = reference - timedelta(days=100)
    monkeypatch.setattr(
        hospital_operations_service,
        "get_historical_window",
        lambda days, end=None: (expected_start, reference),
    )

    department = SimpleNamespace(
        id=1,
        name="Emergency",
        hospital_id=None,
        capacity=10,
    )
    db = FakeDB(department)
    user = SimpleNamespace(role="Admin", hospital_id=None)

    with pytest.raises(HTTPException) as exc_info:
        hospital_operations_service.load_hospital_baseline(db, user)

    assert exc_info.value.status_code == 422

    bounded_statements = [
        statement
        for statement in db.scalar_statements
        if expected_start in statement.compile().params.values()
        and reference in statement.compile().params.values()
    ]
    assert len(bounded_statements) == 3


def test_patient_department_key_normalizes_development_suffix():
    assert hospital_operations_service._patient_department_key(
        "Emergency - ICX Dev"
    ) == "emergency"
    assert hospital_operations_service._patient_department_key(
        " General Medicine "
    ) == "general medicine"


def test_simulation_service_time_is_configurable(monkeypatch):
    monkeypatch.setenv("INTELLICAREX_SIMULATION_SERVICE_MINUTES", "35")
    assert hospital_operations_service._simulation_service_minutes() == 35


def test_simulation_service_time_rejects_invalid_value(monkeypatch):
    monkeypatch.setenv("INTELLICAREX_SIMULATION_SERVICE_MINUTES", "0")
    with pytest.raises(ValueError):
        hospital_operations_service._simulation_service_minutes()
