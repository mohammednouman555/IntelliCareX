from fastapi import HTTPException
from app.core.date_window import get_historical_window
from sqlalchemy.orm import Session

from app.services.hospital_operations_service import (
    load_hospital_baseline,
)

from app.services.digital_twin_service import (
    run_digital_twin,
)

from app.services.explainability_service import (
    get_demand_explanations,
)

from app.services.forecasting_service import (
    get_demand_forecast,
)

from app.services.workforce_service import (
    optimize_workforce,
)

def _department_match_key(name: str) -> str:
    """Normalize department names for cross-service matching."""
    normalized = " ".join(name.casefold().split())
    suffix = " - icx dev"

    if normalized.endswith(suffix):
        normalized = normalized[:-len(suffix)].strip()

    return normalized


def _risk_level(
    shortage: int,
    wait_minutes: float,
    utilization: float,
) -> str:

    if (
        shortage >= 3
        or wait_minutes >= 15
        or utilization >= 80
    ):
        return "High"

    if (
        shortage > 0
        or wait_minutes >= 5
        or utilization >= 60
    ):
        return "Medium"

    return "Low"


def _build_recommendations(
    workforce: dict,
    digital_twin: dict,
    departments: list[dict],
) -> list[dict]:

    recommendations = []

    total_shortage = workforce[
        "summary"
    ]["total_shortage"]

    if total_shortage > 0:

        highest_shortage = max(
            workforce["allocations"],
            key=lambda item: item["shortage"],
        )

        recommendations.append(
            {
                "priority": "High",
                "title": "Address staffing shortage",
                "description": (
                    f'{total_shortage} staff positions '
                    "remain uncovered by the current "
                    "planning pool. Prioritize the department "
                    "with the largest staffing gap."
                ),
                "department": (
                    highest_shortage["department"]
                ),
            }
        )

    highest_wait = max(
        departments,
        key=lambda item: item[
            "average_wait_minutes"
        ],
    )

    if (
        highest_wait["average_wait_minutes"]
        >= 5
    ):

        recommendations.append(
            {
                "priority": "Medium",
                "title": "Reduce patient waiting time",
                "description": (
                    f'Average simulated waiting time is '
                    f'{highest_wait["average_wait_minutes"]} '
                    "minutes in the department with the "
                    "highest simulated wait."
                ),
                "department": (
                    highest_wait["department"]
                ),
            }
        )
    else:

        recommendations.append(
            {
                "priority": "Low",
                "title": "Patient flow is stable",
                "description": (
                    "The digital twin reports low average "
                    "waiting times across the simulated "
                    "departments."
                ),
                "department": None,
            }
        )

    highest_utilization = max(
        departments,
        key=lambda item: item[
            "resource_utilization_percentage"
        ],
    )

    if (
        highest_utilization[
            "resource_utilization_percentage"
        ]
        >= 60
    ):

        recommendations.append(
            {
                "priority": "Medium",
                "title": "Monitor resource utilization",
                "description": (
                    f'{highest_utilization["department"]} '
                    "has the highest simulated resource "
                    "utilization and should be monitored "
                    "during demand peaks."
                ),
                "department": (
                    highest_utilization["department"]
                ),
            }
        )

    else:

        recommendations.append(
            {
                "priority": "Low",
                "title": "Resource capacity available",
                "description": (
                    "The digital twin indicates that "
                    "simulated resource utilization remains "
                    "below the defined monitoring threshold."
                ),
                "department": None,
            }
        )

    return recommendations


