
from datetime import datetime, timedelta, timezone


class SimulationClock:

    def __init__(
        self,
        initial_time: datetime | None = None,
        speed_multiplier: float = 1.0,
    ):
        if not 0 < speed_multiplier <= 100:
            raise ValueError("Speed must be greater than 0 and at most 100.")

        self.current_time = initial_time or datetime.now(timezone.utc)
        self.speed_multiplier = speed_multiplier

    def set_speed(self, multiplier: float):
        if not 0 < multiplier <= 100:
            raise ValueError("Invalid simulation speed.")

        self.speed_multiplier = multiplier

    def advance(self, real_seconds: float):
        if real_seconds < 0:
            raise ValueError("Time increment cannot be negative.")

        simulated_seconds = real_seconds * self.speed_multiplier
        self.current_time += timedelta(seconds=simulated_seconds)

        return self.current_time

    def now(self):
        return self.current_time
