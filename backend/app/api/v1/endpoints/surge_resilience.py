from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.db.session import get_db
from app.schemas.surge_resilience import (
    NetworkSurgeAssessmentCreate,
    NetworkSurgeAssessmentListResponse,
    NetworkSurgeAssessmentResponse,
    NetworkSurgeRecommendationListResponse,
    RecommendationDecisionRequest,
    RecommendationLifecycleResponse,
    RecommendationResolveRequest,
    RecommendationReviewRequest,
    RecoveryMonitorRequest,
)
from app.services.surge_resilience_service import SurgeResilienceService


router = APIRouter(
    prefix="/network-resilience",
    tags=["Network Surge Resilience"],
)


def get_service(db: Session = Depends(get_db)) -> SurgeResilienceService:
    return SurgeResilienceService(db)


@router.post(
    "/assessments",
    response_model=NetworkSurgeAssessmentResponse,
)
def create_assessment(
    request: NetworkSurgeAssessmentCreate,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.create_assessment(current_user, request)


@router.get(
    "/assessments",
    response_model=NetworkSurgeAssessmentListResponse,
)
def list_assessments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.list_assessments(
        current_user, limit=limit, offset=offset
    )


@router.get(
    "/assessments/{assessment_id}",
    response_model=NetworkSurgeAssessmentResponse,
)
def get_assessment(
    assessment_id: UUID,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.get_assessment(current_user, assessment_id)


@router.get(
    "/recommendations",
    response_model=NetworkSurgeRecommendationListResponse,
)
def list_recommendations(
    status_filter: Literal[
        "generated",
        "under_review",
        "approved",
        "rejected",
        "monitoring",
        "resolved",
        "cancelled",
    ]
    | None = Query(default=None, alias="status"),
    assessment_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.list_recommendations(
        current_user,
        status_filter=status_filter,
        assessment_id=assessment_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/recommendations/{recommendation_id}",
    response_model=RecommendationLifecycleResponse,
)
def get_recommendation(
    recommendation_id: UUID,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.get_recommendation(current_user, recommendation_id)


@router.post(
    "/recommendations/{recommendation_id}/review",
    response_model=RecommendationLifecycleResponse,
)
def review_recommendation(
    recommendation_id: UUID,
    request: RecommendationReviewRequest,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.review_recommendation(
        current_user, recommendation_id, request
    )


@router.post(
    "/recommendations/{recommendation_id}/decisions",
    response_model=RecommendationLifecycleResponse,
)
def decide_recommendation(
    recommendation_id: UUID,
    request: RecommendationDecisionRequest,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.decide_recommendation(
        current_user, recommendation_id, request
    )


@router.post(
    "/recommendations/{recommendation_id}/monitor",
    response_model=RecommendationLifecycleResponse,
)
def monitor_recommendation(
    recommendation_id: UUID,
    request: RecoveryMonitorRequest,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.monitor_recommendation(
        current_user, recommendation_id, request
    )


@router.post(
    "/recommendations/{recommendation_id}/resolve",
    response_model=RecommendationLifecycleResponse,
)
def resolve_recommendation(
    recommendation_id: UUID,
    request: RecommendationResolveRequest,
    service: SurgeResilienceService = Depends(get_service),
    current_user=Depends(get_current_user),
):
    return service.resolve_recommendation(
        current_user, recommendation_id, request
    )
