from uuid import uuid4

from sqlalchemy.sql import operators

from app.db.models.simulation import SimulationEventRecord
from app.repositories.simulation_repository import SimulationRepository


class EventQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.orderings = ()
        self.offset_value = None
        self.limit_value = None

    def filter(self, *criteria):
        self.filters.extend(criteria)
        return self

    def order_by(self, *ordering):
        self.orderings = ordering
        return self

    def offset(self, value):
        self.offset_value = value
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def all(self):
        return self.rows


class EventSession:
    def __init__(self, rows):
        self.event_query = EventQuery(rows)

    def query(self, model):
        assert model is SimulationEventRecord
        return self.event_query


def _assert_equality_filter(condition, column_name, expected_value):
    assert condition.operator is operators.eq
    assert condition.left.key == column_name
    assert condition.right.value == expected_value


def test_list_events_scopes_to_hospital_and_run_and_filters_status():
    run_id = uuid4()
    hospital_id = uuid4()
    expected_events = [object()]
    session = EventSession(expected_events)

    result = SimulationRepository(session).list_events(
        run_id,
        hospital_id,
        status="failed",
        event_type="patient_arrival",
    )

    assert result == expected_events
    assert len(session.event_query.filters) == 4
    _assert_equality_filter(
        session.event_query.filters[0], "run_id", run_id
    )
    _assert_equality_filter(
        session.event_query.filters[1], "hospital_id", hospital_id
    )
    _assert_equality_filter(
        session.event_query.filters[2], "status", "failed"
    )
    _assert_equality_filter(
        session.event_query.filters[3], "event_type", "patient_arrival"
    )


def test_list_events_orders_and_paginates_and_empty_is_a_list():
    session = EventSession([])

    result = SimulationRepository(session).list_events(
        uuid4(),
        uuid4(),
        limit=7,
        offset=14,
    )

    assert result == []
    assert session.event_query.offset_value == 14
    assert session.event_query.limit_value == 7
    assert [
        (ordering.element.key, ordering.modifier)
        for ordering in session.event_query.orderings
    ] == [
        ("created_at", operators.desc_op),
        ("id", operators.desc_op),
    ]
