
import pytest

from app.services.digital_twin_service import (
    _baseline_configurations,
    _run_simulation,
    run_digital_twin,
)


def make_baseline():
    return {
        "departments": [
            {
                "department": "Emergency",
                "configuration": {
                    "arrival_rate": 0.5,
                    "service_minutes": 20,
                    "resources": 3,
                },
            },
            {
                "department": "Outpatient",
                "configuration": {
                    "arrival_rate": 0,
                    "service_minutes": 20,
                    "resources": 2,
                },
            },
        ]
    }


def test_baseline_configurations_preserve_departments():
    configurations = _baseline_configurations(make_baseline())

    assert set(configurations) == {"Emergency", "Outpatient"}
    assert configurations["Emergency"]["resources"] == 3
    assert configurations["Outpatient"]["arrival_rate"] == 0


def test_baseline_rejects_empty_input():
    with pytest.raises(ValueError):
        _baseline_configurations({})


@pytest.mark.parametrize(
    "configuration",
    [
        {"arrival_rate": -1, "service_minutes": 20, "resources": 2},
        {"arrival_rate": 1, "service_minutes": 0, "resources": 2},
        {"arrival_rate": 1, "service_minutes": 20, "resources": 0},
    ],
)
def test_baseline_rejects_invalid_simulation_values(configuration):
    baseline = {
        "departments": [
            {"department": "Emergency", "configuration": configuration}
        ]
    }

    with pytest.raises(ValueError):
        _baseline_configurations(baseline)


def test_simulation_is_repeatable():
    configurations = _baseline_configurations(make_baseline())

    first = _run_simulation(configurations, 24)
    second = _run_simulation(configurations, 24)

    assert first == second


def test_zero_arrival_department_remains_in_results():
    result = run_digital_twin(make_baseline())

    outpatient = next(
        item for item in result["departments"]
        if item["department"] == "Outpatient"
    )

    assert outpatient["patients_arrived"] == 0
    assert outpatient["patients_completed"] == 0
    assert outpatient["average_wait_minutes"] == 0


def test_simulation_summary_matches_department_totals():
    result = run_digital_twin(make_baseline())

    assert result["summary"]["total_patients_arrived"] == sum(
        item["patients_arrived"] for item in result["departments"]
    )
    assert result["summary"]["total_patients_completed"] == sum(
        item["patients_completed"] for item in result["departments"]
    )
    assert result["data_source"]
    assert result["simulation_engine"] == "SimPy discrete-event simulation"


def test_digital_twin_reports_simulation_assumptions():
    result = run_digital_twin(make_baseline())

    assert result["simulation_assumptions"]["service_minutes_per_patient"] == 20
    assert "not measured clinical data" in result["simulation_assumptions"]["service_time_basis"]
