from datetime import date, timedelta

from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models.hospital import Hospital
from app.db.models.medical_equipment import MedicalEquipment
from app.db.models.resource_inventory import (
    SuppliesInventory,
    PharmacyStock,
)


# ============================================================
# HOSPITAL DATA
# ============================================================

HOSPITALS = [
    {
        "name": "Deccan City General Hospital",
        "code": "DCGH",
        "city": "Hyderabad",
    },
    {
        "name": "Musi Multispecialty Hospital",
        "code": "MMH",
        "city": "Hyderabad",
    },
    {
        "name": "Telangana Institute of Emergency Care",
        "code": "TIEC",
        "city": "Hyderabad",
    },
]


# ============================================================
# MEDICAL EQUIPMENT
# ============================================================

EQUIPMENT = [
    {
        "name": "Patient Monitor",
        "category": "Monitoring",
        "quantity": 15,
        "unit": "Units",
        "location": "ICU",
        "status": "Available",
        "notes": "Multiparameter patient monitoring equipment.",
    },
    {
        "name": "Ventilator",
        "category": "Life Support",
        "quantity": 8,
        "unit": "Units",
        "location": "ICU",
        "status": "In Use",
        "notes": "Mechanical ventilation equipment.",
    },
    {
        "name": "ECG Machine",
        "category": "Diagnostic",
        "quantity": 6,
        "unit": "Units",
        "location": "Cardiology",
        "status": "Available",
        "notes": "12-lead ECG diagnostic equipment.",
    },
    {
        "name": "Ultrasound Machine",
        "category": "Diagnostic",
        "quantity": 4,
        "unit": "Units",
        "location": "Radiology",
        "status": "Available",
        "notes": "Ultrasound imaging equipment.",
    },
    {
        "name": "X-Ray Machine",
        "category": "Diagnostic",
        "quantity": 3,
        "unit": "Units",
        "location": "Radiology",
        "status": "In Use",
        "notes": "Digital radiography equipment.",
    },
    {
        "name": "Infusion Pump",
        "category": "Monitoring",
        "quantity": 20,
        "unit": "Units",
        "location": "General Ward",
        "status": "Available",
        "notes": "Controlled intravenous infusion.",
    },
    {
        "name": "Defibrillator",
        "category": "Life Support",
        "quantity": 5,
        "unit": "Units",
        "location": "Emergency",
        "status": "Available",
        "notes": "Emergency cardiac response equipment.",
    },
    {
        "name": "Surgical Table",
        "category": "Surgical",
        "quantity": 4,
        "unit": "Units",
        "location": "Operation Theatre",
        "status": "Maintenance",
        "notes": "One unit awaiting routine maintenance.",
    },
]


# ============================================================
# SUPPLIES AND INVENTORY
# ============================================================

SUPPLIES = [
    {
        "name": "Disposable Examination Gloves",
        "category": "PPE",
        "quantity": 250,
        "unit": "Boxes",
        "location": "Central Store",
        "status": "In Stock",
        "notes": "Disposable examination gloves.",
    },
    {
        "name": "Surgical Masks",
        "category": "PPE",
        "quantity": 180,
        "unit": "Boxes",
        "location": "Central Store",
        "status": "In Stock",
        "notes": "Three-layer disposable masks.",
    },
    {
        "name": "N95 Respirators",
        "category": "PPE",
        "quantity": 35,
        "unit": "Boxes",
        "location": "Emergency Store",
        "status": "Low Stock",
        "notes": "Protective respirators.",
    },
    {
        "name": "Disposable Syringes",
        "category": "Consumables",
        "quantity": 500,
        "unit": "Packs",
        "location": "Central Store",
        "status": "In Stock",
        "notes": "Sterile disposable syringes.",
    },
    {
        "name": "IV Administration Sets",
        "category": "Consumables",
        "quantity": 25,
        "unit": "Boxes",
        "location": "ICU Store",
        "status": "In Stock",
        "notes": "Intravenous administration sets.",
    },
    {
        "name": "Sterile Gauze",
        "category": "Surgical Supplies",
        "quantity": 12,
        "unit": "Boxes",
        "location": "Surgical Store",
        "status": "Low Stock",
        "notes": "Sterile wound dressing gauze.",
    },
    {
        "name": "Surgical Bandages",
        "category": "Surgical Supplies",
        "quantity": 90,
        "unit": "Packs",
        "location": "Surgical Store",
        "status": "In Stock",
        "notes": "Medical dressing bandages.",
    },
    {
        "name": "Surface Disinfectant",
        "category": "Cleaning",
        "quantity": 40,
        "unit": "Bottles",
        "location": "Cleaning Store",
        "status": "In Stock",
        "notes": "Hospital surface disinfectant.",
    },
    {
        "name": "Hand Sanitizer",
        "category": "Cleaning",
        "quantity": 8,
        "unit": "Cases",
        "location": "General Store",
        "status": "Low Stock",
        "notes": "Alcohol-based hand sanitizer.",
    },
    {
        "name": "Disposable Surgical Gowns",
        "category": "PPE",
        "quantity": 100,
        "unit": "Packs",
        "location": "Operation Theatre",
        "status": "In Stock",
        "notes": "Single-use surgical gowns.",
    },
]


