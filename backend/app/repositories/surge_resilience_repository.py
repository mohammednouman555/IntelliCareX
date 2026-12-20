from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.db.models.surge_resilience import (
    NetworkSurgeAssessment,
    NetworkSurgeAssessmentHospital,
    NetworkSurgeDecision,
    NetworkSurgeRecommendation,
    NetworkSurgeRecommendationHospital,
    NetworkSurgeRecoverySnapshot,
)


class SurgeResilienceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_assessment_by_request(
        self, user_id: UUID, idempotency_key: str
    ) -> NetworkSurgeAssessment | None:
        return self.db.scalar(
            select(NetworkSurgeAssessment).where(
                NetworkSurgeAssessment.created_by == user_id,
                NetworkSurgeAssessment.idempotency_key == idempotency_key,
            )
        )

    def get_assessment(
        self, assessment_id: UUID
    ) -> NetworkSurgeAssessment | None:
        return self.db.get(NetworkSurgeAssessment, assessment_id)

    def get_assessment_hospital_ids(
        self, assessment_id: UUID
    ) -> list[UUID]:
        return list(
            self.db.scalars(
                select(NetworkSurgeAssessmentHospital.hospital_id).where(
                    NetworkSurgeAssessmentHospital.assessment_id
                    == assessment_id
                )
            ).all()
        )

    def add_assessment_hospitals(
        self, assessment_id: UUID, hospital_ids: list[UUID]
    ) -> None:
        self.db.add_all(
            [
                NetworkSurgeAssessmentHospital(
                    assessment_id=assessment_id, hospital_id=hospital_id
                )
                for hospital_id in hospital_ids
            ]
        )

    def add_assessment(
        self,
        *,
        created_by: UUID,
        idempotency_key: str,
        hospital_ids: list[UUID],
        data_as_of,
        snapshot: dict,
    ) -> NetworkSurgeAssessment:
        assessment = NetworkSurgeAssessment(
            created_by=created_by,
            idempotency_key=idempotency_key,
            scope_size=len(hospital_ids),
            data_as_of=data_as_of,
            snapshot=snapshot,
        )
        self.db.add(assessment)
        self.db.flush()
        self.add_assessment_hospitals(assessment.id, hospital_ids)
        return assessment

    def add_recommendation(
        self,
        *,
        assessment_id: UUID,
        category: str,
        severity: str,
        title: str,
        explanation: str,
        payload: dict,
        hospital_roles: dict[UUID, str],
    ) -> NetworkSurgeRecommendation:
        recommendation = NetworkSurgeRecommendation(
            assessment_id=assessment_id,
            category=category,
            severity=severity,
            title=title,
            explanation=explanation,
            payload=payload,
        )
        self.db.add(recommendation)
        self.db.flush()
        self.db.add_all(
            [
                NetworkSurgeRecommendationHospital(
                    recommendation_id=recommendation.id,
                    hospital_id=hospital_id,
                    role=role,
                )
                for hospital_id, role in hospital_roles.items()
            ]
        )
        return recommendation

    def add_decision(
        self,
        *,
        recommendation_id: UUID,
        actor_user_id: UUID,
        action: str,
        reason: str,
        idempotency_key: str,
    ) -> NetworkSurgeDecision:
        decision = NetworkSurgeDecision(
            recommendation_id=recommendation_id,
            actor_user_id=actor_user_id,
            action=action,
            reason=reason,
            idempotency_key=idempotency_key,
        )
        self.db.add(decision)
        return decision

    def add_recovery_snapshot(
        self,
        *,
        recommendation_id: UUID,
        captured_by: UUID,
        idempotency_key: str,
        source: str,
        recovery_state: str,
        metrics: dict,
        comparison: dict,
    ) -> NetworkSurgeRecoverySnapshot:
        snapshot = NetworkSurgeRecoverySnapshot(
            recommendation_id=recommendation_id,
            captured_by=captured_by,
            idempotency_key=idempotency_key,
            source=source,
            recovery_state=recovery_state,
            metrics=metrics,
            comparison=comparison,
        )
        self.db.add(snapshot)
        return snapshot

    def get_recommendation(
        self, recommendation_id: UUID, *, lock: bool = False
    ) -> NetworkSurgeRecommendation | None:
        statement = select(NetworkSurgeRecommendation).where(
            NetworkSurgeRecommendation.id == recommendation_id
        )
        if lock:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def get_accessible_assessment(
        self,
        assessment_id: UUID,
        *,
        is_admin: bool,
        hospital_id: UUID | None,
    ) -> NetworkSurgeAssessment | None:
        statement = select(NetworkSurgeAssessment).where(
            NetworkSurgeAssessment.id == assessment_id
        )
        if not is_admin:
            if hospital_id is None:
                return None
            has_hospital = exists(
                select(1).where(
                    NetworkSurgeAssessmentHospital.assessment_id
                    == NetworkSurgeAssessment.id,
                    NetworkSurgeAssessmentHospital.hospital_id == hospital_id,
                )
            )
            has_other_hospital = exists(
                select(1).where(
                    NetworkSurgeAssessmentHospital.assessment_id
                    == NetworkSurgeAssessment.id,
                    NetworkSurgeAssessmentHospital.hospital_id != hospital_id,
                )
            )
            statement = statement.where(has_hospital, ~has_other_hospital)
        return self.db.scalar(statement)

    def get_accessible_recommendation(
        self,
        recommendation_id: UUID,
        *,
        is_admin: bool,
        hospital_id: UUID | None,
        lock: bool = False,
    ) -> NetworkSurgeRecommendation | None:
        statement = select(NetworkSurgeRecommendation).where(
            NetworkSurgeRecommendation.id == recommendation_id
        )
        if not is_admin:
            if hospital_id is None:
                return None
            has_hospital = exists(
                select(1).where(
                    NetworkSurgeRecommendationHospital.recommendation_id
                    == NetworkSurgeRecommendation.id,
                    NetworkSurgeRecommendationHospital.hospital_id
                    == hospital_id,
                )
            )
            has_other_hospital = exists(
                select(1).where(
                    NetworkSurgeRecommendationHospital.recommendation_id
                    == NetworkSurgeRecommendation.id,
                    NetworkSurgeRecommendationHospital.hospital_id
                    != hospital_id,
                )
            )
            statement = statement.where(has_hospital, ~has_other_hospital)
        if lock:
            statement = statement.with_for_update()
        return self.db.scalar(statement)

    def get_assessment_recommendations(
        self, assessment_id: UUID
    ) -> list[NetworkSurgeRecommendation]:
        return list(
            self.db.scalars(
                select(NetworkSurgeRecommendation)
                .where(
                    NetworkSurgeRecommendation.assessment_id == assessment_id
                )
                .order_by(
                    NetworkSurgeRecommendation.created_at,
                    NetworkSurgeRecommendation.id,
                )
            ).all()
        )

    def list_assessments(
        self,
        *,
        is_admin: bool,
        hospital_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[NetworkSurgeAssessment], int]:
        statement = select(NetworkSurgeAssessment)
        count_statement = select(func.count(NetworkSurgeAssessment.id))
        if not is_admin:
            if hospital_id is None:
                return [], 0
            accessible = exists(
                select(1).where(
                    NetworkSurgeAssessmentHospital.assessment_id
                    == NetworkSurgeAssessment.id,
                    NetworkSurgeAssessmentHospital.hospital_id == hospital_id,
                )
            )
            cross_hospital = exists(
                select(1).where(
                    NetworkSurgeAssessmentHospital.assessment_id
                    == NetworkSurgeAssessment.id,
                    NetworkSurgeAssessmentHospital.hospital_id != hospital_id,
                )
            )
            statement = statement.where(accessible, ~cross_hospital)
            count_statement = count_statement.where(
                accessible, ~cross_hospital
            )
        total = self.db.scalar(count_statement) or 0
        items = list(
            self.db.scalars(
                statement.order_by(
                    NetworkSurgeAssessment.created_at.desc(),
                    NetworkSurgeAssessment.id.desc(),
                )
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def list_recommendations(
        self,
        *,
        is_admin: bool,
        hospital_id: UUID | None,
        status: str | None,
        assessment_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[NetworkSurgeRecommendation], int]:
        statement = select(NetworkSurgeRecommendation)
        count_statement = select(func.count(NetworkSurgeRecommendation.id))
        if status:
            condition = NetworkSurgeRecommendation.status == status
            statement = statement.where(condition)
            count_statement = count_statement.where(condition)
        if assessment_id:
            condition = (
                NetworkSurgeRecommendation.assessment_id == assessment_id
            )
            statement = statement.where(condition)
            count_statement = count_statement.where(condition)
        if not is_admin:
            if hospital_id is None:
                return [], 0
            has_hospital = exists(
                select(1).where(
                    NetworkSurgeRecommendationHospital.recommendation_id
                    == NetworkSurgeRecommendation.id,
                    NetworkSurgeRecommendationHospital.hospital_id
                    == hospital_id,
                )
            )
            has_other_hospital = exists(
                select(1).where(
                    NetworkSurgeRecommendationHospital.recommendation_id
                    == NetworkSurgeRecommendation.id,
                    NetworkSurgeRecommendationHospital.hospital_id
                    != hospital_id,
                )
            )
            statement = statement.where(has_hospital, ~has_other_hospital)
            count_statement = count_statement.where(
                has_hospital, ~has_other_hospital
            )
        total = self.db.scalar(count_statement) or 0
        items = list(
            self.db.scalars(
                statement.order_by(
                    NetworkSurgeRecommendation.created_at.desc(),
                    NetworkSurgeRecommendation.id.desc(),
                )
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def get_decision_by_request(
        self, recommendation_id: UUID, idempotency_key: str
    ) -> NetworkSurgeDecision | None:
        return self.db.scalar(
            select(NetworkSurgeDecision).where(
                NetworkSurgeDecision.recommendation_id == recommendation_id,
                NetworkSurgeDecision.idempotency_key == idempotency_key,
            )
        )

    def get_recovery_by_request(
        self, recommendation_id: UUID, idempotency_key: str
    ) -> NetworkSurgeRecoverySnapshot | None:
        return self.db.scalar(
            select(NetworkSurgeRecoverySnapshot).where(
                NetworkSurgeRecoverySnapshot.recommendation_id
                == recommendation_id,
                NetworkSurgeRecoverySnapshot.idempotency_key
                == idempotency_key,
            )
        )

    def list_decisions(
        self, recommendation_id: UUID
    ) -> list[NetworkSurgeDecision]:
        return list(
            self.db.scalars(
                select(NetworkSurgeDecision)
                .where(
                    NetworkSurgeDecision.recommendation_id == recommendation_id
                )
                .order_by(
                    NetworkSurgeDecision.created_at,
                    NetworkSurgeDecision.id,
                )
            ).all()
        )

    def list_recovery_snapshots(
        self, recommendation_id: UUID
    ) -> list[NetworkSurgeRecoverySnapshot]:
        return list(
            self.db.scalars(
                select(NetworkSurgeRecoverySnapshot)
                .where(
                    NetworkSurgeRecoverySnapshot.recommendation_id
                    == recommendation_id
                )
                .order_by(
                    NetworkSurgeRecoverySnapshot.created_at,
                    NetworkSurgeRecoverySnapshot.id,
                )
            ).all()
        )

    def get_latest_recovery_snapshot(
        self, recommendation_id: UUID
    ) -> NetworkSurgeRecoverySnapshot | None:
        return self.db.scalar(
            select(NetworkSurgeRecoverySnapshot)
            .where(
                NetworkSurgeRecoverySnapshot.recommendation_id
                == recommendation_id
            )
            .order_by(
                NetworkSurgeRecoverySnapshot.created_at.desc(),
                NetworkSurgeRecoverySnapshot.id.desc(),
            )
            .limit(1)
        )
