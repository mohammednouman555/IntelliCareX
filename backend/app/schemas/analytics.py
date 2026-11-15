from pydantic import BaseModel, ConfigDict, Field


class DepartmentAnalytics(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    department_id: str
    department_name: str
    department_code: str

    capacity: int = Field(ge=0)
    total_beds: int = Field(ge=0)
    occupied_beds: int = Field(ge=0)
    available_beds: int = Field(ge=0)

    utilization_percentage: float = Field(
        ge=0,
    )


class StaffDistribution(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    role: str
    count: int = Field(ge=0)


class AnalyticsOverview(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    total_patients: int = Field(ge=0)

    total_appointments: int = Field(ge=0)
    scheduled_appointments: int = Field(ge=0)
    completed_appointments: int = Field(ge=0)
    cancelled_appointments: int = Field(ge=0)

    total_admissions: int = Field(ge=0)
    active_admissions: int = Field(ge=0)
    discharged_admissions: int = Field(ge=0)

    total_beds: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    occupied_beds: int = Field(ge=0)

    overall_bed_utilization_percentage: float = Field(
        ge=0,
    )

    departments: list[DepartmentAnalytics]
    staff_distribution: list[StaffDistribution]