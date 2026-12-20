from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.repositories.surge_resilience_repository import (
    SurgeResilienceRepository,
)
from app.schemas.surge_resilience import (
    CoordinationWeights,
    NetworkSurgeAssessmentCreate,
    PressureThresholds,
    RecoveryMonitorRequest,
    RecommendationResolveRequest,
)
from app.services.surge_resilience_service import (
    _build_recommendation_payload,
    _rank_support_options,
    _recovery_eligibility,
    _registration_trend,
    classify_observed_pressure,
    classify_recovery,
    validate_recommendation_transition,
    SurgeResilienceService,
)
from sqlalchemy.dialects import postgresql


def test_observed_pressure_uses_configured_thresholds():
    assert classify_observed_pressure(90, 100) == "high"
    assert classify_observed_pressure(80, 100) == "medium"
    assert classify_observed_pressure(79, 100) == "low"
    assert classify_observed_pressure(1, 0) == "unknown"
    assert (
        classify_observed_pressure(
            85,
            100,
            high_threshold=85,
            medium_threshold=70,
        )
        == "high"
    )


def test_registration_trend_compares_recent_seven_days_with_prior_seven():
    points = [
        {"date": f"2026-01-{day:02d}", "actual": day, "forecast": None}
        for day in range(1, 15)
    ]

    result = _registration_trend(points)

    assert result["status"] == "available"
    assert result["direction"] == "rising"
    assert result["previous_period_daily_average"] == 4
    assert result["recent_period_daily_average"] == 11
    assert result["change_percent"] == 175


def test_registration_trend_requires_fourteen_actual_observations():
    result = _registration_trend(
        [{"date": "2026-01-01", "actual": 2, "forecast": None}] * 13
    )

    assert result["status"] == "insufficient_history"
    assert result["direction"] == "unknown"


@pytest.mark.parametrize(
    ("baseline", "current", "expected"),
    [
        ("high", "low", "recovered"),
        ("high", "medium", "improving"),
        ("medium", "high", "deteriorating"),
        ("low", "low", "stable"),
        ("unknown", "low", "insufficient_data"),
    ],
)
def test_recovery_state_compares_like_for_like_pressure(
    baseline, current, expected
):
    assert classify_recovery(baseline, current) == expected


def _recovery_snapshot(
    source,
    *,
    observed_at,
    hospital_id,
    qualifies=True,
    recovery_state="recovered",
    reason="comparable recovery",
):
    return SimpleNamespace(
        id=uuid4(),
        source=source,
        metrics={
            "hospital_id": str(hospital_id),
            "observed_at": observed_at,
        },
        comparison={
            "qualifies": qualifies,
            "recovery_state": recovery_state,
            "reason": reason,
        },
        created_at=observed_at,
    )


def _recovery_payload(trigger_source, hospital_id):
    return {
        "trigger_source": trigger_source,
        "target_hospital_id": str(hospital_id),
        "baseline_observed_pressure_severity": "high",
        "baseline_model_pressure_severity": "high",
    }


def test_observed_trigger_requires_two_comparable_separated_observations():
    hospital_id = uuid4()
    start = "2026-03-01T10:00:00+00:00"
    later = "2026-03-01T11:00:00+00:00"

    eligibility = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at=start,
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "operational",
                observed_at=later,
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "simulation",
                observed_at=later,
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "verified"
    assert eligibility["trigger_source"] == "operational"
    assert eligibility["evidence_source"] == "operational"
    assert eligibility["qualifying_observations"] == 2


