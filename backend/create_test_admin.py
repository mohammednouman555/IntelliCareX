
from getpass import getpass
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models.user import User
from app.db.session import engine

EXPECTED_DATABASE = "intellicarex_test"
USERNAME = "forecast_test_admin"
EMAIL = "forecast_test_admin@example.test"

if engine.url.database != EXPECTED_DATABASE:
    raise RuntimeError(
        f"Wrong database: {engine.url.database!r}. "
        f"Expected {EXPECTED_DATABASE!r}. No user created."
    )

password = getpass("Choose a password (minimum 12 characters): ")

if len(password) < 12:
    raise ValueError("Use a password of at least 12 characters.")

with Session(engine) as db:
    existing = db.execute(
        select(User).where(
            (User.username == USERNAME) |
            (User.email == EMAIL)
        )
    ).scalar_one_or_none()

    if existing:
        print("Account already exists. No changes made.")
    else:
        user = User(
            username=USERNAME,
            email=EMAIL,
            full_name="Forecast Test Administrator",
            password_hash=hash_password(password),
            role="Admin",
            hospital_id=None,
            is_active=True,
        )
        db.add(user)
        db.commit()

        print("Test administrator created successfully.")
        print("Username:", USERNAME)
        print("Database:", EXPECTED_DATABASE)
        print("Role: Admin")
