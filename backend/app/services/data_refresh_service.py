"""Application service for advancing the operational dataset safely."""

from sqlalchemy.orm import Session


def refresh_operational_data(db: Session) -> dict:
    """Append missing operational records within one controlled transaction."""
    from refresh_demo_data import main as refresh_script

    try:
        result = refresh_script(
            apply_changes=True,
            db=db,
            commit_transaction=False,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "status": "refreshed",
        "message": "Hospital data has been refreshed successfully.",
        **(result or {}),
        "committed": True,
    }
