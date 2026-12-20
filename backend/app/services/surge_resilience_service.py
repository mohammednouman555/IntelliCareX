from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.admission import Admission
from app.db.models.appointment import Appointment
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.db.models.hospital import Hospital
from app.db.models.patient import Patient
from app.db.models.simulation import SimulationRun
from app.db.models.simulation_operations import (
    SimulationAdmissionRecord,
    SimulationAppointmentRecord,
    SimulationBedState,
    SimulationPatientRecord,
    SimulationStaffShiftRecord,
)
from app.db.models.staff import Staff
from app.db.models.surge_resilience import (
    NetworkSurgeAssessment,
    NetworkSurgeDecision,
    NetworkSurgeRecommendation,
)
from app.repositories.surge_resilience_repository import (
    SurgeResilienceRepository,
)
from app.schemas.simulation import SimulationStatus
from app.schemas.surge_resilience import (
    NetworkSurgeAssessmentCreate,
    RecommendationDecisionRequest,
    RecommendationResolveRequest,
    RecommendationReviewRequest,
    RecoveryMonitorRequest,
)
from app.services.decision_support_service import get_decision_support
from app.services.forecasting_service import get_demand_forecast
from app.services.hospital_operations_service import load_hospital_baseline
from app.services.scenario_comparison_service import compare_scenarios


MAX_ASSESSMENT_HOSPITALS = 12
HIGH_OCCUPANCY_PERCENT = 90.0
MEDIUM_OCCUPANCY_PERCENT = 80.0
READ_ROLES = {"Admin", "HospitalAdmin", "Doctor", "Nurse"}
MANAGE_ROLES = {"Admin", "HospitalAdmin"}
SEVERITY_RANK = {"unknown": -1, "low": 0, "medium": 1, "high": 2}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_text(value: Any) -> str:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "value"):
        return str(value.value)
    return str(value)


def _normalize_label(value: str) -> str:
    return " ".join(value.casefold().split())


def classify_observed_pressure(
    occupied_beds: int,
    total_beds: int,
    *,
    high_threshold: float = HIGH_OCCUPANCY_PERCENT,
    medium_threshold: float = MEDIUM_OCCUPANCY_PERCENT,
) -> str:
    if total_beds <= 0:
        return "unknown"
    occupancy = occupied_beds / total_beds * 100
    if occupancy >= high_threshold:
        return "high"
    if occupancy >= medium_threshold:
        return "medium"
    return "low"


def classify_recovery(
    baseline_severity: str, current_severity: str
) -> str:
    baseline_rank = SEVERITY_RANK.get(baseline_severity, -1)
    current_rank = SEVERITY_RANK.get(current_severity, -1)
    if baseline_rank < 0 or current_rank < 0:
        return "insufficient_data"
    if current_rank > baseline_rank:
        return "deteriorating"
    if current_rank < baseline_rank:
        return "recovered" if current_severity == "low" else "improving"
    if current_severity == "low":
        return "stable"
    return "unresolved"


def _recommendation_trigger_source(payload: dict) -> str:
    source = payload.get("trigger_source")
    if source in {"operational", "model", "combined", "unknown"}:
        return source

    observed = payload.get("baseline_observed_pressure_severity")
    model = payload.get("baseline_model_pressure_severity")
    if model is None:
        model = next(
            (
                signal.get("severity")
                for signal in payload.get("evidence", {}).get(
                    "risk_signals", []
                )
                if signal.get("type") == "forecast_and_digital_twin_screen"
            ),
            "unknown",
        )
    sources = []
    if observed in {"medium", "high"}:
        sources.append("operational")
    if model in {"medium", "high"}:
        sources.append("model")
    if len(sources) == 2:
        return "combined"
    return sources[0] if sources else "unknown"


def _parse_aware_datetime(value: Any) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime) or value.tzinfo is None:
        return None
    return value.astimezone(timezone.utc)


def _snapshot_observation_time(snapshot) -> datetime | None:
    metrics = snapshot.metrics or {}
    return _parse_aware_datetime(
        metrics.get("observed_at")
        or metrics.get("as_of")
        or snapshot.created_at
    )


def _snapshot_evidence_time(snapshot) -> datetime | None:
    metrics = snapshot.metrics or {}
    return _parse_aware_datetime(
        metrics.get("evidence_as_of")
        or metrics.get("as_of")
        or snapshot.created_at
    )


def _recovery_eligibility(
    payload: dict,
    snapshots: list,
    *,
    minimum_interval_seconds: int,
) -> dict:
    trigger_source = _recommendation_trigger_source(payload)
    evidence_source = (
        trigger_source if trigger_source != "unknown" else "unavailable"
    )
    base = {
        "status": "pending",
        "trigger_source": trigger_source,
        "evidence_source": evidence_source,
        "qualifying_observations": 0,
        "required_observations": 2,
        "minimum_interval_seconds": minimum_interval_seconds,
        "next_eligible_at": None,
        "reason": "No qualifying recovery observations are recorded.",
    }
    if trigger_source == "unknown":
        return {
            **base,
            "status": "unavailable",
            "reason": "The recommendation has no comparable trigger baseline.",
        }

    target_hospital_id = payload.get("target_hospital_id")
    matching = [
        snapshot
        for snapshot in snapshots
        if snapshot.source == trigger_source
    ]
    if any(
        (snapshot.metrics or {}).get("hospital_id") != target_hospital_id
        for snapshot in matching
    ):
        return {
            **base,
            "status": "unavailable",
            "reason": "A recovery observation is outside the target hospital scope.",
        }

    ordered = sorted(
        matching,
        key=lambda item: (
            _snapshot_observation_time(item) or datetime.min.replace(
                tzinfo=timezone.utc
            ),
            str(item.id),
        ),
    )
    previous_observed_at = None
    previous_evidence_at = None
    count = 0
    last_qualifying_at = None
    latest_reason = base["reason"]
    latest_unavailable = False

    for snapshot in ordered:
        observed_at = _snapshot_observation_time(snapshot)
        evidence_at = _snapshot_evidence_time(snapshot)
        if observed_at is None or evidence_at is None:
            latest_unavailable = True
            latest_reason = "A recovery observation has no valid timezone-aware timestamp."
            count = 0
            last_qualifying_at = None
            continue
        if (
            previous_observed_at
            and observed_at <= previous_observed_at
        ) or (
            previous_evidence_at
            and evidence_at <= previous_evidence_at
        ):
            return {
                **base,
                "status": "unavailable",
                "reason": "Recovery observations are out of order.",
            }
        previous_observed_at = observed_at
        previous_evidence_at = evidence_at

        comparison = snapshot.comparison or {}
        qualifies = comparison.get("qualifies") is True
        if comparison.get("recovery_state") == "unavailable":
            latest_unavailable = True
            latest_reason = comparison.get(
                "reason",
                "Comparable recovery evidence is unavailable.",
            )
            count = 0
            last_qualifying_at = None
            continue
        latest_unavailable = False
        latest_reason = comparison.get(
            "reason",
            "Current evidence does not show lower pressure than the baseline.",
        )
        if not qualifies:
            count = 0
            last_qualifying_at = None
            continue
        if last_qualifying_at is None:
            count = 1
            last_qualifying_at = evidence_at
            continue
        if (
            evidence_at - last_qualifying_at
        ).total_seconds() >= minimum_interval_seconds:
            count += 1
            last_qualifying_at = evidence_at

    base["qualifying_observations"] = min(count, 2)
    if count >= 2:
        base["status"] = "verified"
        base["reason"] = (
            "Two comparable recovery observations meet the configured "
            "minimum time separation."
        )
        return base

    if latest_unavailable:
        base["status"] = "unavailable"
        base["reason"] = latest_reason
        return base

    if count == 1 and last_qualifying_at is not None:
        base["next_eligible_at"] = (
            last_qualifying_at
            + timedelta(seconds=minimum_interval_seconds)
        ).isoformat()
        base["reason"] = (
            "One qualifying observation is recorded; another comparable "
            "observation is required after the minimum interval."
        )
    elif matching:
        base["reason"] = latest_reason
    return base


