"""Application service for advancing the operational dataset safely."""

from sqlalchemy.orm import Session


def refresh_operational_data(db: Session, *, force: bool = False) -> dict:
    """Append missing operational records using the request's DB session.

    The generator validates existing active assignments and rolls back on
    conflicts. It does not create a second SQLAlchemy session, so the API
    request and generator share one transaction.
    """
    from refresh_demo_data import main as refresh_script

    try:
        result = refresh_script(apply_changes=True, db=db)
    except Exception:
        db.rollback()
        raise

    return {
        "status": "refreshed",
        "message": "Hospital data has been refreshed successfully.",
        **(result or {}),
        "committed": True,
    }
