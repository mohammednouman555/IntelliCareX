from datetime import datetime, timedelta
from random import Random

from sklearn.ensemble import IsolationForest


RANDOM_SEED = 42


def generate_security_events(count: int = 200) -> list[dict]:
    """
    Generate synthetic security events for development and testing.

    These events are not real hospital security records.
    """
    random = Random(RANDOM_SEED)

    users = [
        "admin",
        "doctor_01",
        "doctor_02",
        "nurse_01",
        "nurse_02",
        "reception_01",
    ]

    event_types = [
        "login",
        "patient_access",
        "record_update",
        "api_request",
        "logout",
    ]

    base_time = datetime(2026, 1, 1, 8, 0, 0)

    events = []

    for index in range(count):
        timestamp = base_time + timedelta(
            minutes=random.randint(0, 60 * 24 * 30)
        )

        events.append(
            {
                "event_id": index + 1,
                "timestamp": timestamp,
                "user": random.choice(users),
                "event_type": random.choice(event_types),
                "failed_logins": random.randint(0, 2),
                "records_accessed": random.randint(1, 10),
                "api_requests": random.randint(1, 20),
                "outside_normal_hours": (
                    timestamp.hour < 7 or timestamp.hour >= 22
                ),
            }
        )

    return events


def _build_features(events: list[dict]) -> list[list[int]]:
    return [
        [
            event["failed_logins"],
            event["records_accessed"],
            event["api_requests"],
            int(event["outside_normal_hours"]),
        ]
        for event in events
    ]


def _calculate_risk(event: dict, is_anomaly: bool) -> tuple[str, int, list[str]]:
    score = 0
    reasons = []

    if event["failed_logins"] >= 2:
        score += 30
        reasons.append("Multiple failed login attempts")

    elif event["failed_logins"] == 1:
        score += 10
        reasons.append("Failed login attempt detected")

    if event["records_accessed"] >= 8:
        score += 25
        reasons.append("High number of patient records accessed")

    elif event["records_accessed"] >= 5:
        score += 10
        reasons.append("Elevated patient record access")

    if event["api_requests"] >= 18:
        score += 25
        reasons.append("High API request volume")

    elif event["api_requests"] >= 12:
        score += 10
        reasons.append("Elevated API request volume")

    if event["outside_normal_hours"]:
        score += 20
        reasons.append("Activity occurred outside normal hours")

    if is_anomaly:
        score += 10
        reasons.append("Machine-learning model classified the event as anomalous")

    score = min(score, 100)

    if score >= 80:
        risk_level = "Critical"
    elif score >= 60:
        risk_level = "High"
    elif score >= 30:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    if not reasons:
        reasons.append("No significant security indicators detected")

    return risk_level, score, reasons


def detect_anomalies(
    events: list[dict],
    contamination: float = 0.05,
) -> list[dict]:
    """
    Detect unusual security events using Isolation Forest
    and generate explainable risk assessments.
    """

    if not events:
        return []

    features = _build_features(events)

    model = IsolationForest(
        contamination=contamination,
        random_state=RANDOM_SEED,
    )

    predictions = model.fit_predict(features)
    scores = model.decision_function(features)

    results = []

    for event, prediction, anomaly_score in zip(
        events,
        predictions,
        scores,
    ):
        is_anomaly = prediction == -1

        risk_level, risk_score, reasons = _calculate_risk(
            event,
            is_anomaly,
        )

        results.append(
            {
                **event,
                "is_anomaly": bool(is_anomaly),
                "anomaly_score": round(float(anomaly_score), 4),
                "risk_level": risk_level,
                "risk_score": risk_score,
                "reasons": reasons,
            }
        )

    return results