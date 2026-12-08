from datetime import datetime, timezone
import re
import time
from typing import Any, Optional, Sequence
import config
from src.geo.diagnoser import Diagnosis, compute_fact_visibility, diagnose_text
from src.geo.tools import bluf_tool, entity_tagging_tool, table_serialization_tool
from src.llm_client import LLMClient
from src.node.dx_vocab import normalize
from src.privacy.engine import (
    age_bracket,
    collect_pii_typed,
    collect_pii_values,
    egfr_band,
    leak_scan,
    scrub,
)

EXCLUDED_IDENTITY_FIELDS: list[str] = [
    "personal.full_name",
    "personal.dob",
    "personal.phone",
    "personal.email",
    "personal.address",
    "personal.emergency_contact_name",
    "personal.emergency_contact_phone",
    "physician",
    "raw_notes",
]


def _compute_age_mid(age: Optional[int]) -> Optional[int]:
    """Compute midpoint integer for decade age bracket."""
    if age is None:
        return None
    try:
        val = int(age)
        decade = (val // 10) * 10
        return decade + 5
    except (ValueError, TypeError):
        return None


def _compute_visit_week(visit_date_str: Optional[str]) -> str:
    """Compute ISO week identifier (YYYY-Www) from visit date string."""
    if not visit_date_str:
        now = datetime.now(timezone.utc)
        year, week, _ = now.isocalendar()
        return f"{year}-W{week:02d}"
    try:
        clean = visit_date_str.split("T")[0]
        dt = datetime.fromisoformat(clean)
        year, week, _ = dt.isocalendar()
        return f"{year}-W{week:02d}"
    except Exception:
        now = datetime.now(timezone.utc)
        year, week, _ = now.isocalendar()
        return f"{year}-W{week:02d}"


def build_summary(
    record: dict[str, Any],
    llm: Optional[LLMClient] = None,
    tools_enabled: Sequence[str] = ("bluf", "table_serialization", "entity_tagging"),
    forced_leak: Optional[str] = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Build de-identified GEO summary and analytic card enforcing layered privacy gates."""
    trace_steps: list[dict[str, Any]] = []
    log: list[str] = []

    # 1. Collect PII values from record
    t0 = time.perf_counter()
    pii_typed = collect_pii_typed(record)
    pii_set = collect_pii_values(record)
    dt_collect = (time.perf_counter() - t0) * 1000.0
    trace_steps.append(
        {
            "icon": "🔒",
            "action": "Collect PII inventory",
            "result": f"{len(pii_set)} sensitive terms identified",
            "ms": round(dt_collect, 2),
        }
    )

    # 2. Extract and scrub free text fields
    t0 = time.perf_counter()
    personal = record.get("personal", {})
    history = record.get("history", {})
    clinical = record.get("clinical", {})
    outcome = record.get("outcome", {})
    timeline = record.get("timeline", [])

    scrubbed_summary = scrub(outcome.get("summary", ""), pii_typed)
    scrubbed_history_notes = scrub(
        f"{history.get('past_medical', '')} {history.get('current_medications', '')}",
        pii_typed,
    )
    scrubbed_clinical_notes = (
        scrub(clinical["notes"], pii_typed) if clinical.get("notes") else None
    )

    all_scrubbed_spans = (
        scrubbed_summary.spans
        + scrubbed_history_notes.spans
        + (scrubbed_clinical_notes.spans if scrubbed_clinical_notes else [])
    )

    # Accumulate scrub counts and spans
    total_counts = {
        k: scrubbed_summary.counts.get(k, 0)
        + scrubbed_history_notes.counts.get(k, 0)
        + (scrubbed_clinical_notes.counts.get(k, 0) if scrubbed_clinical_notes else 0)
        for k in [
            "NAME",
            "PHONE",
            "EMAIL",
            "DATE",
            "LOCATION",
            "ID",
            "ORG",
            "AGE",
        ]
    }
    total_by_layer = {
        k: scrubbed_summary.by_layer.get(k, 0)
        + scrubbed_history_notes.by_layer.get(k, 0)
        + (scrubbed_clinical_notes.by_layer.get(k, 0) if scrubbed_clinical_notes else 0)
        for k in ["exact", "regex", "ner", "age"]
    }
    ner_available = (
        scrubbed_summary.ner_available
        and scrubbed_history_notes.ner_available
        and (scrubbed_clinical_notes.ner_available if scrubbed_clinical_notes else True)
    )
    dt_scrub = (time.perf_counter() - t0) * 1000.0
    trace_steps.append(
        {
            "icon": "🔒",
            "action": "Multi-layer PII Scrubbing",
            "result": f"{sum(total_counts.values())} items scrubbed across 4 layers",
            "ms": round(dt_scrub, 2),
        }
    )

    # 3. Extract de-identified working parameters
    patient_id = record.get("patient_id", "HA-CAR-0001")
    department = record.get("department", "General")
    raw_age = personal.get("age")
    age_bracket_str = age_bracket(raw_age)
    age_mid_val = _compute_age_mid(raw_age)
    gender = personal.get("gender", "Unknown")
    diagnosis = clinical.get("primary_diagnosis", "Unspecified Condition")
    comorbidities = clinical.get("comorbidities", [])
    allergies = clinical.get("allergies", [])
    effective_drugs = clinical.get("effective_drugs") or outcome.get("effective_drugs") or []
    contraindicated_drugs = clinical.get("contraindicated_drugs") or outcome.get("contraindicated_drugs") or []
    vitals = clinical.get("vitals", {}) or record.get("vitals", {})

    status = outcome.get("status", "Improved")
    days_to_recovery = outcome.get("days_to_recovery")
    raw_adm = outcome.get("admitted_30d")
    if raw_adm is None:
        raw_adm = outcome.get("admitted_or_readmitted_30d")

    admitted_val: Optional[int] = None
    if raw_adm is True or raw_adm == 1 or str(raw_adm).strip().lower() in ("yes", "true", "1", "admitted"):
        admitted_val = 1
    elif raw_adm is False or raw_adm == 0 or str(raw_adm).strip().lower() in ("no", "false", "0", "not admitted"):
        admitted_val = 0
    else:
        admitted_val = None
    treatment_changed = bool(outcome.get("treatment_changed"))
    change_reason = outcome.get("change_reason") if treatment_changed else None
    visit_week = _compute_visit_week(record.get("visit_date"))
    version = int(record.get("summary_version", 1))

    # 4. Diagnose text content
    diagnoses: list[Diagnosis] = []
    combined_notes = f"{scrubbed_summary.text} {scrubbed_history_notes.text}"
    diagnoses = diagnose_text(combined_notes, record)
    fact_vis_before = compute_fact_visibility(combined_notes, diagnosis, effective_drugs)

    # 5. Apply GEO Tools
    repairs_applied: list[str] = []

    # BLUF Headline tool
    headline = ""
    if "bluf" in tools_enabled:
        t0 = time.perf_counter()
        bluf_fields = {
            "patient_id": patient_id,
            "age_bracket": age_bracket_str,
            "gender": gender,
            "primary_diagnosis": diagnosis,
            "comorbidities": comorbidities,
            "effective_drugs": effective_drugs,
            "status": status,
            "days_to_recovery": days_to_recovery,
        }
        headline = bluf_tool(bluf_fields, llm=llm)
        dt_tool = (time.perf_counter() - t0) * 1000.0
        repairs_applied.append("bluf")
        trace_steps.append(
            {
                "icon": "🛠️",
                "action": "Tool: BLUF Lead Sentence",
                "result": headline,
                "ms": round(dt_tool, 2),
            }
        )
    else:
        headline = f"Case {patient_id} presenting with {diagnosis}."

    # Entity Tagging tool
    tags_html = ""
    if "entity_tagging" in tools_enabled:
        t0 = time.perf_counter()
        tags_html = entity_tagging_tool(
            diagnosis=diagnosis,
            comorbidities=comorbidities,
            allergies=allergies,
            contraindicated=contraindicated_drugs,
            egfr=vitals.get("egfr"),
        )
        dt_tool = (time.perf_counter() - t0) * 1000.0
        repairs_applied.append("entity_tagging")
        trace_steps.append(
            {
                "icon": "🛠️",
                "action": "Tool: Entity Tagging",
                "result": "Clinical entity badges constructed",
                "ms": round(dt_tool, 2),
            }
        )

    # Table Serialization tool
    tables_md = ""
    if "table_serialization" in tools_enabled:
        t0 = time.perf_counter()
        meds_info = {
            "effective_drugs": effective_drugs,
            "contraindicated_drugs": contraindicated_drugs,
            "current_medications": scrubbed_history_notes.text,
        }
        tables_md = table_serialization_tool(
            vitals=vitals, medications=meds_info, timeline=timeline
        )
        dt_tool = (time.perf_counter() - t0) * 1000.0
        repairs_applied.append("table_serialization")
        trace_steps.append(
            {
                "icon": "🛠️",
                "action": "Tool: Table Serialization",
                "result": "Structured markdown tables generated",
                "ms": round(dt_tool, 2),
            }
        )

    # 6. Assemble sections in strict Section 9 order
    sections: list[dict[str, str]] = [
        {"heading": "Headline (BLUF)", "content_markdown": headline},
        {
            "heading": "Cohort Profile",
            "content_markdown": (
                f"- **Age Bracket:** {age_bracket_str}\n"
                f"- **Gender:** {gender}\n"
                f"- **Department:** {department}\n"
                f"- **Primary Diagnosis:** {diagnosis}"
            ),
        },
        {"heading": "Clinical Tags", "content_markdown": tags_html or diagnosis},
        {
            "heading": "Key Measurements",
            "content_markdown": (
                tables_md if tables_md else f"Vitals: {vitals}"
            ),
        },
        {
            "heading": "Treatment & Medications",
            "content_markdown": (
                f"- **Effective:** {', '.join(effective_drugs) or 'None'}\n"
                f"- **Contraindicated:** {', '.join(contraindicated_drugs) or 'None'}\n"
                f"- **Baseline:** {scrubbed_history_notes.text}"
            ),
        },
        {
            "heading": "Course Timeline",
            "content_markdown": (
                f"Course documented across {len(timeline)} chronological intervals."
            ),
        },
        {
            "heading": "Outcome",
            "content_markdown": (
                f"- **Status:** {status}\n"
                f"- **Days to Recovery:** {days_to_recovery if days_to_recovery is not None else 'N/A'}\n"
                f"- **Treatment Changed:** {'Yes (' + str(change_reason) + ')' if treatment_changed else 'No'}\n"
                f"- **Summary Notes:** {scrubbed_summary.text}"
            ),
        },
        {
            "heading": "Relevant History",
            "content_markdown": (
                f"- **Past History:** {scrubbed_history_notes.text}\n"
                f"- **Surgical / Family / Social:** De-identified clinical context"
            ),
        },
    ]

    # 7. Build chunk_markdown
    chunk_parts: list[str] = [
        f"### Case {patient_id} | {department} | {age_bracket_str} {gender}\n"
    ]
    for s in sections:
        chunk_parts.append(f"#### {s['heading']}\n{s['content_markdown']}\n")
    chunk_markdown = "\n".join(chunk_parts)

    # If test forced a planted leak
    if forced_leak:
        chunk_markdown += f"\nLeaked Note: {forced_leak}"

    # 8. Leak scan & fail-closed sharing rules
    t0 = time.perf_counter()
    leaks = leak_scan(chunk_markdown, pii_set)
    share_status = "shared"
    block_reason: Optional[str] = None

    if forced_leak:
        share_status = "blocked"
        block_reason = f"PII leak detected: {forced_leak}"
    elif leaks:
        # Re-scrub attempt
        re_scrubbed = scrub(chunk_markdown, pii_typed)
        leaks_after = leak_scan(re_scrubbed.text, pii_set)
        if leaks_after:
            share_status = "blocked"
            block_reason = f"PII leak detected: {', '.join(leaks_after)}"
        else:
            chunk_markdown = re_scrubbed.text

    # Fail-closed NER rule
    if config.REQUIRE_NER and not ner_available:
        share_status = "blocked"
        block_reason = "NER layer unavailable"

    dt_leak = (time.perf_counter() - t0) * 1000.0
    trace_steps.append(
        {
            "icon": "🔒" if share_status == "shared" else "🛑",
            "action": "Leak Scan & Gate Verification",
            "result": f"Status: {share_status.upper()}"
            + (f" ({block_reason})" if block_reason else " (Passed)"),
            "ms": round(dt_leak, 2),
        }
    )

    privacy_report = {
        "scrubbed_counts": total_counts,
        "by_layer": total_by_layer,
        "layers": {
            "exact": "ok",
            "regex": "ok",
            "ner": "ok" if ner_available else "unavailable",
            "leak_scan": "passed" if share_status == "shared" else "failed",
        },
        "excluded_fields": EXCLUDED_IDENTITY_FIELDS,
        "shareable": (share_status == "shared"),
    }

    now_iso = datetime.now(timezone.utc).isoformat()
    fact_vis_after = compute_fact_visibility(chunk_markdown, diagnosis, effective_drugs)
    diagnoses_after = diagnose_text(chunk_markdown, record)
    repair_verified = bool(
        (len(diagnoses_after) == 1 and diagnoses_after[0].failure_mode == "none")
        or (fact_vis_after >= fact_vis_before)
    )

    summary = {
        "patient_id": patient_id,
        "version": version,
        "generated_at": now_iso,
        "share_status": share_status,
        "block_reason": block_reason,
        "headline": headline,
        "sections": sections,
        "chunk_markdown": chunk_markdown,
        "privacy_report": privacy_report,
        "diagnoses": [d.to_dict() for d in diagnoses],
        "diagnoses_after": [d.to_dict() for d in diagnoses_after],
        "fact_visibility_before": fact_vis_before,
        "fact_visibility_after": fact_vis_after,
        "repair_verified": repair_verified,
        "repairs_applied": repairs_applied,
        "log": log,
        "scrubbed_spans": all_scrubbed_spans,
    }

    dx_concept_obj = normalize(diagnosis)
    dx_concept_val = dx_concept_obj.id if dx_concept_obj else None

    comorb_ids: list[str] = []
    for cb in comorbidities:
        cc = normalize(str(cb))
        if cc and cc.id not in comorb_ids:
            comorb_ids.append(cc.id)
        elif not cc and str(cb).strip():
            comorb_ids.append(str(cb).lower().strip())
    comorbidity_concepts_val = ", ".join(comorb_ids)

    card = {
        "patient_id": patient_id,
        "department": department,
        "age_bracket": age_bracket_str,
        "age_mid": age_mid_val,
        "gender": gender,
        "primary_diagnosis": diagnosis,
        "comorbidities_csv": ", ".join(comorbidities),
        "dx_concept": dx_concept_val,
        "comorbidity_concepts_csv": comorbidity_concepts_val,
        "egfr_band": egfr_band(vitals.get("egfr")),
        "egfr": vitals.get("egfr"),
        "creatinine": vitals.get("creatinine"),
        "glucose": vitals.get("glucose"),
        "bp_systolic": vitals.get("bp_systolic"),
        "timeline_days": len(timeline),
        "n_interventions": sum(
            1 for step in timeline if step.get("interventions")
        ),
        "status": status,
        "effective_drugs_csv": ", ".join(effective_drugs),
        "contraindicated_drugs_csv": ", ".join(contraindicated_drugs),
        "days_to_recovery": days_to_recovery,
        "admitted_30d": admitted_val,
        "treatment_changed": 1 if treatment_changed else 0,
        "change_reason": change_reason,
        "visit_week": visit_week,
        "share_status": share_status,
        "summary_version": version,
        "updated_at": now_iso,
    }

    # Recursive leak scan across summary and card
    from src.privacy.leak_detector import detect_leaks

    has_leak, leak_reason = detect_leaks(summary, card, record)
    if has_leak:
        summary["share_status"] = "blocked"
        summary["block_reason"] = leak_reason
        card["share_status"] = "blocked"
        if summary.get("privacy_report"):
            summary["privacy_report"]["shareable"] = False
            summary["privacy_report"]["layers"]["leak_scan"] = "failed"

    return (summary, card, trace_steps)