def get_decision_support(
    db: Session,
    current_user,
) -> dict:

    _, reference_time = get_historical_window()

    forecast = get_demand_forecast(
        db,
        current_user,
        reference_time=reference_time,
    )

    workforce = optimize_workforce(
        db,
        current_user,
        reference_time=reference_time,
    )

    baseline = load_hospital_baseline(
        db,
        current_user,
        reference_time=reference_time,
    )

    digital_twin = run_digital_twin(
        baseline=baseline,
    )

    explainability = get_demand_explanations(
        db,
        current_user,
        reference_time=reference_time,
    )

    if forecast.get("total_forecast_patients") is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Decision Support requires sufficient patient-registration "
                "history to produce a demand forecast."
            ),
        )
    if not forecast.get("department_forecasts"):
        raise HTTPException(
            status_code=422,
            detail=(
                "Decision Support could not find department-level patient "
                "history for the authenticated hospital."
            ),
        )

    workforce_allocations = (
        workforce["allocations"]
    )

    twin_departments = {}

    for item in digital_twin["departments"]:
        key = _department_match_key(item["department"])

        if key in twin_departments:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Ambiguous Digital Twin department names "
                    "prevent reliable Decision Support analysis."
                ),
            )

        twin_departments[key] = item

    forecast_departments = {}

    for item in forecast["department_forecasts"]:
        key = _department_match_key(item["department"])

        if key in forecast_departments:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Ambiguous forecast department names "
                    "prevent reliable Decision Support analysis."
                ),
            )

        forecast_departments[key] = item

    departments = []

    for department_key, forecast_item in forecast_departments.items():
        department = forecast_item["department"]

        forecast_value = forecast_item["forecast"]

        shortage = sum(
            item["shortage"]
            for item in workforce_allocations
            if _department_match_key(item["department"])
            == department_key
        )

        twin_data = twin_departments.get(department_key)

        if twin_data is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Digital Twin results are missing for "
                    f"department '{department}'. "
                    "Decision Support cannot calculate "
                    "a reliable risk level."
                ),
            )

        wait_minutes = float(
            twin_data[
                "average_wait_minutes"
            ]
        )

        utilization = float(
            twin_data[
                "resource_utilization_percentage"
            ]
        )

        departments.append(
            {
                "department": department,
                "forecast_demand": round(
                    forecast_value,
                    2,
                ),
                "staffing_shortage": shortage,
                "average_wait_minutes": round(
                    wait_minutes,
                    2,
                ),
                "resource_utilization_percentage": round(
                    utilization,
                    2,
                ),
                "risk_level": _risk_level(
                    shortage,
                    wait_minutes,
                    utilization,
                ),
            }
        )

    total_shortage = workforce[
        "summary"
    ]["total_shortage"]

    average_wait = digital_twin[
        "summary"
    ]["average_wait_minutes"]

    utilization = digital_twin[
        "summary"
    ][
        "overall_resource_utilization_percentage"
    ]

    if total_shortage >= 10:
        overall_status = "Attention Required"
    elif (
        average_wait >= 10
        or utilization >= 70
    ):
        overall_status = "Monitor"
    else:
        overall_status = "Stable"

    summary = [
        {
            "name": "Forecast Patients",
            "value": round(
                forecast[
                    "total_forecast_patients"
                ],
                2,
            ),
            "unit": "patients",
            "status": "Forecast",
        },
        {
            "name": "Staffing Shortage",
            "value": total_shortage,
            "unit": "staff",
            "status": (
                "Attention"
                if total_shortage > 0
                else "Stable"
            ),
        },
        {
            "name": "Average Waiting",
            "value": round(
                average_wait,
                2,
            ),
            "unit": "minutes",
            "status": (
                "Monitor"
                if average_wait >= 10
                else "Stable"
            ),
        },
        {
            "name": "Resource Utilization",
            "value": round(
                utilization,
                2,
            ),
            "unit": "%",
            "status": (
                "Monitor"
                if utilization >= 70
                else "Stable"
            ),
        },
    ]

    recommendations = _build_recommendations(
        workforce,
        digital_twin,
        departments,
    )

    forecast_dates = [
        item.get("date")
        for item in forecast.get("forecast_data", [])
        if item.get("date")
    ]
    forecast_period_start = min(forecast_dates) if forecast_dates else None
    forecast_period_end = max(forecast_dates) if forecast_dates else None

    return {
        "data_source": (
            "PostgreSQL hospital records with "
            "simulated Digital Twin estimates"
        ),
        "forecast_horizon_days": int(forecast.get("forecast_horizon_days") or 0),
        "forecast_period_start": forecast_period_start,
        "forecast_period_end": forecast_period_end,
        "overall_status": overall_status,
        "summary": summary,
        "recommendations": recommendations,
        "departments": departments,
        "unassigned_forecast_patients": round(
            float(forecast.get("unassigned_forecast_patients") or 0.0),
            2,
        ),
        "forecast_allocation_method": forecast.get(
            "forecast_allocation_method",
            "",
        ),
        "patient_registration_history": forecast.get(
            "historical_data", []
        ),
        "patient_registration_forecast": forecast.get(
            "forecast_data", []
        ),
        "explainability_model": (
            explainability[
                "summary"
            ]["model"]
        ),
        "explainability_method": (
            explainability[
                "summary"
            ]["explanation_method"]
        ),
        "explainability_feature_importance": explainability[
            "summary"
        ].get("feature_importance", []),
        "explainability_forecast_explanations": explainability.get(
            "forecast_explanations", []
        ),
    }