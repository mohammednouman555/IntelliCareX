class SimulationEventRejected(Exception):
    """Raised when an event cannot be applied without an operational conflict."""
