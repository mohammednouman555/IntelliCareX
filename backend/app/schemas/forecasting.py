
from pydantic import BaseModel


class ForecastPoint(BaseModel):
    date: str
    actual: float | None = None
    forecast: float | None = None


class DepartmentForecast(BaseModel):
    department: str
    forecast: float


class MetricForecastStatus(BaseModel):
    status: str
    message: str | None = None


class DemandForecastResponse(BaseModel):
    data_source: str
    forecast_horizon_days: int

    historical_data: list[ForecastPoint]
    forecast_data: list[ForecastPoint]

    total_forecast_patients: float | None
    total_forecast_appointments: float | None
    total_forecast_admissions: float | None

    metric_status: dict[str, MetricForecastStatus]

    department_forecasts: list[DepartmentForecast]
