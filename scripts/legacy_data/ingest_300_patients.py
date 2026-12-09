"""Production ingestion script for 300 clinically realistic synthetic patient records."""
import json
import logging
import os
import sys
import time

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_generation_dry_run import build_all_300_records
from src.geo.pipeline import run_submit
from src.node.db import get_connection, query_cards
from src.node.storage import list_patients, load_record, load_summary

# Reduce verbose telemetry/onnx warnings
os.environ["ANONYMIZED_TELEMETRY"] = "False"
logging.getLogger("chromadb").setLevel(logging.ERROR)


def run_ingest():
    print("=" * 70)
    print("STARTING INGESTION OF 300 CLINICAL PATIENT RECORDS")
    print("=" * 70)

    t_start = time.time()
    records = build_all_300_records()
    total_records = len(records)
    print(f"Dataset generated: {total_records} patient profiles ready.")

    success_count = 0
    errors = []

    for idx, rec in enumerate(records, 1):
        pid = rec["patient_id"]
        hosp = rec["hospital"]
        dept = rec["department"]
        dx = rec["clinical"]["primary_diagnosis"]

        try:
            t0 = time.time()
            res = run_submit(rec)
            dt = round(time.time() - t0, 3)
            success_count += 1
            if idx % 25 == 0 or idx == total_records:
                print(f"[{idx:03d}/{total_records}] Successfully ingested {pid} ({hosp[:12]}.. | {dept[:4]} | {dx[:20]}) in {dt}s")
        except Exception as e:
            print(f"ERROR on {pid}: {e}")
            errors.append({"patient_id": pid, "error": str(e)})

    total_time = round(time.time() - t_start, 2)
    print("=" * 70)
    print(f"INGESTION COMPLETE in {total_time}s!")
    print(f"Total Attempted: {total_records}")
    print(f"Successfully Ingested: {success_count}")
    print(f"Errors: {len(errors)}")
    print("=" * 70)

    # =========================================================================
    # POST-INGESTION VERIFICATION
    # =========================================================================
    print("\nRUNNING POST-INGESTION VERIFICATION ACROSS NODES & DATABASES...\n")

    hospitals = [
        "Siddaganga Multispeciality Hospital",
        "MS Ramaiah Hospital",
        "BGS Multispeciality Hospital",
    ]

    verification_data = {
        "total_attempted": total_records,
        "total_saved": success_count,
        "ingestion_errors": errors,
        "hospitals": {},
    }

    all_retrieved_pids = set()

    for hosp in hospitals:
        cards = query_cards(hosp)
        patient_ids = list_patients(hosp)

        # Count by department
        dept_counts = {}
        # Count by diagnosis
        dx_counts = {}
        # Count by share status
        share_counts = {}

        for c in cards:
            d = c.get("department", "Unknown")
            dept_counts[d] = dept_counts.get(d, 0) + 1

            dx = c.get("primary_diagnosis", "Unknown")
            dx_counts[dx] = dx_counts.get(dx, 0) + 1

            st = c.get("share_status", "unknown")
            share_counts[st] = share_counts.get(st, 0) + 1

            pid = c.get("patient_id")
            all_retrieved_pids.add(pid)

        # Check retrieve single sample from storage
        sample_pid = patient_ids[0] if patient_ids else None
        sample_loaded = load_record(hosp, sample_pid) if sample_pid else None

        verification_data["hospitals"][hosp] = {
            "total_cards": len(cards),
            "total_patients_storage": len(patient_ids),
            "department_counts": dept_counts,
            "diagnosis_counts": dx_counts,
            "distinct_diagnoses": len(dx_counts),
            "share_status_counts": share_counts,
            "sample_patient_loadable": bool(sample_loaded),
        }

        print(f"--- {hosp} ---")
        print(f"  Total Cards in SQLite: {len(cards)}")
        print(f"  Total Patients in Storage: {len(patient_ids)}")
        print(f"  Departments: {dept_counts}")
        print(f"  Distinct Diagnoses Count: {len(dx_counts)}")
        print(f"  Share Status: {share_counts}")
        print(f"  Sample Patient Load: {'SUCCESS' if sample_loaded else 'FAILED'}")

    verification_data["global_unique_patient_ids"] = len(all_retrieved_pids)
    print("\nGlobal Unique Patient IDs in Database:", len(all_retrieved_pids))

    # Save verification report
    with open("DATASET_REPORT.json", "w") as f:
        json.dump(verification_data, f, indent=2)

    print("\nSaved comprehensive report to DATASET_REPORT.json")
    return verification_data


if __name__ == "__main__":
    run_ingest()