def validate_recommendation_transition(
    current_status: str, action: str
) -> str:
    transitions = {
        ("generated", "review"): "under_review",
        ("under_review", "approve"): "approved",
        ("under_review", "reject"): "rejected",
        ("generated", "cancel"): "cancelled",
        ("under_review", "cancel"): "cancelled",
        ("approved", "cancel"): "cancelled",
        ("monitoring", "cancel"): "cancelled",
        ("approved", "monitor"): "monitoring",
        ("monitoring", "monitor"): "monitoring",
        ("monitoring", "resolve"): "resolved",
    }
    try:
        return transitions[(current_status, action)]
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Action '{action}' is not allowed while the recommendation "
                f"is '{current_status}'."
            ),
        ) from exc


def _load_operational_snapshots(
    db: Session,
    hospital_ids: list[UUID],
    data_as_of: datetime,
) -> dict[UUID, dict]:
    hospitals = list(
        db.execute(
            select(Hospital.id, Hospital.name, Hospital.city).where(
                Hospital.id.in_(hospital_ids)
            )
        ).all()
    )
    snapshots = {
        hospital_id: {
            "hospital_id": str(hospital_id),
            "name": name,
            "city": city,
            "departments": [],
            "current": {},
        }
        for hospital_id, name, city in hospitals
    }
    if not snapshots:
        return snapshots

    department_rows = list(
        db.execute(
            select(
                Department.id,
                Department.hospital_id,
                Department.name,
                Department.code,
                Department.capacity,
            )
            .where(Department.hospital_id.in_(hospital_ids))
            .order_by(Department.name)
        ).all()
    )
    department_data: dict[UUID, dict] = {}
    departments_by_hospital: dict[UUID, list[dict]] = {
        hospital_id: [] for hospital_id in hospital_ids
    }
    for department_id, hospital_id, name, code, capacity in department_rows:
        item = {
            "department_id": str(department_id),
            "name": name,
            "code": code,
            "configured_capacity": max(0, int(capacity or 0)),
            "total_beds": 0,
            "available_beds": 0,
            "occupied_beds": 0,
            "other_bed_states": 0,
            "active_admissions": 0,
            "active_staff": 0,
            "active_staff_by_role": {},
            "upcoming_scheduled_appointments": 0,
            "department_capacity_remaining": 0,
            "potential_receiving_beds": 0,
            "occupancy_percentage": None,
            "capacity_utilization_percentage": None,
            "bed_admission_consistent": None,
        }
        department_data[department_id] = item
        if hospital_id in departments_by_hospital:
            departments_by_hospital[hospital_id].append(item)

    department_ids = list(department_data)
    if department_ids:
        bed_rows = db.execute(
            select(
                Bed.department_id,
                func.count(Bed.id),
                func.sum(
                    case(
                        (
                            func.lower(func.trim(Bed.status)) == "available",
                            1,
                        ),
                        else_=0,
                    )
                ),
                func.sum(
                    case(
                        (
                            func.lower(func.trim(Bed.status)) == "occupied",
                            1,
                        ),
                        else_=0,
                    )
                ),
            )
            .where(Bed.department_id.in_(department_ids))
            .group_by(Bed.department_id)
        ).all()
        for department_id, total, available, occupied in bed_rows:
            item = department_data[department_id]
            item["total_beds"] = int(total or 0)
            item["available_beds"] = int(available or 0)
            item["occupied_beds"] = int(occupied or 0)
            item["other_bed_states"] = (
                item["total_beds"]
                - item["available_beds"]
                - item["occupied_beds"]
            )

        admission_rows = db.execute(
            select(Bed.department_id, func.count(Admission.id))
            .join(Bed, Admission.bed_id == Bed.id)
            .where(
                Bed.department_id.in_(department_ids),
                func.lower(func.trim(Admission.status)) == "admitted",
                Admission.discharge_time.is_(None),
            )
            .group_by(Bed.department_id)
        ).all()
        for department_id, count in admission_rows:
            department_data[department_id]["active_admissions"] = int(
                count or 0
            )

        staff_rows = db.execute(
            select(
                Staff.department_id,
                func.lower(func.trim(Staff.role)),
                func.count(Staff.id),
            )
            .where(
                Staff.department_id.in_(department_ids),
                func.lower(func.trim(Staff.status)) == "active",
            )
            .group_by(
                Staff.department_id,
                func.lower(func.trim(Staff.role)),
            )
        ).all()
        for department_id, role, count in staff_rows:
            item = department_data[department_id]
            item["active_staff_by_role"][role] = int(count or 0)
            item["active_staff"] += int(count or 0)

        appointment_rows = db.execute(
            select(Appointment.department_id, func.count(Appointment.id))
            .join(Department, Appointment.department_id == Department.id)
            .where(
                Department.hospital_id.in_(hospital_ids),
                func.lower(func.trim(Appointment.status)) == "scheduled",
                Appointment.appointment_time >= data_as_of,
                Appointment.appointment_time
                < data_as_of + timedelta(days=7),
            )
            .group_by(Appointment.department_id)
        ).all()
        for department_id, count in appointment_rows:
            if department_id in department_data:
                department_data[department_id][
                    "upcoming_scheduled_appointments"
                ] = int(count or 0)

        for item in department_data.values():
            capacity = item["configured_capacity"]
            admissions = item["active_admissions"]
            item["department_capacity_remaining"] = max(
                0, capacity - admissions
            )
            item["potential_receiving_beds"] = min(
                item["available_beds"],
                item["department_capacity_remaining"],
            )
            if item["total_beds"]:
                item["occupancy_percentage"] = round(
                    item["occupied_beds"] / item["total_beds"] * 100, 2
                )
            if capacity:
                item["capacity_utilization_percentage"] = round(
                    admissions / capacity * 100, 2
                )
            item["bed_admission_consistent"] = (
                item["occupied_beds"] == admissions
            )

    recent_patient_rows = db.execute(
        select(Patient.hospital_id, func.count(Patient.id))
        .where(
            Patient.hospital_id.in_(hospital_ids),
            Patient.created_at >= data_as_of - timedelta(hours=24),
            Patient.created_at <= data_as_of,
        )
        .group_by(Patient.hospital_id)
    ).all()
    recent_patients = {
        hospital_id: int(count or 0)
        for hospital_id, count in recent_patient_rows
    }

    for hospital_id, snapshot in snapshots.items():
        departments = departments_by_hospital.get(hospital_id, [])
        total_beds = sum(item["total_beds"] for item in departments)
        available_beds = sum(item["available_beds"] for item in departments)
        occupied_beds = sum(item["occupied_beds"] for item in departments)
        active_admissions = sum(
            item["active_admissions"] for item in departments
        )
        capacity = sum(
            item["configured_capacity"] for item in departments
        )
        active_staff = sum(item["active_staff"] for item in departments)
        snapshot["departments"] = departments
        snapshot["current"] = {
            "total_beds": total_beds,
            "available_beds": available_beds,
            "occupied_beds": occupied_beds,
            "other_bed_states": max(
                0, total_beds - available_beds - occupied_beds
            ),
            "active_admissions": active_admissions,
            "configured_department_capacity": capacity,
            "department_capacity_remaining": max(
                0, capacity - active_admissions
            ),
            "potential_receiving_beds": sum(
                item["potential_receiving_beds"] for item in departments
            ),
            "active_staff": active_staff,
            "recent_patient_registrations_24h": recent_patients.get(
                hospital_id, 0
            ),
            "bed_admission_consistent": all(
                item["bed_admission_consistent"] is True
                for item in departments
            )
            if departments
            else None,
            "occupancy_percentage": (
                round(occupied_beds / total_beds * 100, 2)
                if total_beds
                else None
            ),
        }
    return snapshots


