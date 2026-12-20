from typing import Literal
import math
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SurgeScenarioInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    demand_change_percentage: float = Field(ge=-50, le=100)
    doctor_change: int = Field(ge=-10, le=10)
    nurse_change: int = Field(ge=-20, le=20)
    simulation_duration_hours: int = Field(default=24, ge=1, le=72)


class CoordinationWeights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capacity: float = Field(default=0.6, ge=0, le=1)
    department_label_match: float = Field(default=0.25, ge=0, le=1)
    workforce_signal: float = Field(default=0.15, ge=0, le=1)

    def normalized(self) -> dict[str, float]:
        total = (
            self.capacity
            + self.department_label_match
            + self.workforce_signal
        )
        return {
            "capacity": self.capacity / total,
            "department_label_match": self.department_label_match / total,
            "workforce_signal": self.workforce_signal / total,
        }

    @model_validator(mode="after")
    def validate_positive_total(self):
        weights = (
            self.capacity,
            self.department_label_match,
            self.workforce_signal,
        )
        if not all(math.isfinite(value) for value in weights) or sum(weights) <= 0:
            raise ValueError("At least one finite coordination weight must be positive")
        return self


class PressureThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    high_occupancy_percent: float = Field(
        default=90, ge=0, le=100, allow_inf_nan=False
    )
    medium_occupancy_percent: float = Field(
        default=80, ge=0, le=100, allow_inf_nan=False
    )

    @model_validator(mode="after")
    def validate_order(self):
        if self.high_occupancy_percent <= self.medium_occupancy_percent:
            raise ValueError(
                "The high occupancy threshold must exceed the medium threshold."
            )
        return self


class NetworkSurgeAssessmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=200)
    hospital_ids: list[UUID] | None = Field(default=None, max_length=12)
    scenarios: list[SurgeScenarioInput] = Field(
        default_factory=lambda: [
            SurgeScenarioInput(
                name="Continue current operations",
                demand_change_percentage=0,
                doctor_change=0,
                nurse_change=0,
            ),
            SurgeScenarioInput(
                name="Demand surge sensitivity (+10%)",
                demand_change_percentage=10,
                doctor_change=0,
                nurse_change=0,
            ),
            SurgeScenarioInput(
                name="Hypothetical staffing uplift",
                demand_change_percentage=0,
                doctor_change=1,
                nurse_change=2,
            ),
        ],
        min_length=1,
        max_length=5,
    )
    coordination_weights: CoordinationWeights = Field(
        default_factory=CoordinationWeights
    )
    pressure_thresholds: PressureThresholds = Field(
        default_factory=PressureThresholds
    )

    @model_validator(mode="after")
    def validate_scenario_names(self):
        names = [scenario.name.strip().casefold() for scenario in self.scenarios]
        if any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError("Scenario names must be non-empty and unique.")
        return self


class NetworkAssessmentListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    created_at: str
    data_as_of: str
    scope_size: int
    hospital_names: list[str]
    high_pressure_hospitals: int
    medium_pressure_hospitals: int
    recommendation_count: int


class NetworkSurgeAssessmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    created_at: str
    data_as_of: str
    report: dict
    recommendations: list[dict]


class NetworkSurgeAssessmentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[NetworkAssessmentListItem]
    total: int
    limit: int
    offset: int


class NetworkSurgeRecommendationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[dict]
    total: int
    limit: int
    offset: int


class RecommendationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=200)


class RecommendationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "cancel"]
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=200)


class RecoveryMonitorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["operational", "model", "combined", "simulation"] = (
        "operational"
    )
    idempotency_key: str = Field(min_length=1, max_length=190)
    note: str | None = Field(default=None, max_length=2000)


class RecoveryEligibilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "verified", "unavailable"]
    trigger_source: Literal["operational", "model", "combined", "unknown"]
    evidence_source: Literal[
        "operational", "model", "combined", "unavailable"
    ]
    qualifying_observations: int = Field(ge=0)
    required_observations: int = Field(default=2, ge=2)
    minimum_interval_seconds: int = Field(ge=60)
    next_eligible_at: str | None
    reason: str


class RecommendationResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=200)


class RecommendationLifecycleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recommendation: dict
    resolution_eligible: bool
    recovery_eligibility: RecoveryEligibilityResponse
    decisions: list[dict]
    recovery_snapshots: list[dict]
