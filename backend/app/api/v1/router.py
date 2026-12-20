from fastapi import APIRouter

from app.api.v1.endpoints.admissions import router as admissions_router
from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.appointments import router as appointments_router
from app.api.v1.endpoints.beds import router as beds_router
from app.api.v1.endpoints.dashboard import router as dashboard_router
from app.api.v1.endpoints.departments import router as departments_router
from app.api.v1.endpoints.patients import router as patients_router
from app.api.v1.endpoints.staff import router as staff_router
from app.api.v1.endpoints.forecasting import router as forecasting_router
from app.api.v1.endpoints.workforce import router as workforce_router
from app.api.v1.endpoints.explainability import router as explainability_router
from app.api.v1.endpoints.digital_twin import router as digital_twin_router
from app.api.v1.endpoints.decision_support import router as decision_support_router
from app.api.v1.endpoints.scenario_comparison import router as scenario_comparison_router
from app.api.v1.endpoints.fhir import router as fhir_router
from app.api.v1.endpoints.cyber_resilience import router as cyber_resilience_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.hospitals import router as hospitals_router
from app.api.v1.endpoints.data_refresh import router as data_refresh_router
from app.api.v1.endpoints.surge_resilience import router as surge_resilience_router
from app.api.v1.endpoints import simulation
from app.api.v1.endpoints.medical_equipment import router as medical_equipment_router
from app.api.v1.endpoints.resource_inventory import (
    pharmacy_router,
    supplies_router,
)


api_router = APIRouter()


api_router.include_router(patients_router)
api_router.include_router(departments_router)
api_router.include_router(staff_router)
api_router.include_router(beds_router)
api_router.include_router(appointments_router)
api_router.include_router(admissions_router)
api_router.include_router(dashboard_router)
api_router.include_router(analytics_router)
api_router.include_router(forecasting_router)
api_router.include_router(workforce_router)
api_router.include_router(explainability_router)
api_router.include_router(digital_twin_router)
api_router.include_router(decision_support_router)
api_router.include_router(scenario_comparison_router)
api_router.include_router(fhir_router)
api_router.include_router(cyber_resilience_router)
api_router.include_router(auth_router)
api_router.include_router(hospitals_router)
api_router.include_router(data_refresh_router)
api_router.include_router(simulation.router)
api_router.include_router(surge_resilience_router)
api_router.include_router(medical_equipment_router)
api_router.include_router(supplies_router)
api_router.include_router(pharmacy_router)