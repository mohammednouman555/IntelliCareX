from fastapi import APIRouter, Depends, Query

from app.api.dependencies.rbac import require_roles
from app.services.security_anomaly_service import (
    detect_anomalies,
    generate_security_events,
)


router = APIRouter(
    prefix="/cyber-resilience",
    tags=["Cyber Resilience"],
)


@router.get("/overview")
def get_cyber_resilience_overview(
    event_count: int = Query(default=200, ge=50, le=1000),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    events = generate_security_events(event_count)
    results = detect_anomalies(events)

    anomalies = [
        result for result in results
        if result["is_anomaly"]
    ]

    critical = [
        result for result in results
        if result["risk_level"] == "Critical"
    ]

    high = [
        result for result in results
        if result["risk_level"] == "High"
    ]

    medium = [
        result for result in results
        if result["risk_level"] == "Medium"
    ]

    low = [
        result for result in results
        if result["risk_level"] == "Low"
    ]

    return {
        "data_source": "Synthetic security events for development",
        "total_events": len(results),
        "total_anomalies": len(anomalies),
        "risk_summary": {
            "critical": len(critical),
            "high": len(high),
            "medium": len(medium),
            "low": len(low),
        },
        "anomalies": anomalies,
    }