from datetime import datetime, timezone
import json
import os
import pathlib
import re
import shutil
import tempfile
from typing import Any, Optional
import config
from src.node.db import delete_card, get_hospital_dir, init_db, log_audit, query_cards

ID_REGEX = re.compile(r"^[A-Za-z0-9_-]+$")
FILENAME_REGEX = re.compile(r"^[A-Za-z0-9_.-]+$")


def validate_safe_id(identifier: str) -> None:
    """Validate that identifier contains only alphanumeric, hyphen, and underscore characters."""
    if not identifier or not ID_REGEX.match(identifier) or ".." in identifier:
        raise ValueError(f"Invalid identifier or traversal detected: '{identifier}'")


def validate_safe_filename(filename: str) -> None:
    """Validate that upload filename contains no path traversal sequences."""
    if not filename or not FILENAME_REGEX.match(filename) or ".." in filename:
        raise ValueError(f"Invalid filename or traversal detected: '{filename}'")


def get_patient_dir(
    hospital: str,
    patient_id_or_dept: str,
    patient_id: Optional[str] = None,
) -> pathlib.Path:
    """Return filesystem path to a patient's directory in the flat patients/ layout."""
    p_id = patient_id if patient_id is not None else patient_id_or_dept
    validate_safe_id(p_id)
    h_dir = get_hospital_dir(hospital).resolve()
    p_dir = (h_dir / "patients" / p_id).resolve()

    if not str(p_dir).startswith(str(h_dir)):
        raise ValueError("Path traversal attempt detected outside hospital directory.")

    return p_dir


def next_patient_id(hospital: str, department: str = "") -> str:
    """Generate sequential patient ID in prefix-DEPT_CODE-seq:04d format derived from MAX(patient_id)."""
    prefix = config.HOSPITAL_PREFIX.get(hospital, "HX")
    dept_code = config.DEPT_CODE.get(department, department[:3].upper() if department else "GEN")

    max_seq = 0
    pattern = re.compile(rf"^{re.escape(prefix)}-{re.escape(dept_code)}-(\d+)$")

    # Fast path: check SQLite cards table
    try:
        cards = query_cards(hospital)
        for c in cards:
            pid = c.get("patient_id", "")
            m = pattern.match(pid)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
    except Exception:
        pass

    # Check flat patients/ directory
    h_dir = get_hospital_dir(hospital)
    patients_dir = h_dir / "patients"
    if patients_dir.exists():
        for entry in patients_dir.iterdir():
            if entry.is_dir():
                m = pattern.match(entry.name)
                if m:
                    max_seq = max(max_seq, int(m.group(1)))

    # Fallback: check legacy departments/ directory if it exists
    depts_dir = h_dir / "departments"
    if depts_dir.exists():
        for d in depts_dir.iterdir():
            if d.is_dir():
                for entry in d.iterdir():
                    if entry.is_dir():
                        m = pattern.match(entry.name)
                        if m:
                            max_seq = max(max_seq, int(m.group(1)))

    return f"{prefix}-{dept_code}-{max_seq + 1:04d}"


def _atomic_write_json(file_path: pathlib.Path, data: dict[str, Any]) -> None:
    """Write data to a JSON file atomically using a temporary file."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temp_fd, temp_path = tempfile.mkstemp(
        dir=str(file_path.parent), prefix="tmp_write_"
    )
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, file_path)
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def save_record(
    record: dict[str, Any],
    uploaded_files: Optional[list[tuple[str, bytes]]] = None,
) -> tuple[str, int]:
    """Save raw patient clinical record locally, archiving previous versions to history."""
    hospital = record.get("hospital", "")
    department = record.get("department", "")
    patient_id = record.get("patient_id", "")
    if not patient_id:
        patient_id = next_patient_id(hospital, department)
        record["patient_id"] = patient_id
    validate_safe_id(patient_id)

    p_dir = get_patient_dir(hospital, patient_id)
    p_dir.mkdir(parents=True, exist_ok=True)
    record_file = p_dir / "record.json"
    history_dir = p_dir / "history"
    uploads_dir = p_dir / "uploads"
    audit_file = p_dir / "audit.jsonl"

    version = int(record.get("version", 1))
    now_iso = datetime.now(timezone.utc).isoformat()

    # If updating an existing record, archive to history
    if record_file.exists():
        try:
            with open(record_file, "r", encoding="utf-8") as f:
                old_record = json.load(f)
            history_dir.mkdir(parents=True, exist_ok=True)
            ts_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            archive_path = history_dir / f"record_{ts_str}.json"
            _atomic_write_json(archive_path, old_record)

            version = int(old_record.get("version", 1)) + 1
        except Exception:
            version += 1

    record["version"] = version
    record["updated_at"] = now_iso
    if "created_at" not in record:
        record["created_at"] = now_iso

    _atomic_write_json(record_file, record)

    # Save uploaded files if provided
    if uploaded_files:
        uploads_dir.mkdir(parents=True, exist_ok=True)
        for fname, content in uploaded_files:
            validate_safe_filename(fname)
            dest_file = uploads_dir / fname
            with open(dest_file, "wb") as f:
                f.write(content)

    # Patient-level audit log entry
    audit_entry = {
        "ts": now_iso,
        "event": "record_saved",
        "version": version,
        "department": department,
    }
    with open(audit_file, "a", encoding="utf-8") as af:
        af.write(json.dumps(audit_entry) + "\n")

    log_audit(
        hospital,
        "record_saved",
        {
            "patient_id": patient_id,
            "version": version,
            "department": department,
        },
    )
    return (patient_id, version)


def load_record(
    hospital: str,
    patient_id_or_dept: str,
    patient_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Load local raw patient record JSON from flat layout or legacy department path."""
    p_id = patient_id if patient_id is not None else patient_id_or_dept
    p_dir = get_patient_dir(hospital, p_id)
    record_file = p_dir / "record.json"
    if record_file.exists():
        with open(record_file, "r", encoding="utf-8") as f:
            return json.load(f)

    # Legacy check in departments/<dept>/<patient_id>/record.json
    clean_dept = patient_id_or_dept.strip().replace("/", "_").replace("\\", "_")
    legacy_file = get_hospital_dir(hospital) / "departments" / clean_dept / p_id / "record.json"
    if legacy_file.exists():
        with open(legacy_file, "r", encoding="utf-8") as f:
            return json.load(f)

    return None