# ============================================================
# PHARMACY STOCK
# ============================================================

PHARMACY = [
    {
        "name": "Paracetamol",
        "category": "Tablet",
        "quantity": 1200,
        "unit": "Strips",
        "location": "Pharmacy Store",
        "status": "In Stock",
        "notes": "Strength: 500 mg | Batch: PCM-2026-01 | Expiry: 2027-12-31",
    },
    {
        "name": "Amoxicillin",
        "category": "Capsule",
        "quantity": 350,
        "unit": "Strips",
        "location": "Pharmacy Store",
        "status": "In Stock",
        "notes": "Strength: 500 mg | Batch: AMX-2026-02 | Expiry: 2027-09-30",
    },
    {
        "name": "Normal Saline",
        "category": "Injection",
        "quantity": 180,
        "unit": "Bottles",
        "location": "Emergency Pharmacy",
        "status": "In Stock",
        "notes": "Strength: 0.9% | Batch: NS-2026-03 | Expiry: 2027-06-30",
    },
    {
        "name": "Ceftriaxone",
        "category": "Injection",
        "quantity": 90,
        "unit": "Vials",
        "location": "Emergency Pharmacy",
        "status": "Low Stock",
        "notes": "Strength: 1 g | Batch: CEF-2026-04 | Expiry: 2027-08-31",
    },
    {
        "name": "Ibuprofen",
        "category": "Tablet",
        "quantity": 500,
        "unit": "Strips",
        "location": "Pharmacy Store",
        "status": "In Stock",
        "notes": "Strength: 400 mg | Batch: IBU-2026-05 | Expiry: 2027-11-30",
    },
    {
        "name": "Omeprazole",
        "category": "Capsule",
        "quantity": 220,
        "unit": "Strips",
        "location": "Pharmacy Store",
        "status": "Low Stock",
        "notes": "Strength: 20 mg | Batch: OME-2026-06 | Expiry: 2027-10-31",
    },
    {
        "name": "Cough Syrup",
        "category": "Syrup",
        "quantity": 75,
        "unit": "Bottles",
        "location": "Pharmacy Store",
        "status": "In Stock",
        "notes": "Batch: CS-2026-07 | Expiry: 2027-07-31",
    },
    {
        "name": "Vitamin C",
        "category": "Tablet",
        "quantity": 400,
        "unit": "Strips",
        "location": "Pharmacy Store",
        "status": "In Stock",
        "notes": "Strength: 500 mg | Batch: VC-2026-08 | Expiry: 2027-12-31",
    },
]


# ============================================================
# SEEDING HELPERS
# ============================================================

def get_or_create_hospital(db, data):
    hospital = db.scalar(
        select(Hospital).where(Hospital.code == data["code"])
    )

    if hospital:
        print(f"Existing hospital: {hospital.name}")
        return hospital, False

    hospital = Hospital(**data)
    db.add(hospital)
    db.flush()

    print(f"Created hospital: {hospital.name}")
    return hospital, True


def seed_resources(db, model, hospital, records):
    created = 0
    skipped = 0

    for record in records:
        existing = db.scalar(
            select(model).where(
                model.hospital_id == hospital.id,
                model.name == record["name"],
                model.location == record["location"],
            )
        )

        if existing:
            skipped += 1
            continue

        db.add(
            model(
                hospital_id=hospital.id,
                **record,
            )
        )
        created += 1

    return created, skipped


# ============================================================
# MAIN
# ============================================================

def main():
    db = SessionLocal()

    totals = {
        "hospitals_created": 0,
        "equipment_created": 0,
        "supplies_created": 0,
        "pharmacy_created": 0,
    }

    try:
        for hospital_data in HOSPITALS:
            hospital, created = get_or_create_hospital(
                db,
                hospital_data,
            )

            if created:
                totals["hospitals_created"] += 1

            equipment_created, _ = seed_resources(
                db,
                MedicalEquipment,
                hospital,
                EQUIPMENT,
            )

            supplies_created, _ = seed_resources(
                db,
                SuppliesInventory,
                hospital,
                SUPPLIES,
            )

            pharmacy_created, _ = seed_resources(
                db,
                PharmacyStock,
                hospital,
                PHARMACY,
            )

            totals["equipment_created"] += equipment_created
            totals["supplies_created"] += supplies_created
            totals["pharmacy_created"] += pharmacy_created

            print(f"\nCompleted: {hospital.name}")
            print(f"  Equipment: {equipment_created}")
            print(f"  Supplies:  {supplies_created}")
            print(f"  Pharmacy:  {pharmacy_created}")

        db.commit()

        print("\n========== BATCH 3 SUMMARY ==========")
        for key, value in totals.items():
            print(f"{key}: {value}")

        print("\nBatch 3 seeding completed successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()