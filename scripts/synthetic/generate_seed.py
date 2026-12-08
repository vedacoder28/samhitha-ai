"""Driver script for synthetic patient record generation across the federation.

Features:
- Fixed seeds per hospital (deterministic, idempotent)
- Flags: --dry-run, --wipe-synthetic, --hospital NAME, --yes
- Progress output: limited to one line per hospital per department
- Writes data/SYNTHETIC_DATA_MANIFEST.json and DATA_SOURCES.md
- Authentic save path via HospitalNode.save_patient
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import config
from scripts.synthetic.disease_profiles import DATA as DISEASE_PROFILES
from scripts.synthetic.generator import (
    DEPT_DISEASES,
    DEPARTMENT_KEYS,
    HOSPITAL_KEYS,
    generate_patient_record,
    generate_planned_records,
    validate_tab2_record,
)
from src.node.db import query_cards
from src.node.node import HospitalNode

MANIFEST_PATH = config.DATA_DIR / "SYNTHETIC_DATA_MANIFEST.json"
DATA_SOURCES_PATH = Path("DATA_SOURCES.md")
CRED_FILE = config.DATA_DIR / ".seed_credentials.txt"


def load_credentials() -> dict[str, str]:
    """Load hospital login codes without printing or logging them."""
    creds: dict[str, str] = {}
    if not CRED_FILE.exists():
        return creds
    with open(CRED_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if ":" in line:
                hosp, code = line.split(":", 1)
                creds[hosp.strip()] = code.strip()
    return creds


def write_data_sources_md(output_path: Path = DATA_SOURCES_PATH) -> None:
    """Generate DATA_SOURCES.md documenting guideline families used."""
    guidelines_by_name: dict[str, bool] = {}
    for disease_id, profile in DISEASE_PROFILES.items():
        note = profile.get("source_note", "Public Clinical Guidelines")
        verified = profile.get("verified", False)
        guidelines_by_name[note] = verified

    lines = [
        "# Clinical Data Sources and Guideline Provenance",
        "",
        "Synthetic, guideline-informed data; not real patient data; verify sources before citing.",
        "",
        "| Guideline Family / Reference Source | Verified Live in Session |",
        "| :--- | :--- |",
    ]
    for note, verified in sorted(guidelines_by_name.items()):
        status_str = "true" if verified else "false"
        lines.append(f"| {note} | {status_str} |")

    lines.append("")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def load_manifest(manifest_path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Load synthetic data manifest if it exists."""
    if not manifest_path.exists():
        return {}
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_manifest(manifest_data: dict[str, Any], manifest_path: Path = MANIFEST_PATH) -> None:
    """Persist synthetic data manifest."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2)


def wipe_synthetic_records(
    hospital_filter: Optional[str] = None,
    require_confirm: bool = True,
    manifest_path: Path = MANIFEST_PATH,
    session_token: Optional[str] = None,
) -> int:
    """Wipe ONLY records listed in the synthetic data manifest."""
    manifest = load_manifest(manifest_path)
    if not manifest or not manifest.get("synthetic"):
        print("ℹ️ No active synthetic data manifest found. Zero synthetic records to wipe.")
        return 0

    patient_ids: list[str] = manifest.get("patient_ids", [])
    hospitals = [hospital_filter] if hospital_filter else config.HOSPITALS
    creds = load_credentials()

    # Filter patient IDs for targeted hospitals
    to_delete: list[tuple[str, str]] = []  # (hospital, patient_id)
    for pid in patient_ids:
        prefix = pid.split("-")[0]
        for h, code in HOSPITAL_KEYS.items():
            if code == prefix and h in hospitals:
                to_delete.append((h, pid))

    count = len(to_delete)
    if count == 0:
        print("ℹ️ No matching synthetic records found for specified scope.")
        return 0

    print(f"⚠️ Identified {count} synthetic records scheduled for wipe across {len(hospitals)} hospital(s).")
    if require_confirm:
        print("❌ Confirmation required: pass --yes to confirm removal of synthetic records.")
        return 0

    deleted_count = 0
    # Authenticate and delete via node authority
    for hosp in hospitals:
        node = HospitalNode(hosp)
        token = session_token
        if not token and hosp in creds:
            _, token = node.authenticate(creds[hosp])

        hosp_pids = [pid for h, pid in to_delete if h == hosp]
        for pid in hosp_pids:
            try:
                node.delete_patient(session_token=token, patient_id=pid)
                deleted_count += 1
            except Exception as e:
                print(f"Error deleting {pid} at {hosp}: {e}")

    # Update manifest to remove deleted IDs
    remaining_pids = [pid for pid in patient_ids if pid not in [p for _, p in to_delete]]
    if remaining_pids:
        manifest["patient_ids"] = remaining_pids
        save_manifest(manifest, manifest_path)
    else:
        if manifest_path.exists():
            manifest_path.unlink()

    print(f"✅ Successfully wiped {deleted_count} synthetic records. Non-synthetic records were untouched.")
    return deleted_count


def run_dry_run() -> bool:
    """Execute dry-run validation and print counts table without saving."""
    records = generate_planned_records()
    print("================================================================================")
    print("                    SYNTHETIC DATA GENERATOR: DRY RUN                           ")
    print("================================================================================")
    print(f"Total planned records: {len(records)}\n")

    # Validate all records
    invalid_count = 0
    for i, rec in enumerate(records):
        valid, err = validate_tab2_record(rec)
        if not valid:
            print(f"❌ Validation failed on record {rec.get('patient_id')}: {err}")
            invalid_count += 1
            if invalid_count >= 5:
                break

    if invalid_count > 0:
        print(f"\n❌ DRY RUN FAILED: {invalid_count} records failed validation.")
        return False

    print("✅ All 1,050 records successfully validated against Tab 2 contract!\n")
    print("Counts Breakdown (Hospital x Department x Disease):")
    print("--------------------------------------------------------------------------------")
    print(f"{'Hospital':<36} | {'Department':<12} | {'Diseases':<8} | {'Cases/Dx':<8} | {'Total':<6}")
    print("--------------------------------------------------------------------------------")

    for hosp in config.HOSPITALS:
        for dept in ["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"]:
            h_recs = [r for r in records if r["hospital"] == hosp and r["department"] == dept]
            diseases_count = len(DEPT_DISEASES[dept])
            cases_per_dx = len(h_recs) // diseases_count if diseases_count else 0
            print(f"{hosp:<36} | {dept:<12} | {diseases_count:<8} | {cases_per_dx:<8} | {len(h_recs):<6}")

    print("--------------------------------------------------------------------------------")
    print("Summary:")
    print("  - Hospitals: 3 (350 cases each)")
    print("  - Departments: 5 per hospital (70 cases each)")
    print("  - Diseases: 10 per department (7 cases each)")
    print("  - Total planned cases: 1,050")
    print("================================================================================\n")
    return True


def run_seeding(
    hospital_filter: Optional[str] = None,
    manifest_path: Path = MANIFEST_PATH,
) -> dict[str, Any]:
    """Execute real seeding through HospitalNode.save_patient."""
    creds = load_credentials()
    hospitals = [hospital_filter] if hospital_filter else config.HOSPITALS
    departments = ["Cardiology", "Dermatology", "Nephrology", "Neurology", "Oncology"]

    base_seeds = {
        "Siddaganga Multispeciality Hospital": 100000,
        "MS Ramaiah Hospital": 200000,
        "BGS Multispeciality Hospital": 300000,
    }

    all_generated_pids: list[str] = []
    global_patient_num = 1
    # Check existing manifest to determine global patient start
    existing_manifest = load_manifest(manifest_path)
    if existing_manifest:
        all_generated_pids = list(existing_manifest.get("patient_ids", []))
        global_patient_num = len(all_generated_pids) + 1

    print("================================================================================")
    print("               EXECUTING SYNTHETIC DATA SEEDING (TAB 2 CONTRACT)                ")
    print("================================================================================\n")

    for hosp in hospitals:
        node = HospitalNode(hosp)
        if hosp not in creds:
            print(f"❌ Missing credential for {hosp} in {CRED_FILE}")
            continue

        ok, token = node.authenticate(creds[hosp])
        if not ok or not token:
            print(f"❌ Authentication failed for {hosp}")
            continue

        base_hosp_seed = base_seeds.get(hosp, 400000)
        patient_idx = 1

        for dept in departments:
            diseases = DEPT_DISEASES[dept]
            dept_saved = 0
            for disease_id in diseases:
                for case_num in range(1, 8):
                    case_seed = base_hosp_seed + (patient_idx * 13) + (case_num * 7)
                    rec = generate_patient_record(
                        hospital=hosp,
                        department=dept,
                        disease_id=disease_id,
                        patient_idx=patient_idx,
                        seed=case_seed,
                        global_patient_num=global_patient_num,
                    )
                    # Persist through Tab 2 pipeline
                    node.save_patient(rec, session_token=token)
                    all_generated_pids.append(rec["patient_id"])
                    dept_saved += 1
                    patient_idx += 1
                    global_patient_num += 1

            # Limit progress output to one line per hospital per department
            print(f"[{hosp}] {dept}: {dept_saved} cases saved (scrubbed, indexed, SQLite card upserted).")

        # Retrain analytics models for the hospital
        retrain_res = node.retrain(session_token=token)
        r_auc = retrain_res.get("risk", {}).get("cv_auc", "N/A")
        r_n = retrain_res.get("risk", {}).get("n", 0)
        rec_mae = retrain_res.get("recovery", {}).get("cv_mae", "N/A")
        rec_n = retrain_res.get("recovery", {}).get("n", 0)
        print(f"[{hosp}] Models retrained -> Admission Risk (n={r_n}, CV AUC={r_auc}), Recovery (n={rec_n}, CV MAE={rec_mae})\n")

    # Update manifest and documentation
    manifest_payload = {
        "generator_version": "1.0",
        "seed": 42,
        "synthetic": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "outbreak_spike": {
            "hospital": "BGS Multispeciality Hospital",
            "condition": "Scabies",
            "weeks": "51-52",
            "cases": 7,
        },
        "patient_ids": sorted(list(set(all_generated_pids))),
    }
    save_manifest(manifest_payload, manifest_path)
    write_data_sources_md(DATA_SOURCES_PATH)
    print("✅ Synthetic data manifest saved to data/SYNTHETIC_DATA_MANIFEST.json")
    print("✅ Guideline provenance documentation saved to DATA_SOURCES.md\n")

    # Compute acceptance summary stats across hospital cards
    total_cards = 0
    shared_cards = 0
    blocked_cards = 0
    adm_yes = 0
    adm_no = 0
    adm_unknown = 0
    recovery_count = 0

    for hosp in hospitals:
        cards = query_cards(hosp)
        for c in cards:
            total_cards += 1
            if c.get("share_status") == "shared":
                shared_cards += 1
            else:
                blocked_cards += 1

            adm = c.get("admitted_30d")
            if adm == 1:
                adm_yes += 1
            elif adm == 0:
                adm_no += 1
            else:
                adm_unknown += 1

            if c.get("days_to_recovery") is not None:
                recovery_count += 1

    summary_stats = {
        "total_cards": total_cards,
        "shared": shared_cards,
        "blocked": blocked_cards,
        "admitted_yes": adm_yes,
        "admitted_no": adm_no,
        "admitted_unknown": adm_unknown,
        "days_to_recovery_count": recovery_count,
    }
    return summary_stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic Patient Record Generator")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print counts table only without persisting")
    parser.add_argument("--wipe-synthetic", action="store_true", help="Wipe only records recorded in the synthetic manifest")
    parser.add_argument("--hospital", type=str, default=None, help="Target a specific hospital only")
    parser.add_argument("--yes", action="store_true", help="Confirm execution without interactive prompt")

    args = parser.parse_args()

    if args.dry_run:
        ok = run_dry_run()
        sys.exit(0 if ok else 1)
    elif args.wipe_synthetic:
        wipe_synthetic_records(hospital_filter=args.hospital, require_confirm=not args.yes)
    else:
        run_seeding(hospital_filter=args.hospital)


if __name__ == "__main__":
    main()