def save_summary(
    hospital: str,
    patient_id_or_dept: str,
    patient_id_or_summary: Any,
    summary: Optional[dict[str, Any]] = None,
) -> None:
    """Save de-identified GEO summary JSON atomically to patient folder and companion scrubbed_spans.json."""
    if summary is not None:
        p_id = str(patient_id_or_summary)
        summary_data = summary
    else:
        p_id = patient_id_or_dept
        summary_data = patient_id_or_summary

    p_dir = get_patient_dir(hospital, p_id)
    p_dir.mkdir(parents=True, exist_ok=True)
    summary_file = p_dir / "summary.json"
    _atomic_write_json(summary_file, summary_data)

    # Save companion scrubbed_spans.json alongside summary.json
    spans = (
        summary_data.get("scrubbed_spans")
        or summary_data.get("privacy_report", {}).get("spans")
        or []
    )
    from src.privacy.pipeline import save_scrubbed_audit_log

    save_scrubbed_audit_log(p_dir, spans)


def load_summary(
    hospital: str,
    patient_id_or_dept: str,
    patient_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Load de-identified GEO summary JSON if it exists."""
    p_id = patient_id if patient_id is not None else patient_id_or_dept
    p_dir = get_patient_dir(hospital, p_id)
    summary_file = p_dir / "summary.json"
    if summary_file.exists():
        with open(summary_file, "r", encoding="utf-8") as f:
            return json.load(f)

    # Legacy check
    clean_dept = patient_id_or_dept.strip().replace("/", "_").replace("\\", "_")
    legacy_file = get_hospital_dir(hospital) / "departments" / clean_dept / p_id / "summary.json"
    if legacy_file.exists():
        with open(legacy_file, "r", encoding="utf-8") as f:
            return json.load(f)

    return None


def list_patients(
    hospital: str, department: Optional[str] = None
) -> list[str]:
    """List all patient IDs within a department or across the entire hospital."""
    patients_set: set[str] = set()

    # 1. Fast path from cards table in SQLite
    init_db(hospital)
    try:
        if department:
            cards = query_cards(hospital, "department = ?", (department,))
        else:
            cards = query_cards(hospital)
        for c in cards:
            if c.get("patient_id"):
                patients_set.add(c["patient_id"])
    except Exception:
        pass

    # 2. Check flat patients/ directory
    h_dir = get_hospital_dir(hospital)
    patients_dir = h_dir / "patients"
    if patients_dir.exists():
        for entry in patients_dir.iterdir():
            if entry.is_dir() and (entry / "record.json").exists():
                if department:
                    rec = load_record(hospital, entry.name)
                    if rec and rec.get("department") == department:
                        patients_set.add(entry.name)
                else:
                    patients_set.add(entry.name)

    # 3. Fallback check for legacy departments/ directory
    depts_dir = h_dir / "departments"
    if depts_dir.exists():
        if department:
            clean_dept = department.strip().replace("/", "_").replace("\\", "_")
            target_dir = depts_dir / clean_dept
            if target_dir.exists():
                for entry in target_dir.iterdir():
                    if entry.is_dir() and (entry / "record.json").exists():
                        patients_set.add(entry.name)
        else:
            for d_entry in depts_dir.iterdir():
                if d_entry.is_dir():
                    for p_entry in d_entry.iterdir():
                        if p_entry.is_dir() and (p_entry / "record.json").exists():
                            patients_set.add(p_entry.name)

    return sorted(list(patients_set))


def delete_patient(
    hospital: str,
    patient_id_or_dept: str,
    patient_id: Optional[str] = None,
    department: Optional[str] = None,
) -> bool:
    """Delete a patient record folder, card, and associated data, logging patient_deleted audit event."""
    p_id = patient_id if patient_id is not None else patient_id_or_dept
    validate_safe_id(p_id)

    p_dir = get_patient_dir(hospital, p_id)
    if p_dir.exists():
        shutil.rmtree(p_dir)

    # Remove legacy department folder if present
    h_dir = get_hospital_dir(hospital)
    depts_dir = h_dir / "departments"
    if depts_dir.exists():
        for d in depts_dir.iterdir():
            if d.is_dir() and (d / p_id).exists():
                shutil.rmtree(d / p_id)

    delete_card(hospital, p_id)

    try:
        from src.node.vault import delete as vault_delete
        vault_delete(hospital, p_id)
    except Exception:
        pass

    now_iso = datetime.now(timezone.utc).isoformat()
    log_audit(
        hospital,
        "patient_deleted",
        {"patient_id": p_id, "timestamp": now_iso},
    )
    return True
