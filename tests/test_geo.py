import pathlib
import pytest
from src.geo.diagnoser import diagnose_text
from src.geo.pipeline import run_submit
from src.geo.summary import build_summary
from src.geo.tools import bluf_tool, count_sentences
from src.report_parser import parse_vitals
from tests.fixtures import make_sample_record


def test_bluf_exactly_two_sentences() -> None:
    """Verify BLUF generator produces exactly two sentences."""
    fields = {
        "age_bracket": "60-69",
        "gender": "F",
        "primary_diagnosis": "Angina",
        "comorbidities": ["CKD Stage 3", "Hypertension"],
        "effective_drugs": ["Ranolazine 500mg"],
        "status": "Improved",
        "days_to_recovery": 14,
    }
    bluf = bluf_tool(fields)
    assert count_sentences(bluf) == 2


def test_summary_sections_order_and_content(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify summary contains all 8 headings in strict order, tables, and badge tags."""
    record = make_sample_record()
    summary, card, trace = build_summary(record)

    expected_headings = [
        "Headline (BLUF)",
        "Cohort Profile",
        "Clinical Tags",
        "Key Measurements",
        "Treatment & Medications",
        "Course Timeline",
        "Outcome",
        "Relevant History",
    ]

    actual_headings = [s["heading"] for s in summary["sections"]]
    assert actual_headings == expected_headings

    chunk = summary["chunk_markdown"]
    # Verify markdown table rows and entity badge classes
    assert "|" in chunk
    assert 'class="badge' in chunk

    # Verify no PII is present in summary or card
    assert "Alice Johnson" not in chunk
    assert "(555) 234-5678" not in chunk
    assert "1960-05-12" not in chunk
    assert "Alice Johnson" not in str(card)
    assert summary["share_status"] == "shared"


def test_forced_leak_blocks_sharing(temp_data_dir: pathlib.Path) -> None:
    """Verify planted PII triggers blocked share_status."""
    record = make_sample_record(full_name="Alice Johnson")
    summary, card, trace = build_summary(
        record, forced_leak="Patient name Alice Johnson"
    )

    assert summary["share_status"] == "blocked"
    assert "Alice Johnson" in str(summary["block_reason"])
    assert card["share_status"] == "blocked"


def test_submit_regenerates_summary_and_increments_version(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify consecutive submissions regenerate summaries and increment record version."""
    record = make_sample_record()
    res1 = run_submit(record)
    assert res1["summary"]["version"] == 1

    # Second submit
    record["outcome"]["status"] = "Stable"
    res2 = run_submit(record)
    assert res2["summary"]["version"] == 2
    assert res2["card"]["summary_version"] == 2


def test_tools_enabled_ablation_modifies_output(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify tool ablation alters summary content structure."""
    record = make_sample_record()

    # Full tools enabled
    s_full, _, _ = build_summary(
        record, tools_enabled=["bluf", "table_serialization", "entity_tagging"]
    )
    assert 'class="badge' in s_full["chunk_markdown"]
    assert "#### Measurements Table" in s_full["chunk_markdown"]

    # Ablate tools
    s_ablated, _, _ = build_summary(record, tools_enabled=[])
    assert 'class="badge' not in s_ablated["chunk_markdown"]
    assert "#### Measurements Table" not in s_ablated["chunk_markdown"]


def test_parse_vitals_accuracy() -> None:
    """Verify parse_vitals extracts clinical measurements from unstructured narrative."""
    text = (
        "Patient exam notes: BP 142/88 mmHg, with lab values showing "
        "creatinine: 1.35 mg/dL, eGFR: 52.4 mL/min, and FBS: 122 mg/dL."
    )
    vitals = parse_vitals(text)

    assert vitals["bp_systolic"] == 142
    assert vitals["bp_diastolic"] == 88
    assert vitals["creatinine"] == 1.35
    assert vitals["egfr"] == 52.4
    assert vitals["glucose"] == 122.0


def test_diagnoser_severity_computed_monotonically() -> None:
    """Verify diagnoser severities are computed from measurable features and exhibit monotone behavior."""
    record = make_sample_record()

    # 1. Buried dosage: severity increases monotonically as dose is pushed deeper into text
    prefix_short = "A " * 300
    text_early_dose = f"{prefix_short} Metoprolol 25 mg daily. " + ("B " * 100)
    prefix_long = "A " * 450
    text_late_dose = f"{prefix_long} Metoprolol 25 mg daily. " + ("B " * 20)

    diag_early = [d for d in diagnose_text(text_early_dose, record) if d.failure_mode == "buried_dosage"]
    diag_late = [d for d in diagnose_text(text_late_dose, record) if d.failure_mode == "buried_dosage"]

    assert diag_early and diag_late
    assert diag_late[0].severity >= diag_early[0].severity

    # 2. Narrative wall: severity increases monotonically with paragraph length
    text_wall_600 = "Patient narrative report. " + ("Clinical notes and observations. " * 25)
    text_wall_1200 = "Patient narrative report. " + ("Clinical notes and observations. " * 50)

    diag_wall_600 = [d for d in diagnose_text(text_wall_600, record) if d.failure_mode == "narrative_wall"]
    diag_wall_1200 = [d for d in diagnose_text(text_wall_1200, record) if d.failure_mode == "narrative_wall"]

    assert diag_wall_600 and diag_wall_1200
    assert diag_wall_1200[0].severity >= diag_wall_600[0].severity


def test_fact_visibility_and_repair_verification_stored(temp_data_dir: pathlib.Path) -> None:
    """Verify summary contains repair_verified, fact_visibility_before, and fact_visibility_after."""
    record = make_sample_record()
    summary, card, trace = build_summary(record)

    assert "repair_verified" in summary
    assert isinstance(summary["repair_verified"], bool)
    assert "fact_visibility_before" in summary
    assert 0.0 <= summary["fact_visibility_before"] <= 1.0
    assert "fact_visibility_after" in summary
    assert 0.0 <= summary["fact_visibility_after"] <= 1.0
    assert summary["fact_visibility_after"] >= summary["fact_visibility_before"]
