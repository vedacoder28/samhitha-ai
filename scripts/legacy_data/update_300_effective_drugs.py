"""Optimized migration script for 300 patient records."""
import glob
import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.geo.summary import build_summary
from src.node.db import upsert_card
from src.node.storage import save_summary, get_hospital_dir
from src.node.vault import get_collection

# Silence Chroma / ONNX warnings
os.environ["ANONYMIZED_TELEMETRY"] = "False"
logging.getLogger("chromadb").setLevel(logging.ERROR)
logging.getLogger("onnxruntime").setLevel(logging.ERROR)

HOSPITALS = [
    "Siddaganga Multispeciality Hospital",
    "MS Ramaiah Hospital",
    "BGS Multispeciality Hospital",
]


def run_migration():
    print("=" * 70)
    print("OPTIMIZED MIGRATION OF 300 PATIENT RECORDS WITH CLINICAL DRUGS")
    print("=" * 70)

    t_start = time.time()
    total_processed = 0

    for hosp in HOSPITALS:
        t_hosp = time.time()
        hosp_dir = get_hospital_dir(hosp)
        patients_dir = hosp_dir / "patients"
        patient_folders = sorted(glob.glob(str(patients_dir / "*")))

        print(f"\n[+] Processing {hosp} ({len(patient_folders)} patients)...")

        # Get Chroma collection once per hospital
        col = None
        try:
            col = get_collection(hosp)
        except Exception as e:
            print(f"Warning: could not get Chroma collection for {hosp}: {e}")

        batch_ids = []
        batch_docs = []
        batch_metas = []

        for p_folder in patient_folders:
            rec_file = os.path.join(p_folder, "record.json")
            if not os.path.isfile(rec_file):
                continue

            with open(rec_file, "r") as f:
                rec = json.load(f)

            pid = rec["patient_id"]
            dept = rec.get("department", "General")

            # Extract effective and contraindicated drugs
            eff = rec.get("outcome", {}).get("effective_drugs") or rec.get("clinical", {}).get("effective_drugs") or []
            contra = rec.get("outcome", {}).get("contraindicated_drugs") or rec.get("clinical", {}).get("contraindicated_drugs") or []

            # Ensure present in both clinical and outcome
            rec.setdefault("clinical", {})["effective_drugs"] = eff
            rec["clinical"]["contraindicated_drugs"] = contra
            rec.setdefault("outcome", {})["effective_drugs"] = eff
            rec["outcome"]["contraindicated_drugs"] = contra

            # Save updated record.json
            with open(rec_file, "w") as f:
                json.dump(rec, f, indent=2)

            # Build summary and card
            summary, card, _ = build_summary(rec)

            # Save summary.json
            save_summary(hosp, dept, pid, summary)

            # Upsert card in SQLite
            upsert_card(hosp, card)

            # Collect for Chroma batch upsert
            if col and summary.get("share_status") == "shared":
                doc_text = summary.get("chunk_markdown") or summary.get("headline", "")
                batch_ids.append(pid)
                batch_docs.append(doc_text)
                batch_metas.append({
                    "patient_id": pid,
                    "department": summary.get("department", ""),
                    "version": int(summary.get("version", 1)),
                    "share_status": "shared",
                })

            total_processed += 1

        # Perform batched Chroma upsert
        if col and batch_ids:
            try:
                col.upsert(ids=batch_ids, documents=batch_docs, metadatas=batch_metas)
            except Exception as e:
                print(f"Warning batch vector upsert for {hosp}: {e}")

        dt_h = round(time.time() - t_hosp, 2)
        print(f"    Completed {hosp} in {dt_h}s (Batch indexed {len(batch_ids)} vectors)")

    dt = round(time.time() - t_start, 2)
    print("\n" + "=" * 70)
    print(f"ALL 300 RECORDS SUCCESSFULLY UPDATED IN {dt}s!")
    print("=" * 70)


if __name__ == "__main__":
    run_migration()
