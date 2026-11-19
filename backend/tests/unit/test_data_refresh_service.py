import sys
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.services.data_refresh_service import refresh_operational_data
def test_refresh_commits_after_success(monkeypatch):
    db = Mock()
    generator = Mock(return_value={"patients_added": 3})
    monkeypatch.setitem(
        sys.modules,
        "refresh_demo_data",
        SimpleNamespace(main=generator),
    )
    result = refresh_operational_data(db)
    generator.assert_called_once_with(
        apply_changes=True,
        db=db,
        commit_transaction=False,
    )
    db.commit.assert_called_once_with()
    db.rollback.assert_not_called()
    assert result["committed"] is True
def test_refresh_rolls_back_after_failure(monkeypatch):
    db = Mock()
    generator = Mock(side_effect=RuntimeError("Refresh failed"))
    monkeypatch.setitem(
        sys.modules,
        "refresh_demo_data",
        SimpleNamespace(main=generator),
    )
    with pytest.raises(RuntimeError, match="Refresh failed"):
        refresh_operational_data(db)
    db.rollback.assert_called_once_with()
    db.commit.assert_not_called()
