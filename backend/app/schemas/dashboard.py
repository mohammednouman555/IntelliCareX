from pydantic import BaseModel


class DepartmentActivity(BaseModel):
    department_id: str
    department_name: str
    department_code: str
    capacity: int
    total_beds: int
    occupied_beds: int
    available_beds: int
    utilization_percentage: float


class DashboardSummary(BaseModel):
    total_patients: int
    total_departments: int
    total_staff: int
    total_beds: int
    available_beds: int
    occupied_beds: int
    scheduled_appointments: int
    active_admissions: int
    department_activity: list[DepartmentActivity]