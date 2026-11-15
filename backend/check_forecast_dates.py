from sqlalchemy import text
from app.db.session import engine

queries = {
    "patients": """
        SELECT DATE(created_at) AS event_date, COUNT(*) AS total
        FROM patients
        WHERE created_at >= DATE '2026-10-30'
          AND created_at <  DATE '2026-11-02'
        GROUP BY DATE(created_at)
        ORDER BY event_date
    """,
    "appointments": """
        SELECT DATE(appointment_time) AS event_date, COUNT(*) AS total
        FROM appointments
        WHERE appointment_time >= DATE '2026-10-30'
          AND appointment_time <  DATE '2026-11-02'
        GROUP BY DATE(appointment_time)
        ORDER BY event_date
    """,
    "admissions": """
        SELECT DATE(admission_time) AS event_date, COUNT(*) AS total
        FROM admissions
        WHERE admission_time >= DATE '2026-10-30'
          AND admission_time <  DATE '2026-11-02'
        GROUP BY DATE(admission_time)
        ORDER BY event_date
    """,
}

with engine.connect() as connection:
    print("Database:", connection.execute(
        text("SELECT current_database()")
    ).scalar_one())

    for name, query in queries.items():
        print(f"\n{name.upper()}")
        rows = connection.execute(text(query)).all()

        if not rows:
            print("No matching records")
        else:
            for event_date, total in rows:
                print(f"{event_date}: {total}")