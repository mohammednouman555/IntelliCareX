
from pydantic import BaseModel


class WorkforceAllocation(BaseModel):
    department: str
    role: str
    forecast_demand: float
    required_staff: int
    available_pool: int
    allocated_staff: int
    shortage: int
    hospital_id: str | None = None
    hospital_name: str | None = None
    hospital_city: str | None = None


class WorkforceSummary(BaseModel):
    total_required_staff: int
    total_allocated_staff: int
    total_shortage: int
    optimization_status: str


class HospitalWorkforceResult(BaseModel):
    hospital_id: str
    hospital_name: str
    hospital_city: str | None = None
    summary: WorkforceSummary
    allocations: list[WorkforceAllocation]


class ExcludedWorkforceDepartment(BaseModel):
    department: str
    department_id: str
    reason: str


class WorkforceOptimizationResponse(BaseModel):
    data_source: str
    summary: WorkforceSummary
    allocations: list[WorkforceAllocation]
    hospitals: list[HospitalWorkforceResult]
    excluded_departments: list[ExcludedWorkforceDepartment]
