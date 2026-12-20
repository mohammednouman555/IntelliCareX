
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.simulation import SimulationStatus
from app.services.simulation_clock_service import (
    SimulationClockService,
)
from app.services.simulation_scheduler import (
    SimulationScheduler,
    SimulationSchedulerError,
)
from app.schemas.simulation import (
    SimulationEventSchedule,
    SimulationSettings,
)


def make_run(
    speed=1.0,
    status=SimulationStatus.RUNNING,
    duration_minutes=60,
):
    now = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)

    return SimpleNamespace(
        simulated_time=now,
        last_clock_tick_at=now,
        speed_multiplier=speed,
        status=status,
        started_at=now,
        duration_minutes=duration_minutes,
        finished_at=None,
    )


def test_clock_advances_at_one_x():
    run = make_run()
    now = run.last_clock_tick_at + timedelta(seconds=60)

    result = SimulationClockService.advance_run(run, now)

    assert result == run.simulated_time
    assert result == datetime(
        2026, 1, 1, 10, 1, tzinfo=timezone.utc
    )


def test_clock_advances_at_ten_x():
    run = make_run(speed=10)
    now = run.last_clock_tick_at + timedelta(seconds=60)

    SimulationClockService.advance_run(run, now)

    assert run.simulated_time == datetime(
        2026, 1, 1, 10, 10, tzinfo=timezone.utc
    )


def test_clock_does_not_advance_when_paused():
    run = make_run(status=SimulationStatus.PAUSED)
    original_time = run.simulated_time

    result = SimulationClockService.advance_run(
        run,
        original_time + timedelta(seconds=60),
    )

    assert result == original_time
    assert run.simulated_time == original_time


def test_clock_does_not_move_backwards():
    run = make_run()
    original_time = run.simulated_time

    SimulationClockService.advance_run(
        run,
        original_time - timedelta(seconds=10),
    )

    assert run.simulated_time == original_time


def test_clock_clamps_to_duration_and_completes_run():
    run = make_run(speed=10, duration_minutes=1)
    now = run.last_clock_tick_at + timedelta(seconds=10)

    SimulationClockService.advance_run(run, now)

    assert run.simulated_time == datetime(
        2026, 1, 1, 10, 1, tzinfo=timezone.utc
    )
    assert run.status == SimulationStatus.COMPLETED
    assert run.finished_at == now
    assert run.last_clock_tick_at is None


def test_clock_does_not_resume_completed_run():
    run = make_run(status=SimulationStatus.COMPLETED)
    original_time = run.simulated_time

    SimulationClockService.advance_run(
        run,
        original_time + timedelta(hours=1),
    )

    assert run.simulated_time == original_time


def test_resume_preserves_simulated_time():
    run = make_run(status=SimulationStatus.PAUSED)
    original_time = run.simulated_time

    SimulationClockService.resume_run(
        run,
        original_time + timedelta(seconds=30),
    )

    assert run.simulated_time == original_time
    assert run.last_clock_tick_at == original_time + timedelta(seconds=30)


def test_scheduler_rejects_naive_datetime():
    with pytest.raises(SimulationSchedulerError):
        SimulationScheduler._validate_datetime(
            datetime(2026, 1, 1, 10, 0)
        )


def test_scheduler_accepts_aware_datetime():
    value = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)

    result = SimulationScheduler._validate_datetime(value)

    assert result == value


def test_event_schedule_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        SimulationEventSchedule(
            event_type="patient_arrival",
            idempotency_key="naive-event",
            scheduled_at=datetime(2026, 1, 1, 10, 0),
        )


def test_event_schedule_rejects_non_finite_delay():
    with pytest.raises(ValueError):
        SimulationEventSchedule(
            event_type="patient_arrival",
            idempotency_key="infinite-delay",
            delay_seconds=float("inf"),
        )


def test_event_schedule_rejects_missing_operation_fields():
    with pytest.raises(ValueError, match="Invalid payload"):
        SimulationEventSchedule(
            event_type="bed_allocation",
            idempotency_key="missing-bed-payload",
            delay_seconds=0,
            payload={},
        )


def test_event_schedule_rejects_naive_payload_datetime():
    with pytest.raises(ValueError, match="timezone"):
        SimulationEventSchedule(
            event_type="admission",
            idempotency_key="naive-admission-time",
            delay_seconds=0,
            payload={
                "patient_id": str(uuid4()),
                "bed_id": str(uuid4()),
                "admission_time": "2026-01-01T10:00:00",
            },
        )


def test_historical_replay_start_requires_timezone():
    with pytest.raises(ValueError, match="timezone"):
        SimulationSettings.model_validate(
            {"start_at": "2020-01-01T10:00:00"}
        )


def test_historical_replay_start_rejects_future_timestamp():
    future = datetime.now(timezone.utc) + timedelta(days=1)

    with pytest.raises(ValueError, match="future"):
        SimulationSettings.model_validate({"start_at": future})


def test_workload_settings_validate_bounds_and_defaults():
    settings = SimulationSettings.model_validate({})

    assert settings.workload.enabled is False
    assert settings.workload.arrival_interval_minutes == 30

    with pytest.raises(ValueError):
        SimulationSettings.model_validate(
            {"workload": {"arrival_interval_minutes": 0}}
        )


@pytest.mark.parametrize("delay", [-1, float("nan"), float("inf")])
def test_scheduler_rejects_invalid_delays_before_database_access(delay):
    scheduler = SimulationScheduler(db=None)

    with pytest.raises(SimulationSchedulerError, match="finite"):
        scheduler.schedule_after(
            run_id=uuid4(),
            event_type="patient_arrival",
            idempotency_key="invalid-delay",
            delay_seconds=delay,
        )
