import re
from typing import Any, Optional
from src.llm_client import LLMClient


def count_sentences(text: str) -> int:
    """Count sentences in text using punctuation boundary splitting."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return len(parts)


def bluf_tool(fields: dict[str, Any], llm: Optional[LLMClient] = None) -> str:
    """Generate bottom-line-up-front (BLUF) summary consisting of exactly two sentences."""
    age_bracket = fields.get("age_bracket", "Adult")
    gender = fields.get("gender", "patient")
    gender_desc = "female" if gender.upper().startswith("F") else ("male" if gender.upper().startswith("M") else "patient")
    diagnosis = fields.get("primary_diagnosis", "unspecified condition")
    comorbs = fields.get("comorbidities", [])
    comorb_str = ", ".join(comorbs) if comorbs else "no documented comorbidities"
    drugs = fields.get("effective_drugs", [])
    drug_str = ", ".join(drugs) if drugs else "supportive clinical management"
    status = fields.get("status", "Stable")
    days = fields.get("days_to_recovery")
    recovery_str = f"{days} days to recovery" if days is not None else "documented therapeutic response"

    # Deterministic fallback template
    template_s1 = f"A {age_bracket} {gender_desc} patient presenting with {diagnosis} and {comorb_str} was treated with {drug_str}."
    template_s2 = f"The clinical course resulted in an outcome status of {status} with {recovery_str}."
    deterministic_bluf = f"{template_s1} {template_s2}"

    if llm and llm.mode == "real":
        system_prompt = (
            "You are a clinical Generative Engine Optimization summarizer. "
            "Generate EXACTLY TWO SENTENCES summarizing the case. "
            "Sentence 1 must describe the cohort demographic bracket, primary diagnosis, and therapy. "
            "Sentence 2 must state the outcome status and effective drug/recovery details. "
            "Use only the provided facts. Invent no information. Do not prescribe."
        )
        user_prompt = (
            f"Cohort: {age_bracket} {gender_desc}\n"
            f"Diagnosis: {diagnosis}\n"
            f"Comorbidities: {comorb_str}\n"
            f"Interventions/Drugs: {drug_str}\n"
            f"Outcome Status: {status}\n"
            f"Recovery: {recovery_str}"
        )
        try:
            candidate = llm.complete(system=system_prompt, user=user_prompt, max_tokens=150)
            if candidate and count_sentences(candidate) == 2:
                return candidate.strip()
        except Exception:
            pass

    return deterministic_bluf


def table_serialization_tool(
    vitals: dict[str, Any],
    medications: dict[str, Any],
    timeline: list[dict[str, Any]],
) -> str:
    """Serialize clinical vitals, medications, and course timeline into Markdown tables."""
    tables: list[str] = []

    # Table 1: Key Vitals
    vitals_rows: list[str] = [
        "| Parameter | Value | Reference Unit |",
        "| :--- | :--- | :--- |",
    ]
    if "bp_systolic" in vitals or "bp_diastolic" in vitals:
        sys = vitals.get("bp_systolic", "--")
        dia = vitals.get("bp_diastolic", "--")
        vitals_rows.append(f"| Blood Pressure | {sys}/{dia} | mmHg |")
    if "creatinine" in vitals:
        vitals_rows.append(f"| Serum Creatinine | {vitals['creatinine']} | mg/dL |")
    if "egfr" in vitals:
        vitals_rows.append(f"| eGFR | {vitals['egfr']} | mL/min/1.73m² |")
    if "glucose" in vitals:
        vitals_rows.append(f"| Blood Glucose | {vitals['glucose']} | mg/dL |")

    if len(vitals_rows) > 2:
        tables.append("#### Measurements Table\n" + "\n".join(vitals_rows))

    # Table 2: Medications by Role
    med_rows: list[str] = [
        "| Role | Medication / Dosage |",
        "| :--- | :--- |",
    ]
    eff = medications.get("effective_drugs", [])
    if eff:
        med_rows.append(f"| Effective | {', '.join(eff)} |")
    contra = medications.get("contraindicated_drugs", [])
    if contra:
        med_rows.append(f"| Contraindicated | {', '.join(contra)} |")
    curr = medications.get("current_medications", "")
    if curr:
        med_rows.append(f"| Current / Baseline | {curr} |")

    if len(med_rows) > 2:
        tables.append("#### Pharmacotherapy Roles\n" + "\n".join(med_rows))

    # Table 3: Course Timeline
    if timeline:
        time_rows: list[str] = [
            "| Day / Interval | Symptoms | Vitals | Interventions |",
            "| :--- | :--- | :--- | :--- |",
        ]
        for step in timeline:
            day = str(step.get("day", "--"))
            sym = str(step.get("symptoms", "--"))
            vit = str(step.get("vitals", "--"))
            inter = str(step.get("interventions", "--"))
            time_rows.append(f"| {day} | {sym} | {vit} | {inter} |")
        tables.append("#### Course Timeline Table\n" + "\n".join(time_rows))

    return "\n\n".join(tables)


def entity_tagging_tool(
    diagnosis: str,
    comorbidities: list[str],
    allergies: list[str],
    contraindicated: list[str],
    egfr: Optional[float] = None,
) -> str:
    """Generate deterministic HTML badge chips for diagnoses, comorbidities, and warnings."""
    badges: list[str] = []

    if diagnosis:
        badges.append(f'<span class="badge">{diagnosis}</span>')

    for c in comorbidities:
        if c:
            badges.append(f'<span class="badge">{c}</span>')

    # CKD Stage Badge derived from eGFR
    if egfr is not None:
        try:
            val = float(egfr)
            if val >= 90.0:
                stage = "CKD Stage G1 (≥90)"
            elif val >= 60.0:
                stage = "CKD Stage G2 (60-89)"
            elif val >= 45.0:
                stage = "CKD Stage G3a (45-59)"
            elif val >= 30.0:
                stage = "CKD Stage G3b (30-44)"
            elif val >= 15.0:
                stage = "CKD Stage G4 (15-29)"
            else:
                stage = "CKD Stage G5 (<15)"
            badges.append(f'<span class="badge">{stage}</span>')
        except (ValueError, TypeError):
            pass

    for contra in contraindicated:
        if contra:
            badges.append(f'<span class="badge badge-warn">Avoid: {contra}</span>')

    for alg in allergies:
        if alg:
            badges.append(f'<span class="badge badge-alg">Allergy: {alg}</span>')

    return " ".join(badges)
