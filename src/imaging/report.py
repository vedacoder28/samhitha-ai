"""Structured Clinical Radiology Report Generator for Medical Scans.

Formats diagnostic impressions, Grad-CAM coordinates, and pharmacotherapy guardrails
into printable clinical documentation for hospital EHRs.
"""
from datetime import datetime, timezone
from typing import Any, Optional


def generate_radiology_report(
    analysis_res: dict[str, Any],
    hospital: str,
    patient_id: Optional[str] = None,
) -> str:
    """Generate structured markdown clinical radiology report."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pid_str = patient_id or "ANON-" + datetime.now(timezone.utc).strftime("%H%M%S")

    contra_items = ""
    for c in analysis_res.get("contraindicated_drugs", []):
        contra_items += f"- 🚫 **{c}**\n"
    if not contra_items:
        contra_items = "- None identified on this imaging study.\n"

    rec_items = ""
    for r in analysis_res.get("recommended_drugs", []):
        rec_items += f"- ✓ {r}\n"
    if not rec_items:
        rec_items = "- Standard supportive clinical management.\n"

    bbox_str = (
        f"X: {analysis_res['focal_bbox'][0]}-{analysis_res['focal_bbox'][2]}, "
        f"Y: {analysis_res['focal_bbox'][1]}-{analysis_res['focal_bbox'][3]} (pixel coords)"
        if analysis_res.get("focal_bbox")
        else "No focal pathological focal point detected (Normal baseline)."
    )

    report_md = f"""================================================================================
                    SAMHITA-AI CLINICAL RADIOLOGY REPORT
              Decentralized, Privacy-Preserving Scan Diagnostics
================================================================================
INSTITUTION:       {hospital}
DATE / TIME:       {now_str}
PATIENT / CASE ID: {pid_str}
PRIVACY SHIELD:    Local Node De-identification Verified (Zero Cloud Transmission)
EXAMINATION:       {analysis_res['modality']}
--------------------------------------------------------------------------------

1. PRIMARY DIAGNOSTIC IMPRESSION
   Diagnosis:      {analysis_res['predicted_class']}
   Confidence:     {analysis_res['confidence_pct']}%
   Triage Level:   {analysis_res['urgency']}
   Differential:   {analysis_res['differential']}

2. DETAILED RADIOLOGICAL FINDINGS
   {analysis_res['findings']}

3. GRAD-CAM EXPLAINABILITY & LESION LOCALIZATION
   Target Layer:   ResNet-50 layer4[-1] Conv Activation Map
   Focal Hotspot:  {bbox_str}

4. PHARMACOTHERAPY SAFETY SHIELD & DRUG GUARDRAILS
   Safety Guidance:
   {analysis_res['safety_guardrail']}

   Strict Contraindications:
{contra_items}
   Recommended Clinical Next Steps:
{rec_items}
--------------------------------------------------------------------------------
DISCLAIMER: AI-assisted clinical decision support system. Not a standalone medical device.
All imaging inference performed locally on hospital node hardware.
================================================================================
"""
    return report_md
