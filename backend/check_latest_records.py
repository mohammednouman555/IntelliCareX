from sqlalchemy import text
from app.db.session import engine

checks = {
    "patients": "created_at",
    "appointments": "appointment_time",
    "admissions": "admission_time",
}

with engine.connect() as connection:
    print(
        "Connected database:",
        connection.execute(
            text("SELECT current_database()")
        ).scalar_one(),
    )

    for table, column in checks.items():
        query = text(f"""
            SELECT
                COUNT(*) AS total_records,
                MIN({column}) AS earliest_record,
                MAX({column}) AS latest_record,
                COUNT(*) FILTER (
                    WHERE {column} >= TIMESTAMP '2026-10-31 00:00:00'
                      AND {column} <  TIMESTAMP '2026-11-01 00:00:00'
                ) AS october_31_records,
                COUNT(*) FILTER (
                    WHERE {column} >= TIMESTAMP '2026-11-01 00:00:00'
                      AND {column} <  TIMESTAMP '2026-11-02 00:00:00'
                ) AS november_1_records
            FROM {table}
        """)

        row = connection.execute(query).one()

        print(f"\n{table.upper()}")
        print("Total records:", row.total_records)
        print("Earliest record:", row.earliest_record)
        print("Latest record:", row.latest_record)
        print("October 31 records:", row.october_31_records)
        print("November 1 records:", row.november_1_records)