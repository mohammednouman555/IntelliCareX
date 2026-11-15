from app.db.models.patient import Patient
from fhir.resources.patient import Patient as FHIRPatient


def patient_to_fhir(patient: Patient) -> FHIRPatient:
    full_name_parts = patient.full_name.strip().split(maxsplit=1)

    given_name = full_name_parts[0]
    family_name = (
        full_name_parts[1]
        if len(full_name_parts) > 1
        else None
    )

    name_data = {
        "use": "official",
        "text": patient.full_name,
        "given": [given_name],
    }

    if family_name:
        name_data["family"] = family_name

    telecom = []

    if patient.phone:
        telecom.append(
            {
                "system": "phone",
                "value": patient.phone,
                "use": "mobile",
            }
        )

    return FHIRPatient(
        id=str(patient.id),
        identifier=[
            {
                "system": "https://intellicarex.local/patient-code",
                "value": patient.patient_code,
            }
        ],
        active=patient.status.lower() not in {
            "inactive",
            "discharged",
        },
        name=[name_data],
        gender=patient.gender.lower(),
        birthDate=patient.date_of_birth,
        telecom=telecom,
    )