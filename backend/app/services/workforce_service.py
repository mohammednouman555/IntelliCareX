
"""Database-backed workforce optimization."""

import math

from fastapi import HTTPException
from ortools.linear_solver import pywraplp
from sqlalchemy.orm import Session

from app.core.date_window import get_historical_window

from app.services.forecasting_service import get_demand_forecast
from app.services.hospital_operations_service import (
    load_hospital_baseline,
)


def _department_match_key(name: str) -> str:
    """Normalize department names for matching forecast records."""
    normalized = " ".join(name.casefold().split())
    suffix = " - icx dev"

    if normalized.endswith(suffix):
        normalized = normalized[:-len(suffix)].strip()

    return normalized


ROLE_CONFIGURATION = {
    "Doctor": {
        "patients_per_staff": 8,
        "priority_multiplier": 1.5,
    },
    "Nurse": {
        "patients_per_staff": 4,
        "priority_multiplier": 1.2,
    },
    "Support Staff": {
        "patients_per_staff": 10,
        "priority_multiplier": 1.0,
    },
}


def _create_solver():
    solver = pywraplp.Solver.CreateSolver("SCIP")

    if solver is None:
        raise RuntimeError(
            "OR-Tools SCIP solver is unavailable."
        )

    return solver


def _solve_workforce(
    departments: list[dict],
    staff_by_role: dict[str, int],
    demand_change_percentage: float = 0,
    doctor_change: int = 0,
    nurse_change: int = 0,
) -> dict:
    if not departments:
        raise HTTPException(
            status_code=422,
            detail=(
                "No departments have valid forecast demand "
                "for workforce planning."
            ),
        )

    multiplier = 1 + demand_change_percentage / 100

    if multiplier <= 0:
        raise ValueError(
            "Demand multiplier must be positive."
        )


    if not isinstance(staff_by_role, dict):
        raise HTTPException(
            status_code=422,
            detail="Invalid staff-by-role baseline data.",
        )

    role_pools = {}

    for role in ROLE_CONFIGURATION:
        raw_count = staff_by_role.get(role, 0)

        try:
            numeric_count = float(raw_count)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid staff count for role {role}.",
            ) from None

        if (
            not math.isfinite(numeric_count)
            or numeric_count < 0
            or not numeric_count.is_integer()
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid staff count for role {role}.",
            )

        role_pools[role] = int(numeric_count)

    role_pools["Doctor"] = max(
        0,
        role_pools["Doctor"] + doctor_change,
    )
    role_pools["Nurse"] = max(
        0,
        role_pools["Nurse"] + nurse_change,
    )

    solver = _create_solver()

    allocations = {}
    shortages = {}
    requirements = {}
    department_names = []

    for index, item in enumerate(departments):
        name = item["department"]

        if name in department_names:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Duplicate department forecast found: {name}."
                ),
            )

        department_names.append(name)

        demand = float(item["forecast_demand"])

        if not math.isfinite(demand) or demand < 0:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Invalid forecast demand for department {name}."
                ),
            )

        demand *= multiplier
        priority = max(
            1.0,
            float(item.get("priority", 1.0)),
        )

        for role, config in ROLE_CONFIGURATION.items():
            required = math.ceil(
                demand / config["patients_per_staff"]
            )

            key = (name, role)

            requirements[key] = {
                "demand": demand,
                "required": required,
                "priority": (
                    priority * config["priority_multiplier"]
                ),
            }

            allocations[key] = solver.IntVar(
                0,
                required,
                f"allocated_{index}_{role}",
            )
            shortages[key] = solver.IntVar(
                0,
                required,
                f"shortage_{index}_{role}",
            )

            solver.Add(
                allocations[key] + shortages[key] == required
            )

    # Staff are treated as a shared hospital-wide pool that can
    # be reassigned between departments for this planning exercise.
    for role, pool in role_pools.items():
        solver.Add(
            sum(
                allocations[(department, role)]
                for department in department_names
            )
            <= pool
        )

    objective = solver.Objective()

    for key, requirement in requirements.items():
        objective.SetCoefficient(
            shortages[key],
            requirement["priority"] * 1000,
        )
        objective.SetCoefficient(
            allocations[key],
            1,
        )

    objective.SetMinimization()

    status = solver.Solve()

    if status not in (
        pywraplp.Solver.OPTIMAL,
        pywraplp.Solver.FEASIBLE,
    ):
        raise HTTPException(
            status_code=500,
            detail=(
                "Workforce optimization could not find a solution."
            ),
        )

    output = []
    total_required = 0
    total_allocated = 0
    total_shortage = 0

    for key, requirement in requirements.items():
        department, role = key

        allocated = int(
            round(allocations[key].solution_value())
        )
        shortage = int(
            round(shortages[key].solution_value())
        )
        required = requirement["required"]

        total_required += required
        total_allocated += allocated
        total_shortage += shortage

        output.append(
            {
                "department": department,
                "role": role,
                "forecast_demand": round(
                    requirement["demand"],
                    2,
                ),
                "required_staff": required,
                "available_pool": role_pools[role],
                "allocated_staff": allocated,
                "shortage": shortage,
            }
        )

    return {
        "summary": {
            "total_required_staff": total_required,
            "total_allocated_staff": total_allocated,
            "total_shortage": total_shortage,
            "optimization_status": (
                "Optimal"
                if status == pywraplp.Solver.OPTIMAL
                else "Feasible"
            ),
        },
        "allocations": output,
    }



