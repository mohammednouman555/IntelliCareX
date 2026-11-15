
"""Compare scenarios using one shared hospital baseline."""

from app.services.digital_twin_service import run_scenario


def compare_scenarios(
    scenarios: list[dict],
    baseline: dict,
) -> dict:
    if not scenarios:
        raise ValueError("At least one scenario is required.")

    if not baseline or not baseline.get("departments"):
        raise ValueError(
            "A valid hospital baseline is required."
        )

    comparison = []

    for scenario in scenarios:
        result = run_scenario(
            baseline=baseline,
            demand_change_percentage=float(
                scenario["demand_change_percentage"]
            ),
            doctor_change=int(scenario["doctor_change"]),
            nurse_change=int(scenario["nurse_change"]),
            simulation_duration_hours=int(
                scenario.get("simulation_duration_hours", 24)
            ),
        )

        summary = result["summary"]
        workforce = result["workforce_plan"]["summary"]
        decision = result["decision_analysis"]

        comparison.append(
            {
                "scenario_name": scenario["name"],
                "demand_change_percentage": scenario[
                    "demand_change_percentage"
                ],
                "doctor_change": scenario["doctor_change"],
                "nurse_change": scenario["nurse_change"],
                "patients_arrived": summary[
                    "total_patients_arrived"
                ],
                "patients_completed": summary[
                    "total_patients_completed"
                ],
                "average_wait_minutes": summary[
                    "average_wait_minutes"
                ],
                "resource_utilization_percentage": summary[
                    "overall_resource_utilization_percentage"
                ],
                "staffing_shortage": workforce[
                    "total_shortage"
                ],
                "risk_level": decision["risk_level"],
                "risk_score": decision["risk_score"],
            }
        )

    best = min(
        comparison,
        key=lambda item: (
            item["risk_score"],
            item["average_wait_minutes"],
            item["staffing_shortage"],
        ),
    )

    worst = max(
        comparison,
        key=lambda item: (
            item["risk_score"],
            item["average_wait_minutes"],
            item["staffing_shortage"],
        ),
    )

    return {
        "data_source": (
            "Hospital database baseline; scenario results "
            "are simulated estimates"
        ),
        "scenarios": comparison,
        "best_scenario": best["scenario_name"],
        "worst_scenario": worst["scenario_name"],
    }