def _load_simulation_snapshots(
    db: Session,
    hospital_ids: list[UUID],
    selected_run_ids: dict[UUID, UUID] | None = None,
) -> dict[UUID, dict | None]:
    if selected_run_ids:
        run_rows = list(
            db.scalars(
                select(SimulationRun).where(
                    SimulationRun.hospital_id.in_(hospital_ids),
                    SimulationRun.id.in_(list(selected_run_ids.values())),
                )
            ).all()
        )
        latest_by_hospital = {
            run.hospital_id: run
            for run in run_rows
            if selected_run_ids.get(run.hospital_id) == run.id
        }
    else:
        run_rows = list(
            db.scalars(
                select(SimulationRun)
                .where(
                    SimulationRun.hospital_id.in_(hospital_ids),
                    SimulationRun.status.in_(
                        (
                            SimulationStatus.RUNNING,
                            SimulationStatus.PAUSED,
                            SimulationStatus.COMPLETED,
                        )
                    ),
                )
                .order_by(
                    case(
                        (SimulationRun.status == SimulationStatus.RUNNING, 0),
                        (SimulationRun.status == SimulationStatus.PAUSED, 1),
                        else_=2,
                    ),
                    SimulationRun.created_at.desc(),
                )
            ).all()
        )
        latest_by_hospital: dict[UUID, SimulationRun] = {}
        for run in run_rows:
            latest_by_hospital.setdefault(run.hospital_id, run)

    result: dict[UUID, dict | None] = {
        hospital_id: None for hospital_id in hospital_ids
    }
    if not latest_by_hospital:
        return result
    run_ids = [run.id for run in latest_by_hospital.values()]

    patient_rows = db.execute(
        select(
            SimulationPatientRecord.run_id,
            func.count(SimulationPatientRecord.id),
            func.sum(
                case(
                    (
                        func.lower(SimulationPatientRecord.status).like(
                            "%emergency%"
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .where(
            SimulationPatientRecord.run_id.in_(run_ids),
            SimulationPatientRecord.hospital_id.in_(hospital_ids),
        )
        .group_by(SimulationPatientRecord.run_id)
    ).all()
    patients = {
        run_id: {
            "total": int(total or 0),
            "emergency_status_records": int(emergency or 0),
        }
        for run_id, total, emergency in patient_rows
    }

    admission_rows = db.execute(
        select(
            SimulationAdmissionRecord.run_id,
            func.sum(
                case(
                    (
                        (func.lower(SimulationAdmissionRecord.status)
                         == "admitted")
                        & SimulationAdmissionRecord.discharge_time.is_(None),
                        1,
                    ),
                    else_=0,
                )
            ),
            func.sum(
                case(
                    (
                        func.lower(SimulationAdmissionRecord.status)
                        == "discharged",
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .where(
            SimulationAdmissionRecord.run_id.in_(run_ids),
            SimulationAdmissionRecord.hospital_id.in_(hospital_ids),
        )
        .group_by(SimulationAdmissionRecord.run_id)
    ).all()
    admissions = {
        run_id: {
            "active": int(active or 0),
            "discharged": int(discharged or 0),
        }
        for run_id, active, discharged in admission_rows
    }

    bed_rows = db.execute(
        select(
            SimulationBedState.run_id,
            func.count(SimulationBedState.id),
            func.sum(
                case(
                    (
                        func.lower(SimulationBedState.status) == "occupied",
                        1,
                    ),
                    else_=0,
                )
            ),
            func.sum(
                case(
                    (
                        func.lower(SimulationBedState.status) == "available",
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .where(
            SimulationBedState.run_id.in_(run_ids),
            SimulationBedState.hospital_id.in_(hospital_ids),
        )
        .group_by(SimulationBedState.run_id)
    ).all()
    beds = {
        run_id: {
            "total": int(total or 0),
            "occupied": int(occupied or 0),
            "available": int(available or 0),
        }
        for run_id, total, occupied, available in bed_rows
    }

    appointment_rows = db.execute(
        select(
            SimulationAppointmentRecord.run_id,
            func.count(SimulationAppointmentRecord.id),
            func.sum(
                case(
                    (
                        func.lower(SimulationAppointmentRecord.status).like(
                            "%check%"
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
        )
        .where(
            SimulationAppointmentRecord.run_id.in_(run_ids),
            SimulationAppointmentRecord.hospital_id.in_(hospital_ids),
        )
        .group_by(SimulationAppointmentRecord.run_id)
    ).all()
    appointments = {
        run_id: {
            "total": int(total or 0),
            "checked_in": int(checked_in or 0),
        }
        for run_id, total, checked_in in appointment_rows
    }

    shift_rows = db.execute(
        select(
            SimulationStaffShiftRecord.run_id,
            func.count(SimulationStaffShiftRecord.id),
        )
        .where(
            SimulationStaffShiftRecord.run_id.in_(run_ids),
            SimulationStaffShiftRecord.hospital_id.in_(hospital_ids),
            func.lower(SimulationStaffShiftRecord.status) == "on duty",
            (
                SimulationStaffShiftRecord.shift_end.is_(None)
                | (SimulationStaffShiftRecord.shift_end > _now_utc())
            ),
        )
        .group_by(SimulationStaffShiftRecord.run_id)
    ).all()
    shifts = {run_id: int(count or 0) for run_id, count in shift_rows}

    for hospital_id, run in latest_by_hospital.items():
        run_beds = beds.get(
            run.id, {"total": 0, "occupied": 0, "available": 0}
        )
        occupancy = (
            round(run_beds["occupied"] / run_beds["total"] * 100, 2)
            if run_beds["total"]
            else None
        )
        result[hospital_id] = {
            "run_id": str(run.id),
            "status": _as_text(run.status),
            "simulated_time": (
                run.simulated_time.isoformat()
                if run.simulated_time
                else None
            ),
            "speed_multiplier": run.speed_multiplier,
            "patients": patients.get(
                run.id, {"total": 0, "emergency_status_records": 0}
            ),
            "admissions": admissions.get(
                run.id, {"active": 0, "discharged": 0}
            ),
            "beds": run_beds,
            "appointments": appointments.get(
                run.id, {"total": 0, "checked_in": 0}
            ),
            "staff_on_duty": shifts.get(run.id, 0),
            "occupancy_percentage": occupancy,
            "data_source": "simulation-only tables",
        }
    return result


def _observed_severity(current: dict, thresholds: dict) -> str:
    return classify_observed_pressure(
        int(current.get("occupied_beds") or 0),
        int(current.get("total_beds") or 0),
        high_threshold=thresholds["high_occupancy_percent"],
        medium_threshold=thresholds["medium_occupancy_percent"],
    )


def _decision_support_severity(decision_support: dict | None) -> str:
    if not decision_support:
        return "unknown"
    overall = decision_support.get("overall_status")
    if overall == "Attention Required":
        return "high"
    if overall == "Monitor":
        return "medium"
    if overall == "Stable":
        return "low"
    return "unknown"


def _department_risk_severity(decision_support: dict | None) -> str:
    if not decision_support:
        return "unknown"
    levels = {
        str(item.get("risk_level", "")).casefold()
        for item in decision_support.get("departments", [])
    }
    if "high" in levels:
        return "high"
    if "medium" in levels:
        return "medium"
    if levels and levels.issubset({"low"}):
        return "low"
    return "unknown"


def _combine_severity(*levels: str) -> str:
    available = [level for level in levels if level in SEVERITY_RANK]
    if not available or all(level == "unknown" for level in available):
        return "unknown"
    return max(available, key=lambda level: SEVERITY_RANK[level])


def _model_pressure_severity(decision_support: dict | None) -> str:
    return _combine_severity(
        _decision_support_severity(decision_support),
        _department_risk_severity(decision_support),
    )


def _trigger_source(observed_severity: str, model_severity: str) -> str:
    observed_trigger = observed_severity in {"medium", "high"}
    model_trigger = model_severity in {"medium", "high"}
    if observed_trigger and model_trigger:
        return "combined"
    if observed_trigger:
        return "operational"
    if model_trigger:
        return "model"
    return "unknown"


def _registration_trend(points: list[dict]) -> dict:
    actual_points = [
        point
        for point in points
        if isinstance(point.get("actual"), (int, float))
    ]
    recent = actual_points[-14:]
    trend = {
        "status": "insufficient_history",
        "direction": "unknown",
        "comparison_days": 7,
        "previous_period_daily_average": None,
        "recent_period_daily_average": None,
        "change_percent": None,
    }
    if len(recent) < 14:
        return trend

    previous_average = sum(
        point["actual"] for point in recent[:7]
    ) / 7
    recent_average = sum(
        point["actual"] for point in recent[7:]
    ) / 7
    change_percent = (
        round((recent_average / previous_average - 1) * 100, 2)
        if previous_average
        else None
    )
    direction = (
        "rising"
        if recent_average > previous_average
        else "falling"
        if recent_average < previous_average
        else "unchanged"
    )
    return {
        "status": "available",
        "direction": direction,
        "comparison_days": 7,
        "previous_period_daily_average": round(previous_average, 2),
        "recent_period_daily_average": round(recent_average, 2),
        "change_percent": change_percent,
    }


def _make_scoped_user(user, hospital_id: UUID):
    return SimpleNamespace(
        id=user.id,
        role="HospitalAdmin",
        hospital_id=hospital_id,
    )


def _evaluate_ai_services(
    db: Session,
    user,
    hospital_id: UUID,
    scenarios: list[dict],
) -> tuple[dict | None, dict | None, dict]:
    scoped_user = _make_scoped_user(user, hospital_id)
    decision_support = None
    forecast = None
    ai_status = {
        "decision_support": "unavailable",
        "forecast": "unavailable",
        "scenario_comparison": "not_run",
        "explainability": "unavailable",
        "unavailable_reasons": [],
    }

    try:
        decision_support = get_decision_support(db, scoped_user)
        ai_status["decision_support"] = "available"
        ai_status["forecast"] = "available"
        ai_status["explainability"] = "included_in_decision_support"
    except HTTPException as exc:
        if exc.status_code != status.HTTP_422_UNPROCESSABLE_ENTITY:
            raise
        ai_status["unavailable_reasons"].append(
            {
                "module": "decision_support",
                "reason": str(exc.detail),
            }
        )
        try:
            forecast = get_demand_forecast(db, scoped_user)
            ai_status["forecast"] = (
                "available_without_decision_support"
            )
        except HTTPException as forecast_exc:
            if (
                forecast_exc.status_code
                != status.HTTP_422_UNPROCESSABLE_ENTITY
            ):
                raise
            ai_status["unavailable_reasons"].append(
                {
                    "module": "forecast",
                    "reason": str(forecast_exc.detail),
                }
            )

    try:
        baseline = load_hospital_baseline(db, scoped_user)
        comparison_scenarios = [
            {
                "name": scenario["name"],
                "demand_change_percentage": scenario[
                    "demand_change_percentage"
                ],
                "doctor_change": scenario["doctor_change"],
                "nurse_change": scenario["nurse_change"],
                "simulation_duration_hours": scenario[
                    "simulation_duration_hours"
                ],
            }
            for scenario in scenarios
        ]
        scenario_result = compare_scenarios(
            comparison_scenarios, baseline
        )
        scenario_result["assumptions"] = [
            "All scenario changes are hypothetical and do not reserve or "
            "assign real staff, beds, or patients.",
            "Digital Twin service-time assumptions and historical activity "
            "limits apply.",
        ]
        ai_status["scenario_comparison"] = "available"
    except HTTPException as exc:
        if exc.status_code != status.HTTP_422_UNPROCESSABLE_ENTITY:
            raise
        scenario_result = {
            "status": "unavailable",
            "reason": str(exc.detail),
        }
        ai_status["scenario_comparison"] = "unavailable"
        ai_status["unavailable_reasons"].append(
            {
                "module": "scenario_comparison",
                "reason": str(exc.detail),
            }
        )
    except ValueError as exc:
        scenario_result = {
            "status": "unavailable",
            "reason": str(exc),
        }
        ai_status["scenario_comparison"] = "unavailable"
        ai_status["unavailable_reasons"].append(
            {
                "module": "scenario_comparison",
                "reason": str(exc),
            }
        )
    return decision_support, forecast, {
        "ai_status": ai_status,
        "scenario_comparison": scenario_result,
    }


def _build_hospital_report(
    db: Session,
    user,
    snapshot: dict,
    simulation: dict | None,
    scenarios: list[dict],
    thresholds: dict,
    data_as_of: datetime,
) -> dict:
    hospital_id = UUID(snapshot["hospital_id"])
    decision_support, forecast, extra = _evaluate_ai_services(
        db, user, hospital_id, scenarios
    )
    current = snapshot["current"]
    observed_severity = _observed_severity(current, thresholds)
    model_severity = _model_pressure_severity(decision_support)
    overall_severity = _combine_severity(observed_severity, model_severity)
    risk_signals = []
    if observed_severity in {"high", "medium"}:
        risk_signals.append(
            {
                "type": "observed_bed_occupancy",
                "severity": observed_severity,
                "description": (
                    f"Observed physical bed occupancy is "
                    f"{current['occupancy_percentage']}%."
                ),
            }
        )
    if model_severity in {"high", "medium"}:
        risk_signals.append(
            {
                "type": "forecast_and_digital_twin_screen",
                "severity": model_severity,
                "description": (
                    "Existing Decision Support thresholds indicate "
                    "department-level forecast, staffing, waiting-time, or "
                    "simulated-utilization pressure."
                ),
            }
        )
    if not risk_signals and overall_severity == "low":
        risk_signals.append(
            {
                "type": "no_current_pressure_signal",
                "severity": "low",
                "description": (
                    "No configured current-occupancy or existing "
                    "Decision Support pressure threshold was exceeded."
                ),
            }
        )

    forecast_signal = _department_risk_severity(decision_support)
    if forecast_signal == "unknown" and decision_support is None:
        forecast_signal = "unavailable"
    registration_history = (
        decision_support.get("patient_registration_history", [])
        if decision_support
        else (forecast or {}).get("historical_data", [])
    )
    registration_forecast = (
        decision_support.get("patient_registration_forecast", [])
        if decision_support
        else (forecast or {}).get("forecast_data", [])
    )
    registration_context = {
        "history_coverage_days": len(registration_history),
        "historical_trend": _registration_trend(registration_history),
        "recent_historical_points": registration_history[-14:],
        "daily_forecast_points": registration_forecast,
    }

    departments_by_name = {
        _normalize_label(item["department"]): item
        for item in (decision_support or {}).get("departments", [])
    }
    for department in snapshot["departments"]:
        department_ai = departments_by_name.get(
            _normalize_label(department["name"])
        )
        department["decision_support"] = department_ai
        department["pressure_severity"] = _combine_severity(
            classify_observed_pressure(
                department["occupied_beds"],
                department["total_beds"],
                high_threshold=thresholds["high_occupancy_percent"],
                medium_threshold=thresholds["medium_occupancy_percent"],
            ),
            (
                str(department_ai.get("risk_level", "unknown")).casefold()
                if department_ai
                else "unknown"
            ),
        )

    if decision_support:
        forecast_summary = next(
            (
                item
                for item in decision_support.get("summary", [])
                if item.get("name") == "Forecast Patients"
            ),
            None,
        )
        forecast_report = {
            "status": "available",
            "horizon_days": decision_support.get("forecast_horizon_days"),
            "period_start": decision_support.get("forecast_period_start"),
            "period_end": decision_support.get("forecast_period_end"),
            "forecast_patient_registrations": (
                forecast_summary.get("value") if forecast_summary else None
            ),
            "model_pressure_signal": forecast_signal,
            "uncertainty": (
                "The existing forecast does not expose a calibrated "
                "prediction interval; treat this as directional."
            ),
            "allocation_method": decision_support.get(
                "forecast_allocation_method"
            ),
            **registration_context,
        }
    elif forecast and forecast.get("total_forecast_patients") is not None:
        forecast_dates = [
            item.get("date")
            for item in forecast.get("forecast_data", [])
            if item.get("date")
        ]
        forecast_report = {
            "status": "available_without_decision_support",
            "horizon_days": forecast.get("forecast_horizon_days"),
            "period_start": min(forecast_dates) if forecast_dates else None,
            "period_end": max(forecast_dates) if forecast_dates else None,
            "forecast_patient_registrations": forecast.get(
                "total_forecast_patients"
            ),
            "model_pressure_signal": "unavailable",
            "uncertainty": (
                "The existing forecast does not expose a calibrated "
                "prediction interval; treat this as directional."
            ),
            **registration_context,
        }
    else:
        forecast_report = {
            "status": "unavailable",
            "horizon_days": None,
            "period_start": None,
            "period_end": None,
            "forecast_patient_registrations": None,
            "model_pressure_signal": "unavailable",
            "uncertainty": None,
            "reason": (
                extra["ai_status"]["unavailable_reasons"][0]["reason"]
                if extra["ai_status"]["unavailable_reasons"]
                else "No forecast result was returned."
            ),
            **registration_context,
        }

    simulation_report = simulation or {
        "status": "unavailable",
        "reason": (
            "No running, paused, or completed simulation run was found for "
            "this hospital."
        ),
    }
    if simulation_report.get("occupancy_percentage") is not None:
        simulation_report["pressure_severity"] = (
            classify_observed_pressure(
                simulation_report["beds"]["occupied"],
                simulation_report["beds"]["total"],
                high_threshold=thresholds["high_occupancy_percent"],
                medium_threshold=thresholds["medium_occupancy_percent"],
            )
        )
    else:
        simulation_report["pressure_severity"] = "unknown"

    return {
        "hospital_id": snapshot["hospital_id"],
        "name": snapshot["name"],
        "city": snapshot["city"],
        "as_of": data_as_of.isoformat(),
        "current": current,
        "departments": snapshot["departments"],
        "observed_pressure_severity": observed_severity,
        "pressure_thresholds": thresholds,
        "model_pressure_severity": model_severity,
        "overall_pressure_severity": overall_severity,
        "risk_signals": risk_signals,
        "forecast": forecast_report,
        "decision_support": decision_support,
        "ai_status": extra["ai_status"],
        "scenario_comparison": extra["scenario_comparison"],
        "simulation": simulation_report,
        "provenance": {
            "operational": (
                "Read-only aggregate of live operational tables at assessment "
                "time; source-record update freshness is not available."
            ),
            "forecast_and_decision_support": (
                "Existing IntelliCareX forecasting, workforce, explainability, "
                "and Digital Twin composition, when sufficient history exists."
            ),
            "simulation": (
                "Simulation-only tables and the selected run; never merged "
                "into operational counts."
            ),
        },
    }


def _rank_support_options(
    target: dict,
    hospitals: list[dict],
    weights: dict[str, float],
) -> list[dict]:
    candidates = [
        hospital
        for hospital in hospitals
        if hospital["hospital_id"] != target["hospital_id"]
    ]
    max_potential = max(
        (
            int(item["current"].get("potential_receiving_beds") or 0)
            for item in candidates
        ),
        default=0,
    )
    max_staff = max(
        (int(item["current"].get("active_staff") or 0) for item in candidates),
        default=0,
    )
    target_departments = {
        _normalize_label(item["name"])
        for item in target.get("departments", [])
    }
    ranked = []
    for candidate in candidates:
        candidate_departments = {
            _normalize_label(item["name"])
            for item in candidate.get("departments", [])
        }
        matches = sorted(target_departments & candidate_departments)
        available_beds = int(
            candidate["current"].get("potential_receiving_beds") or 0
        )
        active_staff = int(candidate["current"].get("active_staff") or 0)
        components = {
            "capacity": (
                available_beds / max_potential if max_potential else 0.0
            ),
            "department_label_match": 1.0 if matches else 0.0,
            "workforce_signal": (
                active_staff / max_staff if max_staff else 0.0
            ),
        }
        score = sum(
            weights[key] * components[key]
            for key in weights
        )
        ranked.append(
            {
                "hospital_id": candidate["hospital_id"],
                "hospital_name": candidate["name"],
                "city": candidate["city"],
                "potential_receiving_beds": available_beds,
                "available_physical_beds": candidate["current"][
                    "available_beds"
                ],
                "active_staff_count": active_staff,
                "matching_department_labels": matches,
                "clinical_compatibility": "unverified",
                "verified_receiving_capacity": 0,
                "score": round(score, 4),
                "score_components": components,
                "weights": weights,
                "ranking_method": (
                    "Weighted relative ranking: current potential bed "
                    "capacity, exact department-name overlap, and active "
                    "staff count. It is not a clinical or transfer decision."
                ),
                "limitations": [
                    "No validated clinical service or specialty mapping.",
                    "No transport, receiving acceptance, or staff competency "
                    "data.",
                    "Potential beds do not establish clinically staffed or "
                    "available receiving capacity.",
                ],
            }
        )
    return sorted(
        ranked,
        key=lambda item: (
            -item["score"],
            -item["potential_receiving_beds"],
            item["hospital_name"].casefold(),
        ),
    )


def _build_recommendation_payload(
    target: dict,
    hospitals: list[dict],
    weights: dict[str, float],
) -> dict:
    support_options = _rank_support_options(target, hospitals, weights)
    trigger_source = _trigger_source(
        target["observed_pressure_severity"],
        target["model_pressure_severity"],
    )
    decision_support = target.get("decision_support")
    return {
        "category": "network_coordination",
        "severity": target["overall_pressure_severity"],
        "trigger_source": trigger_source,
        "title": f"Review surge response options for {target['name']}",
        "explanation": (
            f"{target['name']} has a "
            f"{target['overall_pressure_severity']} pressure signal based on "
            "observed occupancy and/or existing forecast and Digital Twin "
            "thresholds. Human review is required before any operational "
            "response."
        ),
        "target_hospital_id": target["hospital_id"],
        "target_hospital_name": target["name"],
        "baseline_observed_pressure_severity": (
            target["observed_pressure_severity"]
        ),
        "baseline_model_pressure_severity": (
            target["model_pressure_severity"]
        ),
        "pressure_thresholds": target["pressure_thresholds"],
        "recovery_policy": {
            "required_observations": 2,
            "minimum_interval_seconds": (
                settings.surge_recovery_min_interval_seconds
            ),
        },
        "evidence": {
            "observed": target["current"],
            "model": {
                "severity": target["model_pressure_severity"],
                "decision_support_status": target["ai_status"][
                    "decision_support"
                ],
                "overall_status": (
                    decision_support.get("overall_status")
                    if decision_support
                    else None
                ),
                "department_risk_severity": (
                    _department_risk_severity(decision_support)
                ),
            },
            "forecast": target["forecast"],
            "decision_support_status": target["ai_status"],
            "risk_signals": target["risk_signals"],
            "simulation": target["simulation"],
            "source_as_of": target["as_of"],
        },
        "potential_support_options": support_options,
        "expected_benefits": [
            "A human-reviewed coordination plan may help prioritize "
            "constrained capacity if compatibility and receiving acceptance "
            "are verified.",
            "Scenario comparisons can expose sensitivity to demand and "
            "hypothetical staffing changes.",
        ],
        "risks_and_constraints": [
            "No recommendation executes transfers, changes staffing, or "
            "updates operational records.",
            "Forecasts are directional and do not expose calibrated "
            "uncertainty.",
            "Potential receiving capacity and department-label matches are "
            "not clinical compatibility or availability guarantees.",
            "Transport, patient choice, receiving acceptance, and "
            "organization/network membership are not modeled.",
        ],
        "alternative_strategies": [
            "Continue current operations with increased manual monitoring.",
            "Review ranked support options with clinical and operations "
            "leaders.",
            "Compare the supplied hypothetical scenarios; none reserves "
            "resources.",
        ],
        "human_review_required": True,
        "execution_status": "not_executed",
    }


class SurgeResilienceService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = SurgeResilienceRepository(db)

    def _require_role(self, user, allowed_roles: set[str]) -> None:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )

    def _resolve_hospital_scope(
        self, user, requested_ids: list[UUID] | None
    ) -> list[UUID]:
        if user.role == "Admin":
            if requested_ids is None:
                hospital_ids = list(
                    self.db.scalars(select(Hospital.id).order_by(Hospital.name))
                    .all()
                )
            else:
                hospital_ids = list(dict.fromkeys(requested_ids))
                found_ids = set(
                    self.db.scalars(
                        select(Hospital.id).where(
                            Hospital.id.in_(hospital_ids)
                        )
                    ).all()
                )
                if found_ids != set(hospital_ids):
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="One or more requested hospitals were not found.",
                    )
        else:
            if user.hospital_id is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your account is not assigned to a hospital.",
                )
            if requested_ids and set(requested_ids) != {user.hospital_id}:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more requested hospitals were not found.",
                )
            hospital_ids = [user.hospital_id]
        if not hospital_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="At least one hospital is required for an assessment.",
            )
        if len(hospital_ids) > MAX_ASSESSMENT_HOSPITALS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"An assessment may include at most "
                    f"{MAX_ASSESSMENT_HOSPITALS} hospitals."
                ),
            )
        return hospital_ids

    def _validate_assessment_idempotency(
        self,
        existing: NetworkSurgeAssessment,
        request: NetworkSurgeAssessmentCreate,
    ) -> None:
        stored = existing.snapshot
        stored_scope = stored.get("scope", {})
        requested_scope = stored_scope.get("requested_hospital_ids")
        requested_ids = (
            sorted({str(item) for item in request.hospital_ids})
            if request.hospital_ids is not None
            else None
        )
        weights = request.coordination_weights.normalized()
        thresholds = request.pressure_thresholds.model_dump()
        scenarios = [item.model_dump() for item in request.scenarios]
        if (
            requested_scope != requested_ids
            or stored_scope.get("coordination_weights") != weights
            or stored_scope.get("pressure_thresholds") != thresholds
            or stored.get("scenario_inputs") != scenarios
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The idempotency key was already used with a different "
                    "assessment request."
                ),
            )

    def create_assessment(
        self, user, request: NetworkSurgeAssessmentCreate
    ) -> dict:
        self._require_role(user, MANAGE_ROLES)
        existing = self.repository.get_assessment_by_request(
            user.id, request.idempotency_key
        )
        if existing:
            self._validate_assessment_idempotency(existing, request)
            return self.get_assessment(user, existing.id)

        hospital_ids = self._resolve_hospital_scope(
            user, request.hospital_ids
        )
        as_of = _now_utc()
        operational = _load_operational_snapshots(
            self.db, hospital_ids, as_of
        )
        if set(operational) != set(hospital_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested hospitals were not found.",
            )
        simulation = _load_simulation_snapshots(self.db, hospital_ids)
        scenario_inputs = [
            item.model_dump() for item in request.scenarios
        ]
        pressure_thresholds = request.pressure_thresholds.model_dump()
        hospital_reports = []
        for hospital_id in hospital_ids:
            hospital_reports.append(
                _build_hospital_report(
                    self.db,
                    user,
                    operational[hospital_id],
                    simulation.get(hospital_id),
                    scenario_inputs,
                    pressure_thresholds,
                    as_of,
                )
            )

        normalized_weights = request.coordination_weights.normalized()
        pressure_order = {
            "high": 0,
            "medium": 1,
            "low": 2,
            "unknown": 3,
        }
        hospital_reports.sort(
            key=lambda item: (
                pressure_order[item["overall_pressure_severity"]],
                item["name"].casefold(),
            )
        )
        high_count = sum(
            item["overall_pressure_severity"] == "high"
            for item in hospital_reports
        )
        medium_count = sum(
            item["overall_pressure_severity"] == "medium"
            for item in hospital_reports
        )
        network_capacity = {
            key: sum(int(item["current"].get(key) or 0) for item in hospital_reports)
            for key in (
                "total_beds",
                "available_beds",
                "occupied_beds",
                "active_admissions",
                "potential_receiving_beds",
                "active_staff",
            )
        }
        report = {
            "data_as_of": as_of.isoformat(),
            "scope": {
                "hospital_ids": [str(item) for item in hospital_ids],
                "requested_hospital_ids": (
                    sorted({str(item) for item in request.hospital_ids})
                    if request.hospital_ids is not None
                    else None
                ),
                "hospital_count": len(hospital_ids),
                "coordination_weights": normalized_weights,
                "pressure_thresholds": pressure_thresholds,
                "ranking_method": (
                    "Weighted relative ranking of unverified support options; "
                    "components and weights are included per candidate."
                ),
            },
            "summary": {
                "hospital_count": len(hospital_reports),
                "high_pressure_hospitals": high_count,
                "medium_pressure_hospitals": medium_count,
                "low_pressure_hospitals": sum(
                    item["overall_pressure_severity"] == "low"
                    for item in hospital_reports
                ),
                "unknown_pressure_hospitals": sum(
                    item["overall_pressure_severity"] == "unknown"
                    for item in hospital_reports
                ),
                "network_capacity": network_capacity,
                "recommendation_count": 0,
            },
            "hospitals": hospital_reports,
            "scenario_inputs": scenario_inputs,
            "limitations": [
                "No network membership, transport, clinical service "
                "compatibility, patient transfer, or receiving-acceptance "
                "data is available.",
                "Hospital records do not expose a reliable update timestamp "
                "for every bed and staff record; data freshness is therefore "
                "not established by the assessment timestamp.",
                "Forecast models do not expose calibrated confidence "
                "intervals; missing history is reported as unavailable.",
                "Digital Twin results are simulated estimates using "
                "configured service-time assumptions, not clinical outcomes.",
                "All operational values are read-only snapshots; simulation "
                "values remain separate and simulation-only.",
            ],
        }

        recommendations: list[tuple[dict, dict[UUID, str]]] = []
        for target in hospital_reports:
            if target["overall_pressure_severity"] not in {"high", "medium"}:
                continue
            payload = _build_recommendation_payload(
                target, hospital_reports, normalized_weights
            )
            related_ids = {
                UUID(target["hospital_id"]): "pressure_target"
            }
            for candidate in payload["potential_support_options"]:
                related_ids.setdefault(
                    UUID(candidate["hospital_id"]), "potential_support"
                )
            recommendations.append((payload, related_ids))
        report["summary"]["recommendation_count"] = len(recommendations)

        self.db.rollback()
        try:
            assessment = self.repository.add_assessment(
                created_by=user.id,
                idempotency_key=request.idempotency_key,
                hospital_ids=hospital_ids,
                data_as_of=as_of,
                snapshot=report,
            )
            self.db.flush()
            generated_recommendations = []
            for payload, hospital_roles in recommendations:
                recommendation = self.repository.add_recommendation(
                    assessment_id=assessment.id,
                    category=payload["category"],
                    severity=payload["severity"],
                    title=payload["title"],
                    explanation=payload["explanation"],
                    payload=payload,
                    hospital_roles=hospital_roles,
                )
                generated_recommendations.append(recommendation)
                self.repository.add_decision(
                    recommendation_id=recommendation.id,
                    actor_user_id=user.id,
                    action="generated",
                    reason=(
                        f"Generated from assessment {assessment.id}; no "
                        "operational action was executed."
                    ),
                    idempotency_key=(
                        f"generated:{assessment.id}:{recommendation.id}"
                    ),
                )
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.repository.get_assessment_by_request(
                user.id, request.idempotency_key
            )
            if existing is None:
                raise
            self._validate_assessment_idempotency(existing, request)
            return self.get_assessment(user, existing.id)
        return self.get_assessment(user, assessment.id)

    def list_assessments(
        self, user, *, limit: int, offset: int
    ) -> dict:
        self._require_role(user, READ_ROLES)
        items, total = self.repository.list_assessments(
            is_admin=user.role == "Admin",
            hospital_id=user.hospital_id,
            limit=limit,
            offset=offset,
        )
        result = []
        for item in items:
            report = item.snapshot
            result.append(
                {
                    "id": item.id,
                    "created_at": item.created_at.isoformat(),
                    "data_as_of": item.data_as_of.isoformat(),
                    "scope_size": item.scope_size,
                    "hospital_names": [
                        hospital["name"]
                        for hospital in report.get("hospitals", [])
                    ],
                    "high_pressure_hospitals": report.get(
                        "summary", {}
                    ).get("high_pressure_hospitals", 0),
                    "medium_pressure_hospitals": report.get(
                        "summary", {}
                    ).get("medium_pressure_hospitals", 0),
                    "recommendation_count": report.get(
                        "summary", {}
                    ).get("recommendation_count", 0),
                }
            )
        return {
            "items": result,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def get_assessment(self, user, assessment_id: UUID) -> dict:
        self._require_role(user, READ_ROLES)
        assessment = self.repository.get_accessible_assessment(
            assessment_id,
            is_admin=user.role == "Admin",
            hospital_id=user.hospital_id,
        )
        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found.",
            )
        recommendations = self.repository.get_assessment_recommendations(
            assessment_id
        )
        return {
            "id": assessment.id,
            "created_at": assessment.created_at.isoformat(),
            "data_as_of": assessment.data_as_of.isoformat(),
            "report": assessment.snapshot,
            "recommendations": [
                self._recommendation_item(item)
                for item in recommendations
            ],
        }

    def list_recommendations(
        self,
        user,
        *,
        status_filter: str | None,
        assessment_id: UUID | None,
        limit: int,
        offset: int,
    ) -> dict:
        self._require_role(user, READ_ROLES)
        items, total = self.repository.list_recommendations(
            is_admin=user.role == "Admin",
            hospital_id=user.hospital_id,
            status=status_filter,
            assessment_id=assessment_id,
            limit=limit,
            offset=offset,
        )
        return {
            "items": [self._recommendation_item(item) for item in items],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    @staticmethod
    def _recommendation_item(
        recommendation: NetworkSurgeRecommendation,
    ) -> dict:
        return {
            "id": recommendation.id,
            "assessment_id": recommendation.assessment_id,
            "category": recommendation.category,
            "severity": recommendation.severity,
            "status": recommendation.status,
            "title": recommendation.title,
            "explanation": recommendation.explanation,
            "payload": recommendation.payload,
            "version": recommendation.version,
            "created_at": recommendation.created_at.isoformat(),
            "updated_at": recommendation.updated_at.isoformat(),
        }

    def get_recommendation(self, user, recommendation_id: UUID) -> dict:
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id
        )
        return self._lifecycle_response(recommendation)

    def _get_accessible_recommendation(
        self, user, recommendation_id: UUID, *, lock: bool = False
    ) -> NetworkSurgeRecommendation:
        self._require_role(user, READ_ROLES)
        recommendation = self.repository.get_accessible_recommendation(
            recommendation_id,
            is_admin=user.role == "Admin",
            hospital_id=user.hospital_id,
            lock=lock,
        )
        if recommendation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found.",
            )
        return recommendation

    def _lifecycle_response(
        self, recommendation: NetworkSurgeRecommendation
    ) -> dict:
        decisions = self.repository.list_decisions(recommendation.id)
        snapshots = self.repository.list_recovery_snapshots(
            recommendation.id
        )
        recovery_eligibility = _recovery_eligibility(
            recommendation.payload,
            snapshots,
            minimum_interval_seconds=(
                settings.surge_recovery_min_interval_seconds
            ),
        )
        return {
            "recommendation": self._recommendation_item(recommendation),
            "resolution_eligible": (
                recommendation.status == "monitoring"
                and recovery_eligibility["status"] == "verified"
            ),
            "recovery_eligibility": recovery_eligibility,
            "decisions": [
                {
                    "id": item.id,
                    "actor_user_id": item.actor_user_id,
                    "action": item.action,
                    "reason": item.reason,
                    "created_at": item.created_at.isoformat(),
                }
                for item in decisions
            ],
            "recovery_snapshots": [
                {
                    "id": item.id,
                    "captured_by": item.captured_by,
                    "source": item.source,
                    "recovery_state": item.recovery_state,
                    "metrics": item.metrics,
                    "comparison": item.comparison,
                    "created_at": item.created_at.isoformat(),
                }
                for item in snapshots
            ],
        }

    def _check_idempotent_decision(
        self,
        recommendation_id: UUID,
        idempotency_key: str,
        action: str,
        reason: str,
    ) -> NetworkSurgeDecision | None:
        existing = self.repository.get_decision_by_request(
            recommendation_id, idempotency_key
        )
        if existing and (
            existing.action != action or existing.reason != reason
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The idempotency key was already used for a different "
                    "decision."
                ),
            )
        return existing

    def review_recommendation(
        self,
        user,
        recommendation_id: UUID,
        request: RecommendationReviewRequest,
    ) -> dict:
        self._require_role(user, MANAGE_ROLES)
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id, lock=True
        )
        existing = self._check_idempotent_decision(
            recommendation_id,
            request.idempotency_key,
            "review",
            request.reason,
        )
        if existing:
            return self._lifecycle_response(recommendation)
        self._transition(
            user,
            recommendation,
            action="review",
            status_action="review",
            reason=request.reason,
            idempotency_key=request.idempotency_key,
        )
        return self._lifecycle_response(recommendation)

    def decide_recommendation(
        self,
        user,
        recommendation_id: UUID,
        request: RecommendationDecisionRequest,
    ) -> dict:
        self._require_role(user, MANAGE_ROLES)
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id, lock=True
        )
        existing = self._check_idempotent_decision(
            recommendation_id,
            request.idempotency_key,
            request.action,
            request.reason,
        )
        if existing:
            return self._lifecycle_response(recommendation)
        self._transition(
            user,
            recommendation,
            action=request.action,
            status_action=request.action,
            reason=request.reason,
            idempotency_key=request.idempotency_key,
        )
        return self._lifecycle_response(recommendation)

    def _transition(
        self,
        user,
        recommendation: NetworkSurgeRecommendation,
        *,
        action: str,
        status_action: str,
        reason: str,
        idempotency_key: str,
    ) -> None:
        new_status = validate_recommendation_transition(
            recommendation.status, status_action
        )
        recommendation.status = new_status
        recommendation.version += 1
        recommendation.updated_at = _now_utc()
        self.repository.add_decision(
            recommendation_id=recommendation.id,
            actor_user_id=user.id,
            action=action,
            reason=reason,
            idempotency_key=idempotency_key,
        )
        self.db.commit()
        self.db.refresh(recommendation)

    def monitor_recommendation(
        self,
        user,
        recommendation_id: UUID,
        request: RecoveryMonitorRequest,
    ) -> dict:
        self._require_role(user, MANAGE_ROLES)
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id
        )
        existing = self.repository.get_recovery_by_request(
            recommendation_id, request.idempotency_key
        )
        if existing:
            if (
                existing.source != request.source
                or existing.comparison.get("note") != request.note
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "The idempotency key was already used for a different "
                        "monitoring request."
                    ),
                )
            return self._lifecycle_response(recommendation)
        validate_recommendation_transition(recommendation.status, "monitor")
        payload = dict(recommendation.payload)
        assessment_id = recommendation.assessment_id
        target_hospital_id = UUID(payload["target_hospital_id"])
        trigger_source = _recommendation_trigger_source(payload)
        if trigger_source == "unknown":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Comparable recovery evidence is unavailable because "
                    "the recommendation has no qualifying trigger baseline."
                ),
            )
        if request.source not in {trigger_source, "simulation"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"This recommendation requires {trigger_source} "
                    "recovery evidence."
                ),
            )

        self.db.rollback()
        thresholds = payload["pressure_thresholds"]
        metrics: dict = {"hospital_id": str(target_hospital_id)}
        source_comparisons: dict[str, dict] = {}
        reasons: list[str] = []
        if request.source in {"operational", "combined"}:
            data_as_of = _now_utc()
            snapshot = _load_operational_snapshots(
                self.db, [target_hospital_id], data_as_of
            )[target_hospital_id]
            metrics["operational"] = {
                "hospital_id": snapshot["hospital_id"],
                "name": snapshot["name"],
                "as_of": data_as_of.isoformat(),
                "current": snapshot["current"],
                "departments": snapshot["departments"],
            }
            baseline_severity = payload.get(
                "baseline_observed_pressure_severity", "unknown"
            )
            current_severity = _observed_severity(
                snapshot["current"],
                thresholds,
            )
            recovery_state = classify_recovery(
                baseline_severity, current_severity
            )
            source_comparisons["operational"] = {
                "baseline_severity": baseline_severity,
                "current_severity": current_severity,
                "recovery_state": recovery_state,
                "qualifies": recovery_state == "recovered",
            }
            if recovery_state == "insufficient_data":
                reasons.append(
                    "Comparable observed operational baseline or "
                    "measurement is unavailable."
                )

        if request.source in {"model", "combined"}:
            try:
                decision_support = get_decision_support(
                    self.db,
                    _make_scoped_user(user, target_hospital_id),
                )
            except HTTPException as exc:
                if exc.status_code != status.HTTP_422_UNPROCESSABLE_ENTITY:
                    raise
                decision_support = None
                reasons.append(
                    f"Model evidence is unavailable: {exc.detail}"
                )
            current_severity = _model_pressure_severity(decision_support)
            baseline_severity = payload.get(
                "baseline_model_pressure_severity",
                payload.get("evidence", {})
                .get("model", {})
                .get("severity", "unknown"),
            )
            recovery_state = classify_recovery(
                baseline_severity, current_severity
            )
            metrics["model"] = {
                "as_of": _now_utc().isoformat(),
                "decision_support": decision_support,
                "severity": current_severity,
            }
            source_comparisons["model"] = {
                "baseline_severity": baseline_severity,
                "current_severity": current_severity,
                "recovery_state": recovery_state,
                "qualifies": recovery_state == "recovered",
            }
            if current_severity == "unknown" or baseline_severity == "unknown":
                reasons.append(
                    "Comparable model evidence is unavailable for this "
                    "observation."
                )

        if request.source == "simulation":
            assessment = self.repository.get_assessment(
                assessment_id
            )
            if assessment is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Assessment not found.",
                )
            baseline_hospital = next(
                (
                    item
                    for item in assessment.snapshot.get("hospitals", [])
                    if item["hospital_id"] == str(target_hospital_id)
                ),
                None,
            )
            run_id = (
                baseline_hospital.get("simulation", {}).get("run_id")
                if baseline_hospital
                else None
            )
            if not run_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "No simulation run was captured for the target "
                        "hospital in this assessment."
                    ),
                )
            run = self.db.scalar(
                select(SimulationRun).where(
                    SimulationRun.id == UUID(run_id),
                    SimulationRun.hospital_id == target_hospital_id,
                )
            )
            if run is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Simulation run not found.",
                )
            simulation = _load_simulation_snapshots(
                self.db,
                [target_hospital_id],
                selected_run_ids={target_hospital_id: UUID(run_id)},
            )[target_hospital_id]
            if simulation is None or simulation["run_id"] != run_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "The captured simulation run is no longer available "
                        "for monitoring."
                    ),
                )
            metrics["simulation"] = simulation
            reasons.append(
                "Simulation-only observations are not comparable to the "
                "recommendation's observed/model trigger evidence."
            )

        evidence_as_of = _now_utc()
        metrics["evidence_as_of"] = evidence_as_of.isoformat()
        if request.source != "simulation":
            metrics["hospital_id"] = str(target_hospital_id)
            recovery_states = [
                item["recovery_state"]
                for item in source_comparisons.values()
            ]
            qualifies = (
                len(source_comparisons)
                == (2 if request.source == "combined" else 1)
                and all(
                    item["qualifies"]
                    for item in source_comparisons.values()
                )
            )
            if reasons:
                recovery_state = "unavailable"
                qualifies = False
            elif qualifies:
                recovery_state = "recovered"
            else:
                recovery_state = (
                    recovery_states[0]
                    if len(set(recovery_states)) == 1
                    else "unresolved"
                )
        else:
            recovery_state = "unavailable"
            qualifies = False

        if reasons:
            comparison_reason = " ".join(reasons)
        elif qualifies:
            comparison_reason = (
                "All required comparable evidence sources show low "
                "pressure below their recorded baselines."
            )
        else:
            comparison_reason = (
                "Recovery requires low pressure below the recorded baseline. "
                + "; ".join(
                    (
                        f"{source} evidence is {item['recovery_state']} "
                        f"(current {item['current_severity']}, baseline "
                        f"{item['baseline_severity']})"
                    )
                    for source, item in source_comparisons.items()
                    if not item["qualifies"]
                )
            )

        comparison = {
            "baseline_severity": (
                (
                    source_comparisons[request.source]["baseline_severity"]
                    if request.source in source_comparisons
                    else "; ".join(
                        f"{source}: {item['baseline_severity']}"
                        for source, item in source_comparisons.items()
                    )
                    or "unavailable"
                )
            ),
            "current_severity": (
                (
                    source_comparisons[request.source]["current_severity"]
                    if request.source in source_comparisons
                    else "; ".join(
                        f"{source}: {item['current_severity']}"
                        for source, item in source_comparisons.items()
                    )
                    or "unavailable"
                )
            ),
            "recovery_state": recovery_state,
            "qualifies": qualifies,
            "sources": source_comparisons,
            "reason": comparison_reason,
            "note": request.note,
            "interpretation": (
                "Recovery is evaluated only against the recommendation's "
                "original comparable trigger source. These observations "
                "are not proof of causation or clinical outcome."
            ),
        }
        self.db.rollback()
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id, lock=True
        )
        existing = self.repository.get_recovery_by_request(
            recommendation_id, request.idempotency_key
        )
        if existing:
            if (
                existing.source != request.source
                or existing.comparison.get("note") != request.note
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "The idempotency key was already used for a different "
                        "monitoring request."
                    ),
                )
            return self._lifecycle_response(recommendation)
        previous_snapshots = self.repository.list_recovery_snapshots(
            recommendation.id
        )
        previous_evidence_times = [
            timestamp
            for timestamp in (
                _snapshot_evidence_time(item)
                for item in previous_snapshots
            )
            if timestamp is not None
        ]
        if previous_evidence_times and evidence_as_of <= max(
            previous_evidence_times
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This monitoring observation is stale or out of order; "
                    "capture a new observation."
                ),
            )
        observed_at = _now_utc()
        previous_observation_times = [
            timestamp
            for timestamp in (
                _snapshot_observation_time(item)
                for item in previous_snapshots
            )
            if timestamp is not None
        ]
        if previous_observation_times and observed_at <= max(
            previous_observation_times
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The server observation clock is not later than the "
                    "previous recovery observation."
                ),
            )
        new_status = validate_recommendation_transition(
            recommendation.status, "monitor"
        )
        metrics["observed_at"] = observed_at.isoformat()
        recommendation.status = new_status
        recommendation.version += 1
        recommendation.updated_at = _now_utc()
        self.repository.add_recovery_snapshot(
            recommendation_id=recommendation.id,
            captured_by=user.id,
            idempotency_key=request.idempotency_key,
            source=request.source,
            recovery_state=recovery_state,
            metrics=metrics,
            comparison=comparison,
        )
        self.repository.add_decision(
            recommendation_id=recommendation.id,
            actor_user_id=user.id,
            action="monitoring_snapshot",
            reason=(
                request.note
                or f"Captured {request.source} recovery observation: "
                f"{recovery_state}."
            ),
            idempotency_key=f"monitor:{request.idempotency_key}",
        )
        self.db.commit()
        self.db.refresh(recommendation)
        return self._lifecycle_response(recommendation)

    def resolve_recommendation(
        self,
        user,
        recommendation_id: UUID,
        request: RecommendationResolveRequest,
    ) -> dict:
        self._require_role(user, MANAGE_ROLES)
        recommendation = self._get_accessible_recommendation(
            user, recommendation_id, lock=True
        )
        existing = self._check_idempotent_decision(
            recommendation_id,
            request.idempotency_key,
            "resolve",
            request.reason,
        )
        if existing:
            return self._lifecycle_response(recommendation)
        snapshots = self.repository.list_recovery_snapshots(
            recommendation.id
        )
        validate_recommendation_transition(
            recommendation.status, "resolve"
        )
        eligibility = _recovery_eligibility(
            recommendation.payload,
            snapshots,
            minimum_interval_seconds=(
                settings.surge_recovery_min_interval_seconds
            ),
        )
        if eligibility["status"] != "verified":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=eligibility["reason"],
            )
        self._transition(
            user,
            recommendation,
            action="resolve",
            status_action="resolve",
            reason=request.reason,
            idempotency_key=request.idempotency_key,
        )
        return self._lifecycle_response(recommendation)
