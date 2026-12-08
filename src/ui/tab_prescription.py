"""Tab 6: Printable Hospital Prescription (Rx) & Medication Builder.

Allows physicians to write structured prescriptions using condition-verified
medicines from hospital cohorts (prefix autocomplete + custom manual entry),
set Morning-Afternoon-Night (1-0-1) dosage schedules, food timing, and duration,
cross-check patient contraindications, and print an A4 hospital Rx sheet.
"""
from datetime import datetime
import html
from typing import Any, Optional
import streamlit as st
import streamlit.components.v1 as components

import config
from src.node.db import query_cards
from src.node.node import get_node
from src.ui.components import empty_state


SCHEDULE_PRESETS = [
    "1 - 0 - 1",
    "1 - 0 - 0",
    "0 - 0 - 1",
    "1 - 1 - 1",
    "0 - 1 - 0",
    "SOS",
    "Custom",
]

SCHEDULE_DESCRIPTIONS = {
    "1 - 0 - 1": "Morning & Night (Twice daily / BD)",
    "1 - 0 - 0": "Morning only (Once daily / OD)",
    "0 - 0 - 1": "Night only (Bedtime / HS)",
    "1 - 1 - 1": "Morning, Afternoon & Night (Thrice daily / TDS)",
    "0 - 1 - 0": "Afternoon only",
    "SOS": "As needed (PRN)",
}

FOOD_TIMINGS = [
    "After Food",
    "Before Food",
    "With Food",
    "Empty Stomach",
    "At Bedtime",
]

DOSE_SLOT_CHOICES = ["0", "½", "1", "1½", "2"]