def test_model_trigger_uses_model_recovery_observations():
    hospital_id = uuid4()
    eligibility = _recovery_eligibility(
        _recovery_payload("model", hospital_id),
        [
            _recovery_snapshot(
                "model",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "model",
                observed_at="2026-03-01T11:00:00+00:00",
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "verified"
    assert eligibility["evidence_source"] == "model"


def test_model_trigger_does_not_count_observed_only_snapshots():
    hospital_id = uuid4()
    eligibility = _recovery_eligibility(
        _recovery_payload("model", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T11:00:00+00:00",
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "pending"
    assert eligibility["qualifying_observations"] == 0


def test_recommendation_preserves_model_trigger_and_baseline():
    hospital_id = str(uuid4())
    target = {
        "hospital_id": hospital_id,
        "name": "North Hospital",
        "overall_pressure_severity": "high",
        "observed_pressure_severity": "low",
        "model_pressure_severity": "high",
        "pressure_thresholds": {
            "high_occupancy_percent": 90,
            "medium_occupancy_percent": 80,
        },
        "current": {},
        "forecast": {},
        "decision_support": {
            "overall_status": "Attention Required",
            "departments": [{"risk_level": "high"}],
        },
        "ai_status": {"decision_support": "available"},
        "risk_signals": [],
        "simulation": {},
        "as_of": "2026-03-01T10:00:00+00:00",
    }

    payload = _build_recommendation_payload(
        target,
        [],
        {
            "capacity": 0.6,
            "department_label_match": 0.25,
            "workforce_signal": 0.15,
        },
    )

    assert payload["trigger_source"] == "model"
    assert payload["baseline_observed_pressure_severity"] == "low"
    assert payload["baseline_model_pressure_severity"] == "high"
    assert payload["recovery_policy"]["required_observations"] == 2
    assert payload["recovery_policy"]["minimum_interval_seconds"] >= 60


def test_combined_trigger_requires_combined_comparable_evidence():
    hospital_id = uuid4()
    eligibility = _recovery_eligibility(
        _recovery_payload("combined", hospital_id),
        [
            _recovery_snapshot(
                "combined",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "combined",
                observed_at="2026-03-01T11:00:00+00:00",
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "verified"
    assert eligibility["evidence_source"] == "combined"


def test_missing_or_unavailable_comparable_evidence_is_not_verified():
    hospital_id = uuid4()
    missing = _recovery_eligibility(
        _recovery_payload("unknown", hospital_id),
        [],
        minimum_interval_seconds=3600,
    )
    unavailable = _recovery_eligibility(
        _recovery_payload("model", hospital_id),
        [
            _recovery_snapshot(
                "model",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
                qualifies=False,
                recovery_state="unavailable",
                reason="Decision Support unavailable.",
            )
        ],
        minimum_interval_seconds=3600,
    )

    assert missing["status"] == "unavailable"
    assert unavailable["status"] == "unavailable"
    assert "unavailable" in unavailable["reason"].casefold()


def test_one_qualifying_observation_is_pending():
    hospital_id = uuid4()
    eligibility = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            )
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "pending"
    assert eligibility["qualifying_observations"] == 1
    assert eligibility["next_eligible_at"] == "2026-03-01T11:00:00+00:00"


def test_observations_inside_minimum_interval_do_not_qualify_twice():
    hospital_id = uuid4()
    eligibility = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:59:59+00:00",
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "pending"
    assert eligibility["qualifying_observations"] == 1


def test_duplicate_and_cross_hospital_observations_cannot_qualify():
    hospital_id = uuid4()
    other_hospital_id = uuid4()
    duplicated = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )
    cross_hospital = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        [
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T10:00:00+00:00",
                hospital_id=other_hospital_id,
            ),
            _recovery_snapshot(
                "operational",
                observed_at="2026-03-01T11:00:00+00:00",
                hospital_id=other_hospital_id,
            ),
        ],
        minimum_interval_seconds=3600,
    )

    assert duplicated["status"] == "unavailable"
    assert "order" in duplicated["reason"]
    assert cross_hospital["status"] == "unavailable"
    assert "hospital scope" in cross_hospital["reason"]


def test_evidence_timestamps_cannot_be_accepted_out_of_order():
    hospital_id = uuid4()
    snapshots = [
        _recovery_snapshot(
            "operational",
            observed_at="2026-03-01T10:00:00+00:00",
            hospital_id=hospital_id,
        ),
        _recovery_snapshot(
            "operational",
            observed_at="2026-03-01T11:00:00+00:00",
            hospital_id=hospital_id,
        ),
    ]
    snapshots[0].metrics["evidence_as_of"] = "2026-03-01T11:00:00+00:00"
    snapshots[1].metrics["evidence_as_of"] = "2026-03-01T10:00:00+00:00"

    eligibility = _recovery_eligibility(
        _recovery_payload("operational", hospital_id),
        snapshots,
        minimum_interval_seconds=3600,
    )

    assert eligibility["status"] == "unavailable"
    assert "out of order" in eligibility["reason"]


@pytest.mark.parametrize("source", ["operational", "model", "combined"])
def test_monitoring_captures_only_the_recommendation_trigger_sources(
    monkeypatch, source
):
    hospital_id = uuid4()
    recommendation = SimpleNamespace(
        id=uuid4(),
        assessment_id=uuid4(),
        status="approved",
        version=1,
        updated_at=None,
        payload={
            "target_hospital_id": str(hospital_id),
            "trigger_source": source,
            "baseline_observed_pressure_severity": "high",
            "baseline_model_pressure_severity": "high",
            "pressure_thresholds": {
                "high_occupancy_percent": 90,
                "medium_occupancy_percent": 80,
            },
        },
    )

    class FakeRepository:
        saved_snapshot = None

        def get_accessible_recommendation(self, *args, **kwargs):
            return recommendation

        def get_recovery_by_request(self, *args, **kwargs):
            return None

        def list_recovery_snapshots(self, *args, **kwargs):
            return []

        def add_recovery_snapshot(self, **kwargs):
            self.saved_snapshot = kwargs

        def add_decision(self, **kwargs):
            return None

    class FakeSession:
        committed = False

        def rollback(self):
            return None

        def commit(self):
            self.committed = True

        def refresh(self, item):
            return None

    times = iter(
        [
            datetime(2026, 3, 1, 10, minute, tzinfo=timezone.utc)
            for minute in range(5)
        ]
    )
    monkeypatch.setattr(
        "app.services.surge_resilience_service._now_utc",
        lambda: next(times),
    )
    monkeypatch.setattr(
        "app.services.surge_resilience_service._load_operational_snapshots",
        lambda db, ids, as_of: {
            hospital_id: {
                "hospital_id": str(hospital_id),
                "name": "North Hospital",
                "current": {"occupied_beds": 0, "total_beds": 100},
                "departments": [],
            }
        },
    )
    monkeypatch.setattr(
        "app.services.surge_resilience_service.get_decision_support",
        lambda db, user: {
            "overall_status": "Stable",
            "departments": [],
        },
    )

    session = FakeSession()
    service = SurgeResilienceService(db=session)
    repository = FakeRepository()
    service.repository = repository
    service._lifecycle_response = lambda item: {"recommendation": item}
    user = SimpleNamespace(id=uuid4(), role="Admin", hospital_id=None)

    service.monitor_recommendation(
        user,
        recommendation.id,
        RecoveryMonitorRequest(
            source=source,
            idempotency_key=f"monitor-{source}",
        ),
    )

    assert session.committed
    assert repository.saved_snapshot["source"] == source
    assert repository.saved_snapshot["comparison"]["qualifies"] is True
    if source in {"operational", "combined"}:
        assert "operational" in repository.saved_snapshot["metrics"]
    if source in {"model", "combined"}:
        assert "model" in repository.saved_snapshot["metrics"]


def test_monitoring_rejects_stale_evidence_before_persisting(monkeypatch):
    hospital_id = uuid4()
    recommendation = SimpleNamespace(
        id=uuid4(),
        assessment_id=uuid4(),
        status="monitoring",
        version=2,
        updated_at=None,
        payload={
            "target_hospital_id": str(hospital_id),
            "trigger_source": "model",
            "baseline_model_pressure_severity": "high",
            "pressure_thresholds": {
                "high_occupancy_percent": 90,
                "medium_occupancy_percent": 80,
            },
        },
    )
    previous = _recovery_snapshot(
        "model",
        observed_at="2026-03-01T12:00:00+00:00",
        hospital_id=hospital_id,
    )
    previous.metrics["evidence_as_of"] = "2026-03-01T12:00:00+00:00"

    class FakeRepository:
        def get_accessible_recommendation(self, *args, **kwargs):
            return recommendation

        def get_recovery_by_request(self, *args, **kwargs):
            return None

        def list_recovery_snapshots(self, *args, **kwargs):
            return [previous]

        def add_recovery_snapshot(self, **kwargs):
            raise AssertionError("Stale evidence must not be persisted.")

    class FakeSession:
        committed = False

        def rollback(self):
            return None

        def commit(self):
            self.committed = True

        def refresh(self, item):
            return None

    now = datetime(2026, 3, 1, 10, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "app.services.surge_resilience_service._now_utc",
        lambda: now,
    )
    monkeypatch.setattr(
        "app.services.surge_resilience_service.get_decision_support",
        lambda db, user: {
            "overall_status": "Stable",
            "departments": [],
        },
    )
    session = FakeSession()
    service = SurgeResilienceService(db=session)
    service.repository = FakeRepository()

    with pytest.raises(HTTPException) as error:
        service.monitor_recommendation(
            SimpleNamespace(id=uuid4(), role="Admin", hospital_id=None),
            recommendation.id,
            RecoveryMonitorRequest(
                source="model",
                idempotency_key="stale-monitor",
            ),
        )

    assert error.value.status_code == 409
    assert "stale or out of order" in error.value.detail
    assert not session.committed


def test_missing_model_evidence_is_recorded_as_unavailable(monkeypatch):
    hospital_id = uuid4()
    recommendation = SimpleNamespace(
        id=uuid4(),
        assessment_id=uuid4(),
        status="approved",
        version=1,
        updated_at=None,
        payload={
            "target_hospital_id": str(hospital_id),
            "trigger_source": "model",
            "baseline_model_pressure_severity": "high",
            "pressure_thresholds": {
                "high_occupancy_percent": 90,
                "medium_occupancy_percent": 80,
            },
        },
    )

    class FakeRepository:
        saved_snapshot = None

        def get_accessible_recommendation(self, *args, **kwargs):
            return recommendation

        def get_recovery_by_request(self, *args, **kwargs):
            return None

        def list_recovery_snapshots(self, *args, **kwargs):
            return []

        def add_recovery_snapshot(self, **kwargs):
            self.saved_snapshot = kwargs

        def add_decision(self, **kwargs):
            return None

    class FakeSession:
        def rollback(self):
            return None

        def commit(self):
            return None

        def refresh(self, item):
            return None

    times = iter(
        [
            datetime(2026, 3, 1, 10, minute, tzinfo=timezone.utc)
            for minute in range(4)
        ]
    )
    monkeypatch.setattr(
        "app.services.surge_resilience_service._now_utc",
        lambda: next(times),
    )

    def unavailable_decision_support(db, user):
        raise HTTPException(
            status_code=422,
            detail="No usable department evidence.",
        )

    monkeypatch.setattr(
        "app.services.surge_resilience_service.get_decision_support",
        unavailable_decision_support,
    )
    service = SurgeResilienceService(db=FakeSession())
    repository = FakeRepository()
    service.repository = repository
    service._lifecycle_response = lambda item: {"recommendation": item}

    service.monitor_recommendation(
        SimpleNamespace(id=uuid4(), role="Admin", hospital_id=None),
        recommendation.id,
        RecoveryMonitorRequest(
            source="model",
            idempotency_key="model-evidence-unavailable",
        ),
    )

    assert repository.saved_snapshot["recovery_state"] == "unavailable"
    assert not repository.saved_snapshot["comparison"]["qualifies"]
    assert "No usable department evidence" in repository.saved_snapshot[
        "comparison"
    ]["reason"]


def test_recommendation_transitions_require_review_before_approval():
    assert (
        validate_recommendation_transition("generated", "review")
        == "under_review"
    )
    assert (
        validate_recommendation_transition("under_review", "approve")
        == "approved"
    )
    with pytest.raises(HTTPException) as error:
        validate_recommendation_transition("generated", "approve")
    assert error.value.status_code == 409


def test_cancellation_does_not_make_a_recommendation_resolved():
    assert (
        validate_recommendation_transition("monitoring", "cancel")
        == "cancelled"
    )
    with pytest.raises(HTTPException) as error:
        validate_recommendation_transition("cancelled", "resolve")
    assert error.value.status_code == 409


def test_resolution_requires_authorized_human():
    service = SurgeResilienceService(db=object())
    doctor = SimpleNamespace(role="Doctor")

    with pytest.raises(HTTPException) as error:
        service.resolve_recommendation(
            doctor,
            uuid4(),
            RecommendationResolveRequest(
                reason="Reviewed recovery evidence.",
                idempotency_key="resolution-1",
            ),
        )

    assert error.value.status_code == 403


def test_repeated_resolution_of_terminal_recommendation_is_rejected():
    recommendation = SimpleNamespace(
        id=uuid4(),
        status="resolved",
        payload={},
    )

    class FakeRepository:
        def get_accessible_recommendation(self, *args, **kwargs):
            return recommendation

        def get_decision_by_request(self, *args, **kwargs):
            return None

        def list_recovery_snapshots(self, *args, **kwargs):
            return []

    service = SurgeResilienceService(db=object())
    service.repository = FakeRepository()

    with pytest.raises(HTTPException) as error:
        service.resolve_recommendation(
            SimpleNamespace(role="Admin", hospital_id=None),
            recommendation.id,
            RecommendationResolveRequest(
                reason="Repeat resolution.",
                idempotency_key="resolution-2",
            ),
        )

    assert error.value.status_code == 409


def test_coordination_weights_are_normalized_and_nonzero():
    weights = CoordinationWeights(
        capacity=0.4,
        department_label_match=0.2,
        workforce_signal=0.2,
    ).normalized()
    assert weights == {
        "capacity": 0.5,
        "department_label_match": 0.25,
        "workforce_signal": 0.25,
    }
    with pytest.raises(ValidationError):
        CoordinationWeights(
            capacity=0,
            department_label_match=0,
            workforce_signal=0,
        )


def test_pressure_thresholds_must_be_ordered():
    with pytest.raises(ValidationError):
        PressureThresholds(
            high_occupancy_percent=80,
            medium_occupancy_percent=80,
        )


def test_assessment_defaults_are_hypothetical_and_bounded():
    request = NetworkSurgeAssessmentCreate(idempotency_key="test-key")
    assert len(request.scenarios) == 3
    assert request.scenarios[1].demand_change_percentage == 10
    assert request.scenarios[2].doctor_change == 1
    assert request.scenarios[2].nurse_change == 2
    with pytest.raises(ValidationError):
        NetworkSurgeAssessmentCreate(
            idempotency_key="invalid",
            scenarios=[
                {
                    "name": "outside supported demand range",
                    "demand_change_percentage": 101,
                    "doctor_change": 0,
                    "nurse_change": 0,
                }
            ],
        )


def test_assessment_rejects_duplicate_scenario_names():
    with pytest.raises(ValidationError, match="unique"):
        NetworkSurgeAssessmentCreate(
            idempotency_key="duplicate-scenarios",
            scenarios=[
                {
                    "name": "Current operations",
                    "demand_change_percentage": 0,
                    "doctor_change": 0,
                    "nurse_change": 0,
                },
                {
                    "name": " current operations ",
                    "demand_change_percentage": 10,
                    "doctor_change": 0,
                    "nurse_change": 0,
                },
            ],
        )


def test_support_ranking_exposes_inputs_and_unverified_compatibility():
    target = {
        "hospital_id": "target",
        "departments": [{"name": "Emergency"}],
    }
    hospitals = [
        {
            "hospital_id": "target",
            "name": "Target",
            "city": "A",
            "departments": [{"name": "Emergency"}],
            "current": {
                "potential_receiving_beds": 1,
                "available_beds": 1,
                "active_staff": 1,
            },
        },
        {
            "hospital_id": "candidate-a",
            "name": "Candidate A",
            "city": "B",
            "departments": [{"name": "Emergency"}],
            "current": {
                "potential_receiving_beds": 4,
                "available_beds": 4,
                "active_staff": 2,
            },
        },
        {
            "hospital_id": "candidate-b",
            "name": "Candidate B",
            "city": "C",
            "departments": [{"name": "Surgery"}],
            "current": {
                "potential_receiving_beds": 2,
                "available_beds": 2,
                "active_staff": 1,
            },
        },
    ]

    ranked = _rank_support_options(
        target,
        hospitals,
        {
            "capacity": 0.6,
            "department_label_match": 0.25,
            "workforce_signal": 0.15,
        },
    )

    assert [item["hospital_id"] for item in ranked] == [
        "candidate-a",
        "candidate-b",
    ]
    assert ranked[0]["clinical_compatibility"] == "unverified"
    assert ranked[0]["verified_receiving_capacity"] == 0
    assert ranked[0]["score_components"]["department_label_match"] == 1
    assert ranked[1]["score_components"]["department_label_match"] == 0


def test_hospital_admin_scope_cannot_be_expanded():
    own_hospital_id = uuid4()
    other_hospital_id = uuid4()
    service = SurgeResilienceService(db=object())
    hospital_admin = SimpleNamespace(
        role="HospitalAdmin", hospital_id=own_hospital_id
    )

    assert service._resolve_hospital_scope(hospital_admin, None) == [
        own_hospital_id
    ]
    with pytest.raises(HTTPException) as error:
        service._resolve_hospital_scope(
            hospital_admin, [other_hospital_id]
        )
    assert error.value.status_code == 404


def test_assessment_idempotency_rejects_reused_key_with_changed_inputs():
    request = NetworkSurgeAssessmentCreate(idempotency_key="same-key")
    snapshot = {
        "scope": {
            "requested_hospital_ids": None,
            "coordination_weights": request.coordination_weights.normalized(),
            "pressure_thresholds": request.pressure_thresholds.model_dump(),
        },
        "scenario_inputs": [item.model_dump() for item in request.scenarios],
    }
    service = SurgeResilienceService(db=object())
    service._validate_assessment_idempotency(
        SimpleNamespace(snapshot=snapshot), request
    )

    changed_request = request.model_copy(
        update={
            "pressure_thresholds": PressureThresholds(
                high_occupancy_percent=95,
                medium_occupancy_percent=80,
            )
        }
    )
    with pytest.raises(HTTPException) as error:
        service._validate_assessment_idempotency(
            SimpleNamespace(snapshot=snapshot), changed_request
        )
    assert error.value.status_code == 409


@pytest.mark.parametrize(
    "method_name",
    ["get_accessible_assessment", "get_accessible_recommendation"],
)
def test_non_admin_repository_scope_requires_exact_single_hospital(
    method_name,
):
    class CaptureSession:
        statement = None

        def scalar(self, statement):
            self.statement = statement
            return None

    session = CaptureSession()
    repository = SurgeResilienceRepository(session)
    record_id = uuid4()
    hospital_id = uuid4()
    method = getattr(repository, method_name)
    if method_name == "get_accessible_recommendation":
        method(
            record_id,
            is_admin=False,
            hospital_id=hospital_id,
        )
    else:
        method(
            record_id,
            is_admin=False,
            hospital_id=hospital_id,
        )

    sql = str(
        session.statement.compile(dialect=postgresql.dialect())
    ).lower()
    assert "hospital_id =" in sql
    assert "hospital_id !=" in sql
