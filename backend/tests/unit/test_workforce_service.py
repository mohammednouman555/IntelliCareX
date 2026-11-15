
import pytest
from fastapi import HTTPException

from app.services.workforce_service import _solve_workforce

from unittest.mock import Mock

from app.services import workforce_service

def test_workforce_allocation_respects_shared_staff_pools():
    departments = [
        {"department": "Emergency", "forecast_demand": 40},
        {"department": "Cardiology", "forecast_demand": 24},
    ]
    pools = {"Doctor": 5, "Nurse": 8, "Support Staff": 5}

    result = _solve_workforce(departments, pools)
    allocations = result["allocations"]

    assert len(allocations) == 6

    for role, available in pools.items():
        allocated = sum(
            item["allocated_staff"]
            for item in allocations
            if item["role"] == role
        )
        assert allocated <= available

    for item in allocations:
        assert (
            item["allocated_staff"] + item["shortage"]
            == item["required_staff"]
        )


def test_workforce_summary_matches_allocation_rows():
    result = _solve_workforce(
        [{"department": "Emergency", "forecast_demand": 16}],
        {"Doctor": 2, "Nurse": 4, "Support Staff": 2},
    )

    rows = result["allocations"]
    summary = result["summary"]

    assert summary["total_required_staff"] == sum(
        row["required_staff"] for row in rows
    )
    assert summary["total_allocated_staff"] == sum(
        row["allocated_staff"] for row in rows
    )
    assert summary["total_shortage"] == sum(
        row["shortage"] for row in rows
    )
    assert summary["optimization_status"] in {"Optimal", "Feasible"}


def test_workforce_demand_increase_increases_requirements():
    departments = [{"department": "Emergency", "forecast_demand": 40}]
    pools = {"Doctor": 20, "Nurse": 20, "Support Staff": 20}

    baseline = _solve_workforce(departments, pools)
    increased = _solve_workforce(
        departments, pools, demand_change_percentage=25
    )

    assert (
        increased["summary"]["total_required_staff"]
        > baseline["summary"]["total_required_staff"]
    )


@pytest.mark.parametrize("demand", [-1, float("nan"), float("inf")])
def test_workforce_rejects_invalid_demand(demand):
    with pytest.raises(HTTPException) as exc:
        _solve_workforce(
            [{"department": "Emergency", "forecast_demand": demand}],
            {"Doctor": 2, "Nurse": 4, "Support Staff": 2},
        )

    assert exc.value.status_code == 422


def test_workforce_rejects_duplicate_departments():
    with pytest.raises(HTTPException) as exc:
        _solve_workforce(
            [
                {"department": "Emergency", "forecast_demand": 10},
                {"department": "Emergency", "forecast_demand": 20},
            ],
            {"Doctor": 2, "Nurse": 4, "Support Staff": 2},
        )

    assert exc.value.status_code == 422


def test_workforce_rejects_empty_department_list():
    with pytest.raises(HTTPException) as exc:
        _solve_workforce(
            [],
            {"Doctor": 2, "Nurse": 4, "Support Staff": 2},
        )

    assert exc.value.status_code == 422


def test_workforce_rejects_zero_or_negative_demand_multiplier():
    with pytest.raises(ValueError):
        _solve_workforce(
            [{"department": "Emergency", "forecast_demand": 10}],
            {"Doctor": 2, "Nurse": 4, "Support Staff": 2},
            demand_change_percentage=-100,
        )



def test_workforce_calculates_exact_staffing_requirements():
    result = _solve_workforce(
        [{"department": "Emergency", "forecast_demand": 40}],
        {"Doctor": 20, "Nurse": 20, "Support Staff": 20},
    )

    rows = {item["role"]: item for item in result["allocations"]}

    assert rows["Doctor"]["required_staff"] == 5
    assert rows["Nurse"]["required_staff"] == 10
    assert rows["Support Staff"]["required_staff"] == 4

    for row in rows.values():
        assert row["shortage"] == 0
        assert row["allocated_staff"] == row["required_staff"]


