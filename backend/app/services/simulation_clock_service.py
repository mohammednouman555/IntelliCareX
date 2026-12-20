from datetime import datetime, timedelta, timezone

from app.db.models.simulation import SimulationRun
from app.schemas.simulation import SimulationStatus


class SimulationClockService:

    @staticmethod
    def now():
        return datetime.now(timezone.utc)

    @staticmethod
    def advance_run(run: SimulationRun, now=None):
        """
        Advance one running simulation using its persisted checkpoint.
        Does not commit; caller owns the transaction.
        """
        now = now or SimulationClockService.now()
        if now.tzinfo is None or now.utcoffset() is None:
            now = now.replace(tzinfo=timezone.utc)

        if run.status != SimulationStatus.RUNNING:
            return run.simulated_time

        if run.simulated_time is None:
            run.simulated_time = now
            run.last_clock_tick_at = now
            return run.simulated_time

        if run.simulated_time.tzinfo is None:
            run.simulated_time = run.simulated_time.replace(
                tzinfo=timezone.utc
            )

        if run.last_clock_tick_at is None:
            run.last_clock_tick_at = now
            return run.simulated_time

        previous_tick = run.last_clock_tick_at

        # Handle databases/drivers that return naive datetimes.
        if previous_tick.tzinfo is None or previous_tick.utcoffset() is None:
            previous_tick = previous_tick.replace(tzinfo=timezone.utc)

        elapsed_seconds = max(
            0.0,
            (now - previous_tick).total_seconds(),
        )

        simulated_seconds = (
            elapsed_seconds * run.speed_multiplier
        )

        next_time = run.simulated_time + timedelta(
            seconds=simulated_seconds
        )

        started_at = getattr(run, "started_at", None)
        duration_minutes = getattr(run, "duration_minutes", 0)
        if started_at is not None and duration_minutes > 0:
            if started_at.tzinfo is None or started_at.utcoffset() is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            completion_time = started_at + timedelta(
                minutes=duration_minutes
            )
            if next_time >= completion_time:
                run.simulated_time = completion_time
                run.status = SimulationStatus.COMPLETED
                run.finished_at = now
                run.last_clock_tick_at = None
                return run.simulated_time

        run.simulated_time = next_time
        run.last_clock_tick_at = now

        return run.simulated_time

    @staticmethod
    def initialize_run(run: SimulationRun, now=None):
        now = now or SimulationClockService.now()

        run.simulated_time = run.simulated_time or now
        run.last_clock_tick_at = now

    @staticmethod
    def resume_run(run: SimulationRun, now=None):
        run.last_clock_tick_at = now or SimulationClockService.now()