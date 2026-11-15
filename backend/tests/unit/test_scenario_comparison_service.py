
import pytest

from app.services.scenario_comparison_service import compare_scenarios


def make_scenario(name, demand=0, doctors=0, nurses=0, duration=24):
    return {
        "name": name,
        "demand_change_percentage": demand,
        "doctor_change": doctors,
        "nurse_change": nurses,
        "simulation_duration_hours": duration,
    }


def make_result(risk, wait, shortage, arrived=100, completed=90):
    return {
        "summary": {
            "total_patients_arrived": arrived,
            "total_patients_completed": completed,
            "average_wait_minutes": wait,
            "overall_resource_utilization_percentage": 75.0,
        },
        "workforce_plan": {
            "summary": {"total_shortage": shortage}
        },
        "decision_analysis": {
            "risk_level": "High" if risk >= 7 else "Low",
            "risk_score": risk,
        },
    }


@pytest.fixture
def baseline():
    return {
        "departments": [
            {
                "department": "Emergency",
                "configuration": {
                    "arrival_rate": 0.5,
                    "service_minutes": 20,
                    "resources": 3,
                },
            }
        ]
    }


def test_rejects_empty_scenarios(baseline):
    with pytest.raises(ValueError, match="At least one scenario"):
        compare_scenarios([], baseline)


def test_rejects_missing_baseline():
    with pytest.raises(ValueError, match="valid hospital baseline"):
        compare_scenarios([make_scenario("Normal")], {})


def test_compares_scenarios_and_selects_best_and_worst(
    baseline, monkeypatch
):
    results = {
        "Normal": make_result(risk=3, wait=10, shortage=1),
        "High Demand": make_result(risk=8, wait=30, shortage=5),
    }
    calls = []

    def fake_run_scenario(**kwargs):
        calls.append(kwargs)
        name = (
            "High Demand"
            if kwargs["demand_change_percentage"] == 50
            else "Normal"
        )
        return results[name]

    monkeypatch.setattr(
        "app.services.scenario_comparison_service.run_scenario",
        fake_run_scenario,
    )

    scenarios = [
        make_scenario("Normal"),
        make_scenario("High Demand", demand=50, doctors=-1, nurses=2),
    ]

    result = compare_scenarios(scenarios, baseline)

    assert len(result["scenarios"]) == 2
    assert result["best_scenario"] == "Normal"
    assert result["worst_scenario"] == "High Demand"
    assert result["scenarios"][0]["patients_arrived"] == 100
    assert result["scenarios"][1]["staffing_shortage"] == 5
    assert calls[0]["baseline"] is baseline
    assert calls[1]["baseline"] is baseline
    assert calls[1]["demand_change_percentage"] == 50
    assert calls[1]["doctor_change"] == -1
    assert calls[1]["nurse_change"] == 2
    assert calls[1]["simulation_duration_hours"] == 24


def test_ranking_uses_wait_then_shortage_to_break_ties(
    baseline, monkeypatch
):
    results = {
        "A": make_result(risk=5, wait=20, shortage=1),
        "B": make_result(risk=5, wait=10, shortage=3),
        "C": make_result(risk=5, wait=10, shortage=1),
    }

    def fake_run_scenario(**kwargs):
        return results[kwargs["scenario_name"]]

    # The service does not pass scenario_name to run_scenario.
    # Use demand values to identify scenarios instead.
    results_by_demand = {0: results["A"], 10: results["B"], 20: results["C"]}

    def fake_run_scenario(**kwargs):
        return results_by_demand[kwargs["demand_change_percentage"]]

    monkeypatch.setattr(
        "app.services.scenario_comparison_service.run_scenario",
        fake_run_scenario,
    )

    scenarios = [
        make_scenario("A", demand=0),
        make_scenario("B", demand=10),
        make_scenario("C", demand=20),
    ]

    result = compare_scenarios(scenarios, baseline)

    assert result["best_scenario"] == "C"
    assert result["worst_scenario"] == "A"


def test_reports_simulated_data_source(baseline, monkeypatch):
    monkeypatch.setattr(
        "app.services.scenario_comparison_service.run_scenario",
        lambda **kwargs: make_result(2, 5, 0),
    )

    result = compare_scenarios([make_scenario("Normal")], baseline)

    assert "simulated estimates" in result["data_source"]