def test_workforce_handles_zero_demand():
    result = _solve_workforce(
        [{"department": "Emergency", "forecast_demand": 0}],
        {"Doctor": 5, "Nurse": 5, "Support Staff": 5},
    )

    assert result["summary"]["total_required_staff"] == 0
    assert result["summary"]["total_allocated_staff"] == 0
    assert result["summary"]["total_shortage"] == 0

    for row in result["allocations"]:
        assert row["required_staff"] == 0
        assert row["allocated_staff"] == 0
        assert row["shortage"] == 0


def test_workforce_reports_shortages_when_staff_is_insufficient():
    result = _solve_workforce(
        [{"department": "Emergency", "forecast_demand": 40}],
        {"Doctor": 2, "Nurse": 3, "Support Staff": 1},
    )

    rows = {item["role"]: item for item in result["allocations"]}

    assert rows["Doctor"]["required_staff"] == 5
    assert rows["Doctor"]["allocated_staff"] == 2
    assert rows["Doctor"]["shortage"] == 3

    assert rows["Nurse"]["required_staff"] == 10
    assert rows["Nurse"]["allocated_staff"] == 3
    assert rows["Nurse"]["shortage"] == 7

    assert rows["Support Staff"]["required_staff"] == 4
    assert rows["Support Staff"]["allocated_staff"] == 1
    assert rows["Support Staff"]["shortage"] == 3



def test_workforce_rejects_negative_staff_pools():
    with pytest.raises(HTTPException) as exc:
        _solve_workforce(
            [{"department": "Emergency", "forecast_demand": 8}],
            {
                "Doctor": -5,
                "Nurse": 2,
                "Support Staff": 1,
            },
        )

    assert exc.value.status_code == 422


def test_workforce_scenario_staff_changes_adjust_available_pools():
    departments = [{"department": "Emergency", "forecast_demand": 40}]
    pools = {"Doctor": 5, "Nurse": 10, "Support Staff": 4}

    baseline = _solve_workforce(departments, pools)

    increased = _solve_workforce(
        departments,
        pools,
        doctor_change=2,
        nurse_change=-3,
    )

    baseline_rows = {
        row["role"]: row for row in baseline["allocations"]
    }
    increased_rows = {
        row["role"]: row for row in increased["allocations"]
    }

    assert baseline_rows["Doctor"]["available_pool"] == 5
    assert increased_rows["Doctor"]["available_pool"] == 7

    assert baseline_rows["Nurse"]["available_pool"] == 10
    assert increased_rows["Nurse"]["available_pool"] == 7

    assert increased_rows["Support Staff"]["available_pool"] == 4

    for row in increased["allocations"]:
        assert row["allocated_staff"] <= row["available_pool"]
        assert (
            row["allocated_staff"] + row["shortage"]
            == row["required_staff"]
        )

def test_optimize_workforce_uses_forecast_and_baseline(monkeypatch):
    hospital_id = "hospital-001"

    forecast = {
        "department_forecasts": [
            {
                "hospital_id": hospital_id,
                "department": "Emergency",
                "forecast": 40,
            },
            {
                "hospital_id": hospital_id,
                "department": "Cardiology",
                "forecast": 16,
            },
        ]
    }

    baseline = {
        "departments": [
            {
                "department": "Emergency",
                "department_id": "department-001",
                "hospital_id": hospital_id,
                "hospital_name": "Test Hospital",
                "hospital_city": "Hyderabad",
                "role_counts": {
                    "Doctor": 5,
                    "Nurse": 7,
                    "Support Staff": 4,
                },
            },
            {
                "department": "Cardiology",
                "department_id": "department-002",
                "hospital_id": hospital_id,
                "hospital_name": "Test Hospital",
                "hospital_city": "Hyderabad",
                "role_counts": {
                    "Doctor": 5,
                    "Nurse": 8,
                    "Support Staff": 4,
                },
            },
        ],
        "staff_by_role": {
            "Doctor": 10,
            "Nurse": 15,
            "Support Staff": 8,
        },
    }

    get_forecast = Mock(return_value=forecast)
    get_baseline = Mock(return_value=baseline)

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        get_forecast,
    )
    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        get_baseline,
    )

    db = Mock()
    user = Mock()

    result = workforce_service.optimize_workforce(db, user)

    get_forecast.assert_called_once()
    get_baseline.assert_called_once()

    forecast_reference = get_forecast.call_args.kwargs["reference_time"]
    baseline_reference = get_baseline.call_args.kwargs["reference_time"]
    assert forecast_reference == baseline_reference
    assert forecast_reference.tzinfo is not None
    assert forecast_reference.utcoffset().total_seconds() == 0

    assert result["data_source"]
    assert result["summary"]["optimization_status"] == "Optimal"
    assert result["summary"]["total_required_staff"] == 27
    assert len(result["allocations"]) == 6

    assert len(result["hospitals"]) == 1

    hospital = result["hospitals"][0]
    assert hospital["hospital_id"] == hospital_id
    assert hospital["hospital_name"] == "Test Hospital"
    assert len(hospital["allocations"]) == 6

    assert all(
        allocation["hospital_id"] == hospital_id
        for allocation in result["allocations"]
    )

    assert result["excluded_departments"] == []



