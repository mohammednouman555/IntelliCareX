import sys

sys.path.insert(0, "backend")

from sqlalchemy import create_engine, select, func
from app.core.config import settings
from app.db.models.hospital import Hospital
from app.db.models.user import User

for name in ("intellicarex_dev", "intellicarex_test"):
    engine = create_engine(
        settings.database_url.set(database=name),
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as conn:
            hospitals = conn.scalar(
                select(func.count()).select_from(Hospital)
            )
            doctors = conn.scalar(
                select(func.count())
                .select_from(User)
                .where(User.role == "Doctor")
            )

            print(
                f"{name}: hospitals={hospitals}, doctors={doctors}"
            )
    except Exception as exc:
        print(f"{name}: query failed ({type(exc).__name__})")
    finally:
        engine.dispose()