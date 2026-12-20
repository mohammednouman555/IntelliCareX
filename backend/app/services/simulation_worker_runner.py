import logging
import os
import signal

from app.services.simulation_worker import SimulationWorker
from app.services.simulation_event_handlers import (
    register_simulation_handlers,
)


logger = logging.getLogger(__name__)


def _positive_float(name: str, default: float) -> float:
    value = float(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return value


def _positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be at least one.")
    return value


def main():
    logging.basicConfig(
        level=os.getenv("SIMULATION_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    worker = SimulationWorker(
        poll_interval=_positive_float(
            "SIMULATION_POLL_INTERVAL_SECONDS", 1.0
        ),
        max_attempts=_positive_int("SIMULATION_MAX_ATTEMPTS", 3),
        lease_seconds=_positive_int(
            "SIMULATION_EVENT_LEASE_SECONDS", 300
        ),
    )
    register_simulation_handlers(worker)

    def request_shutdown(signum, _frame):
        logger.info("Received shutdown signal %s.", signum)
        worker.stop()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
    worker.run_forever()


if __name__ == "__main__":
    main()