def test_optimize_workforce_rejects_missing_department_forecast(
    monkeypatch,
):
    hospital_id = "hospital-001"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": 40,
                }
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [
                {
                    "department": "Emergency",
                    "department_id": "department-001",
                    "hospital_id": hospital_id,
                    "hospital_name": "Test Hospital",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 5,
                        "Nurse": 5,
                        "Support Staff": 5,
                    },
                },
                {
                    "department": "Cardiology",
                    "department_id": "department-002",
                    "hospital_id": hospital_id,
                    "hospital_name": "Test Hospital",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 2,
                        "Nurse": 3,
                        "Support Staff": 2,
                    },
                },
            ],
            "staff_by_role": {},
        }),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422
    assert "Cardiology" in exc.value.detail




def test_optimize_workforce_rejects_duplicate_department_forecasts(
    monkeypatch,
):
    hospital_id = "hospital-001"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": 40,
                },
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": 45,
                },
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [
                {
                    "department": "Emergency",
                    "department_id": "department-001",
                    "hospital_id": hospital_id,
                    "hospital_name": "Test Hospital",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 5,
                        "Nurse": 5,
                        "Support Staff": 5,
                    },
                }
            ],
            "staff_by_role": {},
        }),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422
    assert "duplicate" in exc.value.detail.lower()



def test_optimize_workforce_rejects_invalid_forecast_entry(
    monkeypatch,
):
    hospital_id = "hospital-001"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": None,
                }
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [
                {
                    "department": "Emergency",
                    "department_id": "department-001",
                    "hospital_id": hospital_id,
                    "hospital_name": "Test Hospital",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 5,
                        "Nurse": 5,
                        "Support Staff": 5,
                    },
                }
            ],
            "staff_by_role": {},
        }),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422
    assert "invalid" in exc.value.detail.lower()


def test_optimize_workforce_rejects_empty_baseline(monkeypatch):
    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={"department_forecasts": []}),
    )
    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [],
            "staff_by_role": {},
        }),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422
    assert "No hospital departments" in exc.value.detail



@pytest.mark.parametrize(
    "forecast_value",
    [
        "unknown",
        float("nan"),
        float("inf"),
        float("-inf"),
        -5,
    ],
)

def test_optimize_workforce_rejects_invalid_forecast_demand(
    monkeypatch,
    forecast_value,
):
    hospital_id = "hospital-001"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": forecast_value,
                }
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [
                {
                    "department": "Emergency",
                    "department_id": "department-001",
                    "hospital_id": hospital_id,
                    "hospital_name": "Test Hospital",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 5,
                        "Nurse": 10,
                        "Support Staff": 5,
                    },
                }
            ],
            "staff_by_role": {
                "Doctor": 5,
                "Nurse": 10,
                "Support Staff": 5,
            },
        }),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422
    assert "Invalid forecast demand" in exc.value.detail



