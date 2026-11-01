from dataclasses import dataclass
import re
from typing import Any

DOSE_PATTERN = re.compile(
    r"\b\d+\.?\d*\s*(?:mg|mcg|units|g|ml|tablets?|capsules?)\b",
    re.IGNORECASE,
)
VITAL_KEYWORDS = ["bp", "blood pressure", "creatinine", "egfr", "glucose", "heart rate", "pulse"]


@dataclass
class Diagnosis:
    """Diagnosed formatting defect and corresponding repair tool recommendation."""

    category: str
    failure_mode: str
    severity: float
    evidence: str
    repair_tool: str

    def to_dict(self) -> dict[str, Any]:
        """Convert diagnosis instance to dictionary."""
        return {
            "category": self.category,
            "failure_mode": self.failure_mode,
            "severity": round(self.severity, 2),
            "evidence": self.evidence,
            "repair_tool": self.repair_tool,
        }


def diagnose_text(
    working_text: str,
    record: dict[str, Any],
) -> list[Diagnosis]:
    """Diagnose technical integrity, semantic alignment, and content quality defects in clinical text."""
    diagnoses: list[Diagnosis] = []
    text = working_text.strip()
    words = re.findall(r"\w+", text)
    word_count = len(words)
    text_len = len(text)

    # 1. Technical Integrity
    # Low signal to noise: < 3 numeric tokens per 100 words in notes > 600 chars
    numbers = [w for w in words if re.match(r"^\d+\.?\d*$", w)]
    if text_len > 600 and word_count > 0:
        numeric_density = (len(numbers) / word_count) * 100.0
        if numeric_density < 3.0:
            severity = round(float(min(1.0, max(0.2, 1.0 - (numeric_density / 3.0) * 0.5))), 2)
            diagnoses.append(
                Diagnosis(
                    category="Technical Integrity",
                    failure_mode="low_signal_to_noise",
                    severity=severity,
                    evidence=f"Low numeric density ({numeric_density:.1f}% numbers) in narrative text > 600 chars.",
                    repair_tool="table_serialization",
                )
            )

    # Unstructured text: no line breaks or bullet points with >= 4 vital keyword mentions
    vital_mentions = sum(
        1 for kw in VITAL_KEYWORDS if re.search(r"\b" + re.escape(kw) + r"\b", text, re.IGNORECASE)
    )
    has_structure = ("\n" in text or "•" in text or "-" in text or "|" in text)
    if vital_mentions >= 4 and not has_structure:
        severity = round(float(min(1.0, max(0.5, 0.5 + (vital_mentions - 4) * 0.1))), 2)
        diagnoses.append(
            Diagnosis(
                category="Technical Integrity",
                failure_mode="unstructured_text",
                severity=severity,
                evidence=f"{vital_mentions} clinical vital terms in unstructured paragraph without tables or bullets.",
                repair_tool="table_serialization",
            )
        )

    # 2. Semantic Alignment
    clinical = record.get("clinical", {})
    outcome = record.get("outcome", {})
    comorbs = clinical.get("comorbidities", [])
    contraindicated = outcome.get("contraindicated_drugs", [])
    allergies = clinical.get("allergies", [])

    # Missing comorbidity tags: comorbidities specified but not styled in HTML badges
    badges_count = len(re.findall(r'class="badge', text))
    if comorbs and badges_count < len(comorbs):
        tag_coverage = min(1.0, badges_count / max(len(comorbs), 1))
        severity = round(float(min(1.0, max(0.3, 0.95 - tag_coverage * 0.6))), 2)
        diagnoses.append(
            Diagnosis(
                category="Semantic Alignment",
                failure_mode="missing_comorbidity_tags",
                severity=severity,
                evidence=f"{len(comorbs)} clinical comorbidities present with low badge coverage ({tag_coverage:.0%}).",
                repair_tool="entity_tagging",
            )
        )

    # Missing contraindication context: contraindicated drugs or allergies not marked with alert badges
    if (contraindicated or allergies) and not re.search(r'badge-(?:warn|alg)', text):
        n_alerts = len(contraindicated) + len(allergies)
        severity = round(float(min(1.0, 0.70 + n_alerts * 0.05)), 2)
        diagnoses.append(
            Diagnosis(
                category="Semantic Alignment",
                failure_mode="missing_contraindication_context",
                severity=severity,
                evidence="Contraindicated therapies or allergies missing warning highlight tags.",
                repair_tool="entity_tagging",
            )
        )

    # 3. Content Quality
    # Buried dosage: first dosage appears after 60% of the text length
    dose_match = DOSE_PATTERN.search(text)
    if dose_match and text_len > 200:
        first_dose_pos = dose_match.start()
        dose_frac = first_dose_pos / text_len
        if dose_frac > 0.60:
            severity = round(float(min(1.0, max(0.4, dose_frac))), 2)
            diagnoses.append(
                Diagnosis(
                    category="Content Quality",
                    failure_mode="buried_dosage",
                    severity=severity,
                    evidence=f"First therapeutic dosage mention buried at {int(dose_frac * 100)}% of document.",
                    repair_tool="bluf",
                )
            )

    # Narrative wall: single paragraph > 500 chars with no summary sentence
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    if paragraphs:
        max_p_len = max(len(p) for p in paragraphs)
        if max_p_len > 500 and not text.lower().startswith("headline"):
            severity = round(float(min(1.0, max(0.4, 0.4 + ((max_p_len - 500) / 1000.0) * 0.6))), 2)
            diagnoses.append(
                Diagnosis(
                    category="Content Quality",
                    failure_mode="narrative_wall",
                    severity=severity,
                    evidence=f"Long clinical narrative paragraph exceeds {max_p_len} characters without bottom-line summary.",
                    repair_tool="bluf",
                )
            )

    if not diagnoses:
        diagnoses.append(
            Diagnosis(
                category="None",
                failure_mode="none",
                severity=0.0,
                evidence="No formatting defects detected",
                repair_tool="none",
            )
        )

    return diagnoses


def compute_fact_visibility(text: str, diagnosis: str, effective_drugs: list[str]) -> float:
    """Compute fact visibility score (diagnosis, drug, and dose in first 400 chars)."""
    if not text:
        return 0.0
    first_400 = text[:400].lower()
    has_diag = bool(diagnosis and diagnosis.lower() in first_400)
    has_drug = bool(not effective_drugs or any(d.lower() in first_400 for d in effective_drugs if d))
    has_dose = bool(DOSE_PATTERN.search(text[:400]))
    points = sum([has_diag, has_drug, has_dose])
    return round(float(points / 3.0), 2)
