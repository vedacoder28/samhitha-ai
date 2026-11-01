import logging
import time
from typing import Any, Optional, Sequence
from src.geo.summary import build_summary
from src.llm_client import LLMClient
from src.node.db import log_audit, upsert_card
from src.node.storage import save_record, save_summary
from src.node.vault import upsert_summary

logger = logging.getLogger(__name__)


def run_submit(
    record: dict[str, Any],
    uploaded_files: Optional[list[tuple[str, bytes]]] = None,
    llm: Optional[LLMClient] = None,
    tools_enabled: Sequence[str] = ("bluf", "table_serialization", "entity_tagging"),
    forced_leak: Optional[str] = None,
) -> dict[str, Any]:
    """Execute complete patient ingest, GEO optimization, privacy gating, and indexing pipeline."""
    hospital = record.get("hospital", "Hospital A")
    department = record.get("department", "General")

    # Step 1: Save raw record locally (unscrubbed)
    t0 = time.perf_counter()
    saved_id, version = save_record(record, uploaded_files=uploaded_files)
    patient_id = saved_id
    record["patient_id"] = saved_id
    record["summary_version"] = version
    dt_save = (time.perf_counter() - t0) * 1000.0
    initial_trace = [
        {
            "icon": "💾",
            "action": "Save Raw Record",
            "result": f"Local storage version {version}",
            "ms": round(dt_save, 2),
        }
    ]

    # Step 2: Build GEO summary, card, and diagnostics
    summary, card, geo_trace = build_summary(
        record,
        llm=llm,
        tools_enabled=tools_enabled,
        forced_leak=forced_leak,
    )
    all_trace_steps = initial_trace + geo_trace

    # Step 3: Save de-identified summary and upsert SQLite card
    t0 = time.perf_counter()
    save_summary(hospital, department, patient_id, summary)
    upsert_card(hospital, card)
    dt_db = (time.perf_counter() - t0) * 1000.0
    all_trace_steps.append(
        {
            "icon": "🗄️",
            "action": "Index Analytic Card",
            "result": "De-identified SQLite record stored",
            "ms": round(dt_db, 2),
        }
    )

    # Step 4: Index into vector vault (only if shared)
    t0 = time.perf_counter()
    upsert_summary(hospital, patient_id, summary)
    dt_vault = (time.perf_counter() - t0) * 1000.0
    all_trace_steps.append(
        {
            "icon": "⚡",
            "action": "Chroma Vector Vault",
            "result": (
                "Indexed for semantic retrieval"
                if summary["share_status"] == "shared"
                else "Withheld (Blocked from sharing)"
            ),
            "ms": round(dt_vault, 2),
        }
    )

    # Step 5: Compute predictive analytics (Risk & Recovery)
    t0 = time.perf_counter()
    from src.node.analytics.recovery import predict_recovery
    from src.node.analytics.risk import predict_risk

    risk_pred = predict_risk(card, hospital)
    recovery_pred = predict_recovery(card, hospital)
    dt_pred = (time.perf_counter() - t0) * 1000.0
    all_trace_steps.append(
        {
            "icon": "📈",
            "action": "Predictive Assessment",
            "result": f"Admission Risk: {risk_pred.band} | Recovery: {recovery_pred.get('display', '--')}",
            "ms": round(dt_pred, 2),
        }
    )

    # Step 6: Trigger automatic model retraining if thresholds met
    try:
        from src.node.analytics.risk import train_risk
        from src.node.analytics.recovery import train_recovery
        from src.node.db import query_cards

        all_cards = query_cards(hospital)
        train_risk(all_cards, hospital)
        train_recovery(all_cards, hospital)
    except Exception as exc:
        logger.warning("Background model training check failed: %s", exc)

    return {
        "summary": summary,
        "card": card,
        "trace_steps": all_trace_steps,
        "risk": risk_pred,
        "recovery": recovery_pred,
    }