@pytest.mark.parametrize(
    "baseline",
    [
        {
            "departments": [{"department": "Emergency"}],
            # Required key is missing.
        },
        {
            "departments": [{"department": "Emergency"}],
            "staff_by_role": None,
        },
        {
            "departments": [{"department": ""}],
            "staff_by_role": {
                "Doctor": 5,
                "Nurse": 10,
                "Support Staff": 5,
            },
        },
        {
            "departments": [{"department": None}],
            "staff_by_role": {
                "Doctor": 5,
                "Nurse": 10,
                "Support Staff": 5,
            },
        },
    ],
)



def test_optimize_workforce_rejects_malformed_baseline(
    monkeypatch,
    baseline,
):
    hospital_id = "hospital-001"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_id,
                    "department": "Emergency",
                    "forecast": 40,
                }
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value=baseline),
    )

    with pytest.raises(HTTPException) as exc:
        workforce_service.optimize_workforce(Mock(), Mock())

    assert exc.value.status_code == 422


@pytest.mark.parametrize(
    "staff_count",
    ["unknown", float("nan"), float("inf"), -1],
)
def test_solve_workforce_rejects_invalid_staff_counts(staff_count):
    with pytest.raises(HTTPException) as exc:
        _solve_workforce(
            departments=[
                {
                    "department": "Emergency",
                    "forecast_demand": 40,
                }
            ],
            staff_by_role={
                "Doctor": staff_count,
                "Nurse": 10,
                "Support Staff": 5,
            },
        )

    assert exc.value.status_code == 422



def test_optimize_workforce_keeps_hospital_staff_pools_isolated(
    monkeypatch,
):
    hospital_a = "hospital-001"
    hospital_b = "hospital-002"

    monkeypatch.setattr(
        workforce_service,
        "get_demand_forecast",
        Mock(return_value={
            "department_forecasts": [
                {
                    "hospital_id": hospital_a,
                    "department": "Emergency",
                    "forecast": 40,
                },
                {
                    "hospital_id": hospital_b,
                    "department": "Emergency",
                    "forecast": 40,
                },
            ]
        }),
    )

    monkeypatch.setattr(
        workforce_service,
        "load_hospital_baseline",
        Mock(return_value={
            "departments": [
                {
                    "department": "Emergency",
                    "department_id": "department-001",
                    "hospital_id": hospital_a,
                    "hospital_name": "Hospital A",
                    "hospital_city": "Hyderabad",
                    "role_counts": {
                        "Doctor": 1,
                        "Nurse": 2,
                        "Support Staff": 3,
                    },
                },
                {
                    "department": "Emergency",
                    "department_id": "department-002",
                    "hospital_id": hospital_b,
                    "hospital_name": "Hospital B",
                    "hospital_city": "Secunderabad",
                    "role_counts": {
                        "Doctor": 4,
                        "Nurse": 5,
                        "Support Staff": 6,
                    },
                },
            ],
            "staff_by_role": {
                "Doctor": 5,
                "Nurse": 7,
                "Support Staff": 9,
            },
        }),
    )

    result = workforce_service.optimize_workforce(
        Mock(),
        Mock(),
    )

    assert len(result["hospitals"]) == 2

    hospital_results = {
        item["hospital_id"]: item
        for item in result["hospitals"]
    }

    assert set(hospital_results) == {hospital_a, hospital_b}

    allocations_a = hospital_results[hospital_a]["allocations"]
    allocations_b = hospital_results[hospital_b]["allocations"]

    doctor_pool_a = next(
        item["available_pool"]
        for item in allocations_a
        if item["role"] == "Doctor"
    )
    doctor_pool_b = next(
        item["available_pool"]
        for item in allocations_b
        if item["role"] == "Doctor"
    )

    assert doctor_pool_a == 1
    assert doctor_pool_b == 4

    assert all(
        item["hospital_id"] == hospital_a
        for item in allocations_a
    )
    assert all(
        item["hospital_id"] == hospital_b
        for item in allocations_b
    )

    assert result["excluded_departments"] == []