@st.cache_data(ttl=60, show_spinner=False)
def _load_hospital_formulary() -> tuple[list[str], dict[str, list[str]]]:
    """Load unique effective medicines and per-diagnosis recommendations across hospital DBs."""
    all_drugs: set[str] = set()
    by_dx: dict[str, dict[str, int]] = {}

    for h_name in config.HOSPITALS:
        for c in query_cards(h_name):
            dx = str(c.get("primary_diagnosis") or "").strip()
            for item in (c.get("effective_drugs_csv") or "").split(","):
                drug = item.strip()
                if not drug:
                    continue
                all_drugs.add(drug)
                if dx:
                    by_dx.setdefault(dx, {})
                    by_dx[dx][drug] = by_dx[dx].get(drug, 0) + 1

    ranked_by_dx: dict[str, list[str]] = {}
    for dx, counts in by_dx.items():
        ranked_by_dx[dx] = [
            d for d, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

    return sorted(all_drugs), ranked_by_dx


def _check_medication_safety(
    med_name: str,
    contraindicated_list: list[str],
    allergies_list: list[str],
    egfr_val: Optional[float],
    bp_sys: Optional[float],
) -> list[str]:
    """Cross-check selected medicine against patient contraindications, allergies, and vitals."""
    warnings_found: list[str] = []
    med_low = med_name.lower().strip()
    if not med_low:
        return warnings_found

    for allergy in allergies_list:
        a_low = allergy.lower().strip()
        if a_low and (a_low in med_low or med_low in a_low):
            warnings_found.append(f"Documented allergy conflict: {allergy}")

    for contra in contraindicated_list:
        c_low = contra.lower().strip()
        if not c_low:
            continue
        # Match direct drug word overlap (>= 4 chars)
        tokens = [t for t in med_low.replace("/", " ").split() if len(t) >= 4]
        if c_low in med_low or any(t in c_low for t in tokens):
            warnings_found.append(f"Patient contraindication flagged: {contra}")

    if egfr_val is not None and float(egfr_val) < 30.0:
        if any(k in med_low for k in ("metformin", "nitrofurantoin", "ibuprofen", "diclofenac", "naproxen")):
            warnings_found.append(
                f"Renal guardrail: eGFR is {egfr_val:.1f} mL/min (< 30) — avoid or adjust nephrotoxic/renally cleared agents."
            )

    if bp_sys is not None and float(bp_sys) >= 160.0:
        if any(k in med_low for k in ("sumatriptan", "zolmitriptan", "pseudoephedrine")):
            warnings_found.append(
                f"Hypertension guardrail: Systolic BP is {int(bp_sys)} mmHg — vasoconstrictors/triptans require caution."
            )

    return warnings_found


def _build_printable_rx_html(
    hospital: str,
    rx_no: str,
    rx_date: str,
    doctor_name: str,
    doctor_qual: str,
    doctor_reg: str,
    department: str,
    patient_name: str,
    patient_id: str,
    patient_age_gender: str,
    diagnosis: str,
    vitals_line: str,
    clinical_notes: str,
    follow_up: str,
    meds: list[dict[str, Any]],
    handwritten_style: bool = True,
    embed_print_button: bool = True,
) -> str:
    """Build crisp A4 white-paper printable hospital prescription HTML."""
    rx_font_family = "'Caveat', 'Segoe Script', 'Bradley Hand', cursive" if handwritten_style else "'Inter', 'Segoe UI', Arial, sans-serif"
    rx_font_size = "18px" if handwritten_style else "13.5px"
    rx_line_color = "#1E3A8A" if handwritten_style else "#0F172A"

    rows_html = ""
    for idx, m in enumerate(meds, 1):
        med_n = html.escape(str(m.get("medicine", "")))
        sched = html.escape(str(m.get("schedule", "")))
        sched_sub = html.escape(SCHEDULE_DESCRIPTIONS.get(m.get("schedule", ""), ""))
        food = html.escape(str(m.get("food", "")))
        dur = html.escape(str(m.get("duration", "")))
        instr = html.escape(str(m.get("instructions", "")))
        instr_html = f'<div class="med-note">Note: {instr}</div>' if instr else ""
        sub_html = f'<div class="sched-sub">{sched_sub}</div>' if sched_sub else ""
        rows_html += f"""
        <tr>
          <td class="col-num">{idx}.</td>
          <td class="col-med">
            <div class="med-title">{med_n}</div>
            {instr_html}
          </td>
          <td class="col-sched">
            <div class="sched-code">{sched}</div>
            {sub_html}
          </td>
          <td class="col-food">{food}</td>
          <td class="col-dur">{dur}</td>
        </tr>
        """

    if not rows_html:
        rows_html = """
        <tr>
          <td colspan="5" style="text-align:center;color:#64748B;padding:24px;font-style:italic;">
            No medications added to this prescription yet. Use the Medication Builder above to add medicines.
          </td>
        </tr>
        """

    notes_block = (
        f'<div class="notes-box"><b>Clinical Impression / Advice:</b> <span class="rx-hand">{html.escape(clinical_notes)}</span></div>'
        if clinical_notes.strip()
        else ""
    )
    vitals_block = (
        f'<div class="meta-item"><b>Vitals:</b> {html.escape(vitals_line)}</div>'
        if vitals_line.strip()
        else ""
    )

    toolbar_html = (
        """
        <div class="no-print toolbar">
          <div style="font-size:12px;color:#CBD5E1;">📄 Live Hospital A4 Prescription Preview (Prints clean white paper sheet only)</div>
          <button class="print-btn" onclick="window.print()">🖨️ Print Prescription</button>
        </div>
        """
        if embed_print_button
        else ""
    )

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <title>Prescription {html.escape(rx_no)} - {html.escape(hospital)}</title>
      <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@600;700&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
      <style>
        @page {{
          size: A4;
          margin: 12mm;
        }}
        * {{
          box-sizing: border-box;
        }}
        body {{
          margin: 0;
          padding: 0;
          background: transparent;
          font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
          color: #0F172A;
        }}
        .toolbar {{
          display: flex;
          justify-content: space-between;
          align-items: center;
          background: #181E2C;
          border: 1px solid #2B354C;
          border-radius: 10px;
          padding: 10px 14px;
          margin-bottom: 12px;
        }}
        .print-btn {{
          background: linear-gradient(135deg, #2563EB, #0EA5E9);
          color: #FFFFFF;
          border: none;
          border-radius: 8px;
          padding: 8px 18px;
          font-size: 13px;
          font-weight: 700;
          cursor: pointer;
          box-shadow: 0 4px 12px rgba(37, 99, 235, 0.35);
          transition: transform 0.15s ease, filter 0.15s ease;
        }}
        .print-btn:hover {{
          transform: translateY(-1px);
          filter: brightness(1.08);
        }}
        .sheet {{
          background: #FFFFFF;
          color: #0F172A;
          border-radius: 10px;
          padding: 26px 28px;
          box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
          border-top: 6px solid #1D4ED8;
          max-width: 820px;
          margin: 0 auto;
        }}
        .letterhead {{
          display: flex;
          justify-content: space-between;
          align-items: flex-start;
          border-bottom: 2px solid #1E293B;
          padding-bottom: 14px;
          margin-bottom: 14px;
        }}
        .hosp-name {{
          font-size: 21px;
          font-weight: 800;
          color: #1E3A8A;
          letter-spacing: -0.02em;
        }}
        .hosp-sub {{
          font-size: 11.5px;
          color: #475569;
          margin-top: 3px;
        }}
        .doc-block {{
          text-align: right;
        }}
        .doc-name {{
          font-size: 15px;
          font-weight: 800;
          color: #0F172A;
        }}
        .doc-meta {{
          font-size: 11.5px;
          color: #475569;
          margin-top: 2px;
        }}
        .patient-strip {{
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 8px 14px;
          background: #F8FAFC;
          border: 1px solid #CBD5E1;
          border-radius: 6px;
          padding: 10px 14px;
          font-size: 12px;
          margin-bottom: 14px;
        }}
        .meta-item b {{
          color: #334155;
        }}
        .rx-header {{
          display: flex;
          align-items: baseline;
          gap: 10px;
          margin: 8px 0 8px 0;
        }}
        .rx-symbol {{
          font-size: 30px;
          font-weight: 800;
          color: #1D4ED8;
          font-family: Georgia, serif;
          line-height: 1;
        }}
        .rx-label {{
          font-size: 12px;
          font-weight: 700;
          color: #475569;
          text-transform: uppercase;
          letter-spacing: 0.06em;
        }}
        table {{
          width: 100%;
          border-collapse: collapse;
          margin-bottom: 14px;
        }}
        th {{
          background: #EFF6FF;
          color: #1E3A8A;
          font-size: 11px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.04em;
          text-align: left;
          padding: 8px 10px;
          border-top: 1px solid #BFDBFE;
          border-bottom: 1.5px solid #93C5FD;
        }}
        td {{
          padding: 10px;
          border-bottom: 1px dashed #CBD5E1;
          vertical-align: top;
        }}
        .col-num {{
          width: 34px;
          font-weight: 700;
          color: #475569;
          font-size: 13px;
        }}
        .med-title {{
          font-family: {rx_font_family};
          font-size: {rx_font_size};
          font-weight: 700;
          color: {rx_line_color};
          line-height: 1.25;
        }}
        .med-note {{
          font-family: {rx_font_family};
          font-size: {"15px" if handwritten_style else "11.5px"};
          color: #475569;
          margin-top: 2px;
        }}
        .sched-code {{
          font-family: 'Inter', monospace;
          font-weight: 800;
          font-size: 14px;
          color: #0F172A;
          background: #F1F5F9;
          display: inline-block;
          padding: 2px 8px;
          border-radius: 4px;
          border: 1px solid #CBD5E1;
        }}
        .sched-sub {{
          font-size: 10.5px;
          color: #64748B;
          margin-top: 2px;
        }}
        .col-food, .col-dur {{
          font-size: 12.5px;
          font-weight: 600;
          color: #1E293B;
          white-space: nowrap;
        }}
        .rx-hand {{
          font-family: {rx_font_family};
          font-size: {"17px" if handwritten_style else "12.5px"};
          color: {rx_line_color};
        }}
        .notes-box {{
          background: #F8FAFC;
          border-left: 3px solid #2563EB;
          padding: 8px 12px;
          font-size: 12px;
          margin-bottom: 16px;
        }}
        .footer {{
          display: flex;
          justify-content: space-between;
          align-items: flex-end;
          border-top: 1.5px solid #CBD5E1;
          padding-top: 14px;
          margin-top: 18px;
          font-size: 12px;
        }}
        .sig-block {{
          text-align: right;
        }}
        .sig-curs {{
          font-family: 'Caveat', 'Segoe Script', cursive;
          font-size: 24px;
          font-weight: 700;
          color: #1E3A8A;
          line-height: 1.1;
        }}
        .sig-line {{
          border-top: 1px solid #334155;
          padding-top: 4px;
          margin-top: 4px;
          font-size: 11px;
          color: #475569;
          min-width: 190px;
        }}
        .disclaimer {{
          margin-top: 12px;
          font-size: 10px;
          color: #64748B;
          text-align: center;
          border-top: 1px dotted #E2E8F0;
          padding-top: 6px;
        }}
        @media print {{
          .no-print {{
            display: none !important;
          }}
          body {{
            background: #FFFFFF;
          }}
          .sheet {{
            box-shadow: none;
            border-radius: 0;
            max-width: 100%;
            padding: 6mm;
          }}
        }}
      </style>
    </head>
    <body>
      {toolbar_html}
      <div class="sheet">
        <div class="letterhead">
          <div>
            <div class="hosp-name">🏥 {html.escape(hospital)}</div>
            <div class="hosp-sub">Department of {html.escape(department)} · Clinical Outpatient &amp; Inpatient Consultation</div>
            <div class="hosp-sub"><b>Rx No:</b> {html.escape(rx_no)} &nbsp;|&nbsp; <b>Date:</b> {html.escape(rx_date)}</div>
          </div>
          <div class="doc-block">
            <div class="doc-name">{html.escape(doctor_name)}</div>
            <div class="doc-meta">{html.escape(doctor_qual)}</div>
            <div class="doc-meta">Reg. No: {html.escape(doctor_reg)}</div>
          </div>
        </div>

        <div class="patient-strip">
          <div class="meta-item"><b>Patient Name:</b> {html.escape(patient_name)}</div>
          <div class="meta-item"><b>Age / Gender:</b> {html.escape(patient_age_gender)}</div>
          <div class="meta-item"><b>Patient ID:</b> {html.escape(patient_id)}</div>
          <div class="meta-item"><b>Primary Diagnosis:</b> <span class="rx-hand">{html.escape(diagnosis)}</span></div>
          {vitals_block}
        </div>

        <div class="rx-header">
          <span class="rx-symbol">℞</span>
          <span class="rx-label">Prescribed Medications &amp; Dosage Schedule</span>
        </div>

        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Medicine Name &amp; Instructions</th>
              <th>Dosage (M - A - N)</th>
              <th>Timing</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>

        {notes_block}

        <div class="footer">
          <div>
            <div><b>Follow-Up Review:</b> <span class="rx-hand">{html.escape(follow_up)}</span></div>
            <div style="font-size:11px;color:#64748B;margin-top:4px;">Carry this prescription &amp; prior lab reports on your next visit.</div>
          </div>
          <div class="sig-block">
            <div class="sig-curs">{html.escape(doctor_name)}</div>
            <div class="sig-line">Authorized Signature · {html.escape(doctor_name)} ({html.escape(doctor_reg)})</div>
          </div>
        </div>

        <div class="disclaimer">
          Generated locally at {html.escape(hospital)} via SAMHITA-AI Clinical Support · Decision support only. Final clinical authority rests with the signing physician.
        </div>
      </div>
    </body>
    </html>
    """


@st.fragment
def _render_prescription_workspace_fragment(
    hospital: str,
    node: Any,
    token: str,
    cards: list[dict[str, Any]],
    all_drugs: list[str],
    ranked_by_dx: dict[str, list[str]],
) -> None:
    """Interactive fragment for building, safety-checking, and printing prescriptions without full reload."""
    if "rx_items" not in st.session_state:
        st.session_state["rx_items"] = []

    card_map = {c.get("patient_id"): c for c in cards}

    # 1. Consultation & Patient Context
    mode = (
        st.segmented_control(
            "Patient Source",
            ["Existing Hospital Patient", "Walk-In / New Patient"],
            default="Existing Hospital Patient" if cards else "Walk-In / New Patient",
            key="rx_patient_mode",
            label_visibility="collapsed",
        )
        or "Existing Hospital Patient"
    )

    p_name_def = ""
    p_age_gen_def = "52 yrs / F"
    p_id_def = "WALK-IN"
    p_dept_def = config.DEPARTMENTS[0]
    p_dx_def = "Hypertension"
    p_doc_def = "Dr. Ananya Rao"
    p_vitals_def = ""
    contra_list: list[str] = []
    allergies_list: list[str] = []
    egfr_val: Optional[float] = None
    bp_sys_val: Optional[float] = None
    patient_eff_drugs: list[str] = []

    if mode == "Existing Hospital Patient" and cards:
        pid_options = [c["patient_id"] for c in cards if c.get("patient_id")]

        def _fmt_p(pid: str) -> str:
            c = card_map.get(pid, {})
            return f"{pid} · {c.get('primary_diagnosis', '')} ({c.get('age_bracket', '')}, {c.get('gender', '')})"

        sel_pid = st.selectbox(
            "Select Hospital Patient Record",
            pid_options,
            format_func=_fmt_p,
            key="rx_select_pid",
        )
        chosen_card = card_map.get(sel_pid, {})
        rec = node.get_record(token, sel_pid) or {}
        personal = rec.get("personal", {})
        clinical = rec.get("clinical", {})
        vitals = clinical.get("vitals", {})
        outcome = rec.get("outcome", {})

        p_name_def = personal.get("full_name") or f"Patient {sel_pid}"
        age_raw = personal.get("age") or chosen_card.get("age_mid") or 50
        gen_raw = personal.get("gender") or chosen_card.get("gender") or "F"
        p_age_gen_def = f"{age_raw} yrs / {gen_raw}"
        p_id_def = sel_pid
        p_dept_def = chosen_card.get("department") or rec.get("department") or config.DEPARTMENTS[0]
        p_dx_def = chosen_card.get("primary_diagnosis") or clinical.get("primary_diagnosis") or ""
        p_doc_def = rec.get("physician") or "Dr. Ananya Rao"
        if not str(p_doc_def).startswith("Dr."):
            p_doc_def = f"Dr. {p_doc_def}"

        bp_sys_val = chosen_card.get("bp_systolic") or vitals.get("bp_systolic")
        bp_dia_val = vitals.get("bp_diastolic", 80)
        egfr_val = chosen_card.get("egfr") or vitals.get("egfr")
        gluc_val = chosen_card.get("glucose") or vitals.get("glucose")

        v_parts = []
        if bp_sys_val:
            v_parts.append(f"BP {int(bp_sys_val)}/{int(bp_dia_val)} mmHg")
        if egfr_val is not None:
            v_parts.append(f"eGFR {float(egfr_val):.0f}")
        if gluc_val is not None:
            v_parts.append(f"Glucose {int(gluc_val)}")
        p_vitals_def = " · ".join(v_parts)

        contra_list = list(outcome.get("contraindicated_drugs") or [])
        if not contra_list and chosen_card.get("contraindicated_drugs_csv"):
            contra_list = [x.strip() for x in chosen_card["contraindicated_drugs_csv"].split(",") if x.strip()]
        allergies_list = list(clinical.get("allergies") or [])
        patient_eff_drugs = list(outcome.get("effective_drugs") or [])
        if not patient_eff_drugs and chosen_card.get("effective_drugs_csv"):
            patient_eff_drugs = [x.strip() for x in chosen_card["effective_drugs_csv"].split(",") if x.strip()]

    # Consultation Header Inputs
    with st.expander("🏥 Doctor Consultation & Patient Header Details", expanded=True):
        h1, h2, h3, h4 = st.columns(4)
        with h1:
            doctor_name = st.text_input("Consulting Doctor", value=p_doc_def, key=f"rx_doc_{p_id_def}")
        with h2:
            doctor_qual = st.text_input("Qualification", value="MBBS, MD (Internal Medicine)", key="rx_qual")
        with h3:
            doctor_reg = st.text_input("Medical Reg. No.", value="KMC-48219", key="rx_reg")
        with h4:
            dept_idx = config.DEPARTMENTS.index(p_dept_def) if p_dept_def in config.DEPARTMENTS else 0
            department = st.selectbox("Department", config.DEPARTMENTS, index=dept_idx, key=f"rx_dept_{p_id_def}")

        p1, p2, p3, p4 = st.columns(4)
        with p1:
            patient_name = st.text_input("Patient Full Name", value=p_name_def or "Walk-In Patient", key=f"rx_pname_{p_id_def}")
        with p2:
            patient_age_gender = st.text_input("Age / Gender", value=p_age_gen_def, key=f"rx_page_{p_id_def}")
        with p3:
            diagnosis = st.text_input("Diagnosis / Chief Complaint", value=p_dx_def, key=f"rx_pdx_{p_id_def}")
        with p4:
            vitals_line = st.text_input("Vitals Summary", value=p_vitals_def, key=f"rx_pvitals_{p_id_def}")

    st.markdown("---")

    # 2. Smart Medicine Search & Dosage Builder
    st.markdown("**💊 Add Medicine to Prescription**")

    # Prioritize condition-specific medicines at the top of the autocomplete formulary
    dx_suggested = ranked_by_dx.get(diagnosis.strip(), [])
    merged_formulary = list(dx_suggested) + [d for d in all_drugs if d not in dx_suggested]

    # Quick one-click buttons for medicines proven effective in this condition/patient
    quick_picks = patient_eff_drugs or dx_suggested[:4]
    if quick_picks:
        st.caption(f"Suggested medicines from {diagnosis or 'hospital'} cases (click to pre-fill or search any medicine below):")
        q_cols = st.columns(min(4, len(quick_picks)))
        for idx, q_drug in enumerate(quick_picks[:4]):
            with q_cols[idx]:
                if st.button(f"+ {q_drug}", key=f"rx_qpick_{idx}_{p_id_def}", use_container_width=True):
                    st.session_state["rx_med_search"] = q_drug

    m_col1, m_col2, m_col3 = st.columns([2.2, 1.3, 1.0])
    with m_col1:
        selected_med = st.selectbox(
            "Medicine Name (Type starting letters to search, or type new medicine & press Enter)",
            options=merged_formulary,
            index=None,
            accept_new_options=True,
            filter_mode="prefix",
            placeholder="Start typing e.g. Am, At, Me, Su... or type custom drug",
            key="rx_med_search",
        )
    with m_col2:
        food_timing = st.selectbox("Food Timing", FOOD_TIMINGS, key="rx_food")
    with m_col3:
        dur_c1, dur_c2 = st.columns(2)
        with dur_c1:
            dur_num = st.number_input("Duration", min_value=1, max_value=365, value=14, key="rx_dur_n")
        with dur_c2:
            dur_unit = st.selectbox("Unit", ["Days", "Weeks", "Months", "Continuous"], key="rx_dur_u")

    # Morning - Afternoon - Night (1 - 0 - 1) Dosage Schedule Selector
    st.markdown('<div style="font-size:12px;font-weight:600;color:#CBD5E1;margin-top:4px;">Dosage Schedule (Morning - Afternoon - Night):</div>', unsafe_allow_html=True)
    sched_choice = (
        st.pills(
            "Dosage Schedule",
            SCHEDULE_PRESETS,
            default="1 - 0 - 1",
            key="rx_sched_pills",
            label_visibility="collapsed",
        )
        or "1 - 0 - 1"
    )

    if sched_choice == "Custom":
        sc1, sc2, sc3, sc_note = st.columns([1, 1, 1, 2.5])
        with sc1:
            d_m = st.selectbox("Morning", DOSE_SLOT_CHOICES, index=2, key="rx_dm")
        with sc2:
            d_a = st.selectbox("Afternoon", DOSE_SLOT_CHOICES, index=0, key="rx_da")
        with sc3:
            d_n = st.selectbox("Night", DOSE_SLOT_CHOICES, index=2, key="rx_dn")
        final_schedule = f"{d_m} - {d_a} - {d_n}"
        with sc_note:
            med_notes = st.text_input("Special Instructions (Optional)", placeholder="e.g. Take with warm water", key="rx_med_note_c")
    else:
        final_schedule = sched_choice
        med_notes = st.text_input("Special Instructions (Optional)", placeholder="e.g. Take with warm water, avoid alcohol", key="rx_med_note")

    # Live Safety Cross-Check on selected medicine
    if selected_med:
        safety_warns = _check_medication_safety(
            str(selected_med), contra_list, allergies_list, egfr_val, bp_sys_val
        )
        for sw in safety_warns:
            st.warning(f"⚠️ SAMHITA Safety Guardrail: {sw}")

    add_col1, add_col2 = st.columns([1.4, 3.6])
    with add_col1:
        if st.button("➕ Add Medicine to Rx", key="btn_add_rx_med", type="primary", use_container_width=True):
            if not selected_med or not str(selected_med).strip():
                st.error("Please select or type a medicine name first.")
            else:
                dur_str = "Continuous" if dur_unit == "Continuous" else f"{int(dur_num)} {dur_unit}"
                st.session_state["rx_items"].append({
                    "medicine": str(selected_med).strip(),
                    "schedule": final_schedule,
                    "food": food_timing,
                    "duration": dur_str,
                    "instructions": med_notes.strip(),
                })
                st.toast(f"Added {selected_med} ({final_schedule}) to prescription", icon="💊")

    # Show current list with remove buttons
    rx_items: list[dict[str, Any]] = st.session_state["rx_items"]
    if rx_items:
        st.markdown("---")
        lh1, lh2 = st.columns([4, 1])
        with lh1:
            st.markdown(f"**Added Medicines ({len(rx_items)})**")
        with lh2:
            if st.button("🗑️ Clear All Rx", key="btn_clear_rx_items", use_container_width=True):
                st.session_state["rx_items"] = []
                st.rerun(scope="fragment")

        for i, item in enumerate(rx_items):
            r1, r2, r3, r4, r5 = st.columns([2.5, 1.2, 1.2, 1.0, 0.5])
            r1.markdown(f"**{i + 1}. {html.escape(item['medicine'])}**" + (f" — _{html.escape(item['instructions'])}_" if item.get("instructions") else ""))
            r2.markdown(f"`{item['schedule']}`")
            r3.write(item["food"])
            r4.write(item["duration"])
            if r5.button("❌", key=f"rx_del_{i}", help="Remove medicine"):
                st.session_state["rx_items"].pop(i)
                st.rerun(scope="fragment")

    st.markdown("---")

    # 3. Advice, Follow-Up, Print Style & Printable Sheet
    adv1, adv2, adv3 = st.columns([2.4, 1.4, 1.2])
    with adv1:
        clinical_notes = st.text_input(
            "Clinical Advice / Dietary Notes",
            value="Low-salt diet, regular hydration, monitor vitals at home.",
            key="rx_advice",
        )
    with adv2:
        follow_up = st.text_input("Follow-Up After", value="After 2 Weeks", key="rx_followup")
    with adv3:
        print_style = st.selectbox(
            "Prescription Pad Style",
            ["Handwritten-Style Doctor Rx", "Formal Digital Print"],
            key="rx_print_style",
        )

    handwritten_mode = print_style == "Handwritten-Style Doctor Rx"
    now = datetime.now()
    hosp_prefix = config.HOSPITAL_PREFIX.get(hospital, "RX")
    rx_no = f"{hosp_prefix}-RX-{now.strftime('%m%d%H%M')}"
    rx_date = now.strftime("%d %b %Y, %I:%M %p")

    printable_html = _build_printable_rx_html(
        hospital=hospital,
        rx_no=rx_no,
        rx_date=rx_date,
        doctor_name=doctor_name or "Dr. Attending Physician",
        doctor_qual=doctor_qual,
        doctor_reg=doctor_reg,
        department=department,
        patient_name=patient_name or "Patient",
        patient_id=p_id_def,
        patient_age_gender=patient_age_gender,
        diagnosis=diagnosis or "Clinical Evaluation",
        vitals_line=vitals_line,
        clinical_notes=clinical_notes,
        follow_up=follow_up,
        meds=rx_items,
        handwritten_style=handwritten_mode,
        embed_print_button=True,
    )

    download_html = _build_printable_rx_html(
        hospital=hospital,
        rx_no=rx_no,
        rx_date=rx_date,
        doctor_name=doctor_name or "Dr. Attending Physician",
        doctor_qual=doctor_qual,
        doctor_reg=doctor_reg,
        department=department,
        patient_name=patient_name or "Patient",
        patient_id=p_id_def,
        patient_age_gender=patient_age_gender,
        diagnosis=diagnosis or "Clinical Evaluation",
        vitals_line=vitals_line,
        clinical_notes=clinical_notes,
        follow_up=follow_up,
        meds=rx_items,
        handwritten_style=handwritten_mode,
        embed_print_button=False,
    )

    # Dynamic height based on medicine count
    preview_height = 540 + max(0, len(rx_items) - 1) * 52
    components.html(printable_html, height=preview_height, scrolling=True)

    st.download_button(
        "📥 Download Printable A4 Prescription (.html)",
        data=download_html,
        file_name=f"SAMHITA_Rx_{p_id_def}_{now.strftime('%Y%m%d')}.html",
        mime="text/html",
        use_container_width=True,
    )


def render_tab_prescription(hospital: str) -> None:
    """Render Tab 6: Printable Hospital Prescription Writer."""
    st.markdown(
        '<div class="motion-enter" style="font-size:22px;font-weight:700;color:#F8FAFC;">Prescription Pad &amp; Print Studio</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:14px;">'
        f"Generate hospital-branded, safety-checked prescriptions for {html.escape(hospital)} with morning-afternoon-night schedules and instant A4 printing.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to write and print prescriptions.")
        return

    node = get_node(hospital)
    cards = node.card_rows(session_token=token) if hasattr(node, "card_rows") else []
    all_drugs, ranked_by_dx = _load_hospital_formulary()

    _render_prescription_workspace_fragment(
        hospital=hospital,
        node=node,
        token=token,
        cards=cards,
        all_drugs=all_drugs,
        ranked_by_dx=ranked_by_dx,
    )
