from getpass import getpass
from sqlalchemy import text
from app.db.session import SessionLocal
from app.schemas.auth import UserCreateRequest
from app.services.user_management_service import create_user
db = SessionLocal()
try:
    database_name = db.execute(
        text("SELECT current_database()")
    ).scalar_one()
    if database_name != "intellicarex_test":
        raise RuntimeError(
            f"Wrong database: {database_name}. No account created."
        )
    print("Database verified:", database_name)
    username = "nouman_admin"
    email = input("Enter your email address: ").strip()
    full_name = input("Enter your full name: ").strip()
    password = getpass("Create a strong password (minimum 12 characters): ")
    confirm_password = getpass("Confirm password: ")
    if password != confirm_password:
        raise ValueError("Passwords do not match.")
    data = UserCreateRequest(
        username=username,
        email=email,
        full_name=full_name,
        password=password,
        role="Admin",
        hospital_id=None,
    )
    user = create_user(db, data)
    print("\nAdmin account created successfully.")
    print("Username:", user.username)
    print("Role:", user.role)
    print("Active:", user.is_active)
    print("Email:", user.email)
except Exception as exc:
    db.rollback()
    print("\nAdmin creation failed:", exc)
finally:
    db.close()
