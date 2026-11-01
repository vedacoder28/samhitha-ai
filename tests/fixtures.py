from typing import Any, Optional


class FakeEntity:
    """Mock entity object simulating spacy Span."""

    def __init__(
        self, text: str, label: str, start_char: int, end_char: int
    ) -> None:
        """Initialize mock entity."""
        self.text = text
        self.label_ = label
        self.start_char = start_char
        self.end_char = end_char


class FakeDoc:
    """Mock spaCy Doc containing configurable entities."""

    def __init__(self, text: str, ents: list[FakeEntity]) -> None:
        """Initialize mock document with text and entity list."""
        self.text = text
        self.ents = ents


class FakeNLP:
    """Mock spaCy pipeline that returns canned entities."""

    def __init__(self, canned_entities: Optional[list[dict[str, Any]]] = None) -> None:
        """Initialize fake NLP pipeline with entity configuration."""
        self.canned_entities = canned_entities or []

    def __call__(self, text: str) -> FakeDoc:
        """Process text into FakeDoc with configured entities."""
        ents = []
        for ent_def in self.canned_entities:
            target = ent_def["text"]
            label = ent_def["label"]
            start = text.find(target)
            if start != -1:
                end = start + len(target)
                ents.append(FakeEntity(target, label, start, end))
        return FakeDoc(text, ents)


def make_sample_record(
    patient_id: str = "HA-CAR-0001",
    hospital: str = "Hospital A",
    department: str = "Cardiology",
    physician: str = "Dr. Robert Smith",
    full_name: str = "Alice Johnson",
    dob: str = "1960-05-12",
    age: int = 64,
    gender: str = "F",
    phone: str = "(555) 234-5678",
    email: str = "alice.j@hospital.org",
    address: str = "124 Pine Street, Boston, MA",
    emergency_contact_name: str = "Bob Johnson",
    emergency_contact_phone: str = "555-987-6543",
    primary_diagnosis: str = "Angina",
    comorbidities: Optional[list[str]] = None,
    effective_drugs: Optional[list[str]] = None,
    status: str = "Improved",
    days_to_recovery: Optional[int] = 14,
    admitted_or_readmitted_30d: str = "No",
    treatment_changed: bool = False,
    change_reason: Optional[str] = None,
) -> dict[str, Any]:
    """Create a synthetic patient record matching the complete Section 5.1 schema."""
    return {
        "patient_id": patient_id,
        "hospital": hospital,
        "department": department,
        "physician": physician,
        "visit_date": "2026-03-15",
        "created_at": "2026-03-15T10:00:00Z",
        "updated_at": "2026-03-15T10:00:00Z",
        "version": 1,
        "personal": {
            "full_name": full_name,
            "dob": dob,
            "age": age,
            "gender": gender,
            "phone": phone,
            "email": email,
            "address": address,
            "emergency_contact_name": emergency_contact_name,
            "emergency_contact_phone": emergency_contact_phone,
        },
        "history": {
            "past_medical": "Hypertension for 5 years",
            "surgical": "None",
            "family": "Mother had myocardial infarction",
            "social": "Non-smoker",
            "current_medications": "Aspirin 81mg, Metoprolol 25mg",
        },
        "clinical": {
            "primary_diagnosis": primary_diagnosis,
            "comorbidities": comorbidities or ["CKD Stage 3", "Hypertension"],
            "allergies": ["Penicillin"],
            "vitals": {
                "bp_systolic": 135,
                "bp_diastolic": 82,
                "creatinine": 1.4,
                "egfr": 48.0,
                "glucose": 110,
            },
        },
        "uploads": ["report1.pdf"],
        "timeline": [
            {
                "day": "Day 1",
                "symptoms": "Chest pain on exertion",
                "vitals": "BP 135/82",
                "interventions": "Ranolazine started",
            }
        ],
        "outcome": {
            "status": status,
            "effective_drugs": effective_drugs or ["Ranolazine 500mg"],
            "contraindicated_drugs": ["High-dose nitrates"],
            "summary": "Patient showed significant symptomatic improvement on Ranolazine.",
            "days_to_recovery": days_to_recovery,
            "admitted_or_readmitted_30d": admitted_or_readmitted_30d,
            "treatment_changed": treatment_changed,
            "change_reason": change_reason,
        },
    }