def optimize_workforce(
    db: Session,
    current_user,
    reference_time=None,
) -> dict:
    """Optimize staffing independently for each hospital."""

    # Capture one UTC reference timestamp so both historical data sources
    # use identical inclusive-start/exclusive-end boundaries.
    if reference_time is None:
        _, reference_time = get_historical_window()

    forecast = get_demand_forecast(
        db,
        current_user,
        reference_time=reference_time,
    )
    baseline = load_hospital_baseline(
        db,
        current_user,
        reference_time=reference_time,
    )

    forecast_rows = forecast.get("department_forecasts", [])
    baseline_departments = baseline.get("departments", [])

    if not isinstance(forecast_rows, list):
        raise HTTPException(
            status_code=422,
            detail="Invalid department forecast data.",
        )

    if not isinstance(baseline_departments, list):
        raise HTTPException(
            status_code=422,
            detail="Invalid hospital department baseline data.",
        )

    if not baseline_departments:
        raise HTTPException(
            status_code=422,
            detail="No hospital departments are available.",
        )

    # Validate and index forecasts by hospital and department.
    forecast_by_key = {}

    for item in forecast_rows:
        if not isinstance(item, dict):
            raise HTTPException(
                status_code=422,
                detail="Invalid department forecast entry.",
            )

        hospital_id = item.get("hospital_id")
        department_name = item.get("department")
        value = item.get("forecast")

        if (
            not isinstance(hospital_id, str)
            or not hospital_id.strip()
            or not isinstance(department_name, str)
            or not department_name.strip()
            or value is None
        ):
            raise HTTPException(
                status_code=422,
                detail="The demand forecast contains an invalid department entry.",
            )

        try:
            numeric_value = float(value)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid forecast demand for {department_name}.",
            ) from None

        if not math.isfinite(numeric_value) or numeric_value < 0:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid forecast demand for {department_name}.",
            )

        key = (
            hospital_id.strip(),
            _department_match_key(department_name),
        )

        if key in forecast_by_key:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Duplicate department forecast found for "
                    f"{department_name} in hospital {hospital_id}."
                ),
            )

        forecast_by_key[key] = numeric_value

    # Validate baseline departments and separate unassigned departments.
    hospital_groups = {}
    excluded_departments = []
    baseline_keys = set()

    for item in baseline_departments:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("department"), str)
            or not item["department"].strip()
        ):
            raise HTTPException(
                status_code=422,
                detail="Invalid department entry in hospital baseline.",
            )

        department_name = item["department"].strip()
        department_id = item.get("department_id")
        hospital_id = item.get("hospital_id")

        if not isinstance(department_id, str) or not department_id.strip():
            raise HTTPException(
                status_code=422,
                detail=f"Invalid department ID for {department_name}.",
            )

        if hospital_id is None:
            excluded_departments.append({
                "department": department_name,
                "department_id": department_id,
                "reason": "Department is not assigned to a hospital.",
            })
            continue

        if not isinstance(hospital_id, str) or not hospital_id.strip():
            raise HTTPException(
                status_code=422,
                detail=f"Invalid hospital assignment for {department_name}.",
            )

        hospital_name = item.get("hospital_name")

        if not isinstance(hospital_name, str) or not hospital_name.strip():
            raise HTTPException(
                status_code=422,
                detail=f"Missing hospital name for {department_name}.",
            )

        hospital_city = item.get("hospital_city")

        if hospital_city is not None and not isinstance(hospital_city, str):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid hospital city for {department_name}.",
            )

        role_counts = item.get("role_counts")

        if not isinstance(role_counts, dict):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid role counts for {department_name}.",
            )

        key = (
            hospital_id.strip(),
            _department_match_key(department_name),
        )

        if key in baseline_keys:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Duplicate department in hospital baseline: "
                    f"{department_name}."
                ),
            )

        baseline_keys.add(key)

        if key not in forecast_by_key:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Forecast missing for {department_name} "
                    f"in hospital {hospital_id}."
                ),
            )

        hospital_group = hospital_groups.setdefault(
            hospital_id.strip(),
            {
                "hospital_id": hospital_id.strip(),
                "hospital_name": hospital_name.strip(),
                "hospital_city": hospital_city,
                "departments": [],
                "staff_by_role": {
                    role: 0 for role in ROLE_CONFIGURATION
                },
            },
        )

        if (
            hospital_group["hospital_name"] != hospital_name.strip()
            or hospital_group["hospital_city"] != hospital_city
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Inconsistent metadata for hospital {hospital_id}.",
            )

        for role in ROLE_CONFIGURATION:
            raw_count = role_counts.get(role, 0)

            try:
                numeric_count = float(raw_count)
            except (TypeError, ValueError, OverflowError):
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid {role} count for {department_name}.",
                ) from None

            if (
                not math.isfinite(numeric_count)
                or numeric_count < 0
                or not numeric_count.is_integer()
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid {role} count for {department_name}.",
                )

            hospital_group["staff_by_role"][role] += int(numeric_count)

        hospital_group["departments"].append({
            "department": department_name,
            "forecast_demand": forecast_by_key[key],
            "priority": 1.0,
        })

    if not hospital_groups:
        raise HTTPException(
            status_code=422,
            detail="No hospital-assigned departments are available for optimization.",
        )

    # Forecasts must not silently contain departments outside the baseline.
    unexpected_forecasts = sorted(
        key for key in forecast_by_key if key not in baseline_keys
    )

    if unexpected_forecasts:
        raise HTTPException(
            status_code=422,
            detail=(
                "Forecasts contain departments absent from the hospital "
                "baseline. Verify hospital and department assignments."
            ),
        )

    hospital_results = []
    combined_allocations = []

    total_required = 0
    total_allocated = 0
    total_shortage = 0
    all_optimal = True

    # Each hospital gets a separate solver and independent staff pool.
    for hospital_id in sorted(hospital_groups):
        group = hospital_groups[hospital_id]

        result = _solve_workforce(
            departments=group["departments"],
            staff_by_role=group["staff_by_role"],
        )

        hospital_allocations = []

        for allocation in result["allocations"]:
            enriched = {
                **allocation,
                "hospital_id": hospital_id,
                "hospital_name": group["hospital_name"],
                "hospital_city": group["hospital_city"],
            }

            hospital_allocations.append(enriched)
            combined_allocations.append(enriched)

        summary = result["summary"]

        total_required += summary["total_required_staff"]
        total_allocated += summary["total_allocated_staff"]
        total_shortage += summary["total_shortage"]

        if summary["optimization_status"] != "Optimal":
            all_optimal = False

        hospital_results.append({
            "hospital_id": hospital_id,
            "hospital_name": group["hospital_name"],
            "hospital_city": group["hospital_city"],
            "summary": summary,
            "allocations": hospital_allocations,
        })

    return {
        "data_source": (
            "Hospital database records and department-level "
            "historical registration estimates"
        ),
        "summary": {
            "total_required_staff": total_required,
            "total_allocated_staff": total_allocated,
            "total_shortage": total_shortage,
            "optimization_status": (
                "Optimal" if all_optimal else "Non-optimal"
            ),
        },
        "allocations": combined_allocations,
        "hospitals": hospital_results,
        "excluded_departments": excluded_departments,
    }


