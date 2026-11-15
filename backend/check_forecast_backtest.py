
from datetime import date, timedelta

from app.db.session import SessionLocal
from app.services.forecasting_service import (
    HISTORICAL_DAYS,
    _get_daily_counts,
    _build_history,
    _rolling_origin_backtest,
)
from app.db.models.patient import Patient

today = date.today()
start_date = today - timedelta(days=HISTORICAL_DAYS)

with SessionLocal() as db:
    daily_counts = _get_daily_counts(
        db=db,
        model=Patient,
        timestamp_column=Patient.created_at,
        start_date=start_date,
        end_date=today,
        hospital_id=None,
        is_admin=True,
    )

    history = _build_history(
        daily_counts,
        start_date,
        today,
    ).rename(columns={"value": "patients"})

    print("History start:", history["date"].min())
    print("History end:", history["date"].max())
    print("History days:", len(history))
    print("Recorded event days:", len(daily_counts))
    print("Days without matching records:", len(history) - len(daily_counts))

    result = _rolling_origin_backtest(
        history=history,
        target_column="patients",
        holdout_days=7,
        min_training_days=28,
    )

    print("\nRolling-origin backtest:")
    for key, value in result.items():
        print(f"{key}: {value}")