def optimize_scenario_workforce(
    demand_change_percentage: float,
    doctor_change: int,
    nurse_change: int,
    baseline: dict,
) -> dict:
    """Recalculate staffing needs against a shared scenario baseline."""

    departments = [
        {
            "department": item["department"],
            "forecast_demand": float(item["forecast_demand"]),
            "priority": 1.0,
        }
        for item in baseline["departments"]
    ]

    result = _solve_workforce(
        departments=departments,
        staff_by_role=baseline["staff_by_role"],
        demand_change_percentage=demand_change_percentage,
        doctor_change=doctor_change,
        nurse_change=nurse_change,
    )

    # ScenarioResponse requires the total size of the adjusted,
    # hospital-wide staff pool. Calculate it from the baseline role pools
    # after applying the requested doctor/nurse changes, matching the
    # same pool adjustments used by _solve_workforce().
    adjusted_staff_pool = {
        role: max(0, int(baseline["staff_by_role"].get(role, 0)))
        for role in ROLE_CONFIGURATION
    }
    adjusted_staff_pool["Doctor"] = max(
        0,
        adjusted_staff_pool["Doctor"] + doctor_change,
    )
    adjusted_staff_pool["Nurse"] = max(
        0,
        adjusted_staff_pool["Nurse"] + nurse_change,
    )

    result["summary"]["total_available_staff"] = sum(
        adjusted_staff_pool.values()
    )

    return {
        "data_source": (
            "Hospital database baseline; scenario staffing "
            "requirements are estimates"
        ),
        **result,
    }
