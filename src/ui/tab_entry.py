from datetime import date
import html
from typing import Any
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import config
from src.node.dx_vocab import COMORBIDITIES, PRIMARY_DIAGNOSES, list_concept_labels, normalize
from src.node.node import get_node
from src.report_parser import parse_report
from src.ui.agent_trace import render_agent_trace
from src.ui.components import card, chip, stat


def render_tab_entry(hospital: str) -> None:
    """Render Tab 2: Patient Data Entry form with GEO summarization and outcome predictions."""
    st.markdown(
        '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Patient Data Entry</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:12px;">'
        f"Enter clinical encounter for {hospital}. Data is isolated and de-identified locally.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to access patient data entry.")
        return

    node = get_node(hospital)
    existing_cases = node.list_cases(session_token=token)

    # Form version counter to reset inputs after successful submission
    if "form_version" not in st.session_state:
        st.session_state["form_version"] = 0
    fv = st.session_state["form_version"]

    # Mode toggle (Modern Segmented Control)
    mode = (
        st.segmented_control(
            "Entry Mode",
            ["New patient", "Update existing"],
            default="New patient",
            key=f"entry_mode_{fv}",
            label_visibility="collapsed",
        )
        or "New patient"
    )

    selected_pid = None
    loaded_record: dict[str, Any] = {}

    cards_list = node.card_rows(session_token=token)
    cards_dict = {c["patient_id"]: c for c in cards_list}

    if mode == "Update existing":
        if not existing_cases:
            st.warning("No existing cases found in this hospital node.")
            return

        # Build doctor-friendly labels directly from fast SQLite cards (avoids 350 disk reads)
        label_map: dict[str, str] = {}
        for pid in existing_cases:
            c_info = cards_dict.get(pid, {})
            p_dept = c_info.get("department", "")
            p_age_b = c_info.get("age_bracket", "")
            p_gender = str(c_info.get("gender", ""))[:1]
            p_diag = c_info.get("primary_diagnosis", "")

            parts = []
            if p_dept:
                parts.append(p_dept)
            if p_age_b:
                parts.append(f"{p_age_b} {p_gender}".strip())
            if p_diag:
                parts.append(p_diag)
            meta_str = " | ".join(parts)

            label_map[pid] = f"{pid} — {meta_str}" if meta_str else pid

        selected_pid = st.selectbox(
            "Select Patient to Update",
            options=existing_cases,
            format_func=lambda pid: label_map.get(pid, pid),
            key=f"select_pid_{fv}",
        )
        if selected_pid:
            rec = node.get_record(token, selected_pid)
            if rec:
                loaded_record = rec
                c_card = cards_dict.get(selected_pid, {})
                if c_card.get("dx_concept") is None:
                    st.markdown(
                        '<div style="margin: 8px 0;"><span class="badge" style="background:#451A1A;color:#F87171;border:1px solid #7F1D1D;padding:4px 10px;border-radius:6px;font-weight:600;font-size:12px;">Not matched: unmapped diagnosis</span></div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.error("Failed to load existing record.")

    # Unique context key ensures inputs re-populate whenever patient selection or mode changes
    ctx_key = f"{mode}_{selected_pid or 'new'}_{fv}"

    if mode != "Update existing":
        # New Patient Mode: Pre-calculate next sequential ID and display visibly upfront
        current_dept = st.session_state.get(f"dept_{ctx_key}", config.DEPARTMENTS[0])
        next_id = node.next_patient_id(current_dept, session_token=token)
        st.markdown(
            f'<div class="motion-enter" style="background:#131722;border:1px solid #2B354C;border-radius:10px;padding:12px 16px;margin:10px 0 16px 0;display:flex;align-items:center;justify-content:space-between;">'
            f'<div><span style="color:#94A3B8;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;"><span class="live-dot"></span>Assigned Patient ID (Auto-Incremented):</span>'
            f'<div style="color:#38BDF8;font-size:22px;font-weight:800;font-family:monospace;margin-top:2px;">{next_id}</div></div>'
            f'<span class="badge badge-local" style="font-size:12px;padding:4px 10px;">Department: {current_dept}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # Pre-extract sections from loaded record
    p_data = loaded_record.get("personal", {})
    h_data = loaded_record.get("history", {})
    c_data = loaded_record.get("clinical", {})
    v_data = c_data.get("vitals", {})
    o_data = loaded_record.get("outcome", {})

    # 1. Hospital Context & Administrative Details
    st.markdown('<div class="section-heading">Hospital Context & Administrative Details</div>', unsafe_allow_html=True)
    c_admin1, c_admin2, c_admin3 = st.columns(3)
    with c_admin1:
        st.text_input("Home Hospital Node", value=hospital, disabled=True)
    with c_admin2:
        dept = st.selectbox(
            "Department *",
            config.DEPARTMENTS,
            index=config.DEPARTMENTS.index(loaded_record.get("department"))
            if loaded_record.get("department") in config.DEPARTMENTS
            else 0,
            key=f"dept_{ctx_key}",
        )
    with c_admin3:
        physician = st.text_input(
            "Attending Physician *",
            value=loaded_record.get("physician", ""),
            key=f"physician_{ctx_key}",
        )

    # 2. Patient Identity & Demographics
    st.markdown('<div class="section-heading">Patient Identity & Demographics (PII Scrubbed Locally)</div>', unsafe_allow_html=True)
    c_p1, c_p2, c_p3 = st.columns(3)
    with c_p1:
        full_name = st.text_input("Full Name *", value=p_data.get("full_name", ""), key=f"name_{ctx_key}")
        phone = st.text_input("Phone Number", value=p_data.get("phone", ""), key=f"phone_{ctx_key}")
    with c_p2:
        dob_val = st.date_input(
            "Date of Birth",
            value=date.fromisoformat(p_data["dob"])
            if p_data.get("dob")
            else None,
            min_value=date(1900, 1, 1),
            max_value=date.today(),
            key=f"dob_{ctx_key}",
        )
        email = st.text_input("Email Address", value=p_data.get("email", ""), key=f"email_{ctx_key}")
    with c_p3:
        # Calculate age if DOB provided, otherwise allow numeric entry
        calc_age = None
        if dob_val:
            today = date.today()
            calc_age = today.year - dob_val.year - ((today.month, today.day) < (dob_val.month, dob_val.day))

        age_val = st.number_input(
            "Age *",
            min_value=0,
            max_value=120,
            value=int(calc_age if calc_age is not None else p_data.get("age", 45)),
            key=f"age_{ctx_key}",
        )
        gender = st.selectbox(
            "Gender",
            ["Male", "Female", "Other", "Unknown"],
            index=["Male", "Female", "Other", "Unknown"].index(p_data.get("gender"))
            if p_data.get("gender") in ["Male", "Female", "Other", "Unknown"]
            else 0,
            key=f"gender_{ctx_key}",
        )

    address = st.text_input("Home Address", value=p_data.get("address", ""), key=f"addr_{ctx_key}")
    em_contact = st.text_input("Emergency Contact", value=p_data.get("emergency_contact_name", ""), key=f"em_{ctx_key}")

    # 3. Clinical Information & History
    st.markdown('<div class="section-heading">Clinical Information & History</div>', unsafe_allow_html=True)
    c_c1, c_c2 = st.columns(2)
    with c_c1:
        past_med = st.text_area("Past Medical History", value=h_data.get("past_medical", ""), height=90, key=f"past_med_{ctx_key}")
        surgical_hist = st.text_area("Surgical History", value=h_data.get("surgical", ""), height=70, key=f"surg_{ctx_key}")
        family_hist = st.text_area("Family History", value=h_data.get("family", ""), height=70, key=f"fam_{ctx_key}")
        meds_text = st.text_area("Current Baseline Medications", value=h_data.get("current_medications", ""), height=70, key=f"meds_{ctx_key}")
        visit_date = st.date_input(
            "Encounter Date *",
            value=date.fromisoformat(loaded_record["visit_date"])
            if loaded_record.get("visit_date")
            else date.today(),
            min_value=date(1990, 1, 1),
            max_value=date.today(),
            key=f"visit_date_{ctx_key}",
        )

    with c_c2:
        concept_labels = list_concept_labels()
        dx_select_options = PRIMARY_DIAGNOSES + ["Other (kept local, not shared)"]

        current_dx = c_data.get("primary_diagnosis", "")
        default_dx_idx = 0
        if current_dx in dx_select_options:
            default_dx_idx = dx_select_options.index(current_dx)
        elif current_dx:
            nc = normalize(current_dx)
            if nc and nc.label in dx_select_options:
                default_dx_idx = dx_select_options.index(nc.label)
            else:
                default_dx_idx = len(dx_select_options) - 1

        chosen_primary_dx = st.selectbox(
            "Primary Diagnosis *",
            options=dx_select_options,
            index=default_dx_idx,
            key=f"primary_diag_{ctx_key}",
        )
        custom_dx = ""
        if chosen_primary_dx == "Other (kept local, not shared)":
            st.markdown(
                '<span class="badge" style="background:#451A1A;color:#F87171;border:1px solid #7F1D1D;padding:4px 10px;border-radius:6px;font-weight:600;font-size:12px;">Not matched: unmapped diagnosis</span>',
                unsafe_allow_html=True,
            )
            custom_dx = st.text_input(
                "Specify Unmapped Condition (kept local, not shared) *",
                value=c_data.get("primary_diagnosis", "") if current_dx not in concept_labels else "",
                key=f"custom_dx_{ctx_key}",
            )

        current_comorbs = c_data.get("comorbidities", [])
        default_comorbs = [c for c in current_comorbs if c in COMORBIDITIES]
        chosen_comorbs = st.multiselect(
            "Comorbidities (Standardized Taxonomy)",
            options=COMORBIDITIES,
            default=default_comorbs,
            key=f"comorbs_{ctx_key}",
        )
        custom_comorbs_default = ", ".join([c for c in current_comorbs if c not in COMORBIDITIES])
        extra_comorbs = st.text_input(
            "Additional Comorbidities / Custom Tags (kept local, excluded from matching)",
            value=custom_comorbs_default,
            key=f"extra_comorbs_{ctx_key}",
        )
        drug_allergies = st.text_input(
            "Drug Allergies (comma-separated)",
            value=", ".join(c_data.get("allergies", [])),
            key=f"allergies_{ctx_key}",
        )

    # 4. Diagnostic Reports & Lab Extraction
    st.markdown('<div class="section-heading">Diagnostic Reports & Lab Extraction</div>', unsafe_allow_html=True)
    uploaded_files = st.file_uploader(
        "Upload lab reports or clinical notes (PDF, JPG, PNG, TXT)",
        accept_multiple_files=True,
        type=["pdf", "png", "jpg", "jpeg", "txt"],
        key=f"uploader_{ctx_key}",
    )

    extracted_vitals: dict[str, Any] = dict(v_data)
    uploaded_payloads: dict[str, bytes] = {}

    if uploaded_files:
        for uf in uploaded_files:
            file_bytes = uf.read()
            uploaded_payloads[uf.name] = file_bytes
            parsed = parse_report(uf.name, file_bytes)
            if parsed.get("vitals"):
                extracted_vitals.update(parsed["vitals"])
                st.success(f"Extracted parameters from **{uf.name}**: {parsed['vitals']}")

    # 5. Physiological Measurements & Vitals
    st.markdown('<div class="section-heading">Physiological Measurements & Vitals</div>', unsafe_allow_html=True)
    c_v1, c_v2, c_v3, c_v4, c_v5 = st.columns(5)
    with c_v1:
        bp_sys = st.number_input("Systolic BP", value=int(extracted_vitals.get("bp_systolic", 130)), key=f"bp_sys_{ctx_key}")
    with c_v2:
        bp_dia = st.number_input("Diastolic BP", value=int(extracted_vitals.get("bp_diastolic", 85)), key=f"bp_dia_{ctx_key}")
    with c_v3:
        creat = st.number_input("Creatinine (mg/dL)", value=float(extracted_vitals.get("creatinine", 1.2)), step=0.1, key=f"creat_{ctx_key}")
    with c_v4:
        egfr_val = st.number_input("eGFR (mL/min)", value=float(extracted_vitals.get("egfr", 55.0)), step=1.0, key=f"egfr_{ctx_key}")
    with c_v5:
        glucose = st.number_input("Glucose (mg/dL)", value=int(extracted_vitals.get("glucose", 140)), key=f"gluc_{ctx_key}")

    # 6. Clinical Timeline (Chronological Encounters)
    st.markdown('<div class="section-heading">Clinical Timeline (Multi-interval Care Progression)</div>', unsafe_allow_html=True)
    existing_tl = loaded_record.get("timeline", [])
    if existing_tl:
        init_tl_df = pd.DataFrame(existing_tl)
    else:
        init_tl_df = pd.DataFrame(
            [
                {"day_offset": 0, "interval": "Initial Presentation", "vitals": f"BP {bp_sys}/{bp_dia}", "interventions": "Baseline evaluation"},
                {"day_offset": 3, "interval": "Follow-up Day 3", "vitals": "Stabilized", "interventions": "Adjusted medication"},
            ]
        )

    timeline_editor = st.data_editor(
        init_tl_df,
        num_rows="dynamic",
        use_container_width=True,
        key=f"timeline_editor_{ctx_key}",
    )

    # 7. Treatment, Recovery, & Outcomes
    st.markdown('<div class="section-heading">Treatment, Recovery, & Outcomes</div>', unsafe_allow_html=True)
    c_o1, c_o2 = st.columns(2)
    with c_o1:
        eff_drugs = st.text_input(
            "Effective Drugs (comma-separated)",
            value=", ".join(o_data.get("effective_drugs", [])),
            key=f"eff_drugs_{ctx_key}",
        )
        contra_drugs = st.text_input(
            "Contraindicated / Discontinued Drugs",
            value=", ".join(o_data.get("contraindicated_drugs", [])),
            key=f"contra_drugs_{ctx_key}",
        )
        treatment_changed = st.checkbox("Treatment Protocol Was Changed", value=bool(o_data.get("treatment_changed")), key=f"tx_changed_{ctx_key}")
        change_reason = None
        if treatment_changed:
            change_reason = st.selectbox(
                "Reason for Treatment Change",
                config.CHANGE_REASONS,
                index=config.CHANGE_REASONS.index(o_data.get("change_reason"))
                if o_data.get("change_reason") in config.CHANGE_REASONS
                else 0,
                key=f"chg_reason_{ctx_key}",
            )

    with c_o2:
        status_choice = st.selectbox(
            "Clinical Status Outcome *",
            config.STATUS_OPTIONS,
            index=config.STATUS_OPTIONS.index(o_data.get("status"))
            if o_data.get("status") in config.STATUS_OPTIONS
            else 0,
            key=f"status_{ctx_key}",
        )
        recovery_days = st.number_input(
            "Days to Recovery / Stabilization",
            min_value=0,
            max_value=365,
            value=int(o_data.get("days_to_recovery") or 14),
            key=f"rec_days_{ctx_key}",
        )
        existing_adm = o_data.get("admitted_30d")
        if existing_adm is None:
            existing_adm = o_data.get("admitted_or_readmitted_30d")
        if existing_adm is True or existing_adm == 1 or str(existing_adm).lower() == "yes":
            adm_idx = 2
        elif existing_adm is False or existing_adm == 0 or str(existing_adm).lower() == "no":
            adm_idx = 1
        else:
            adm_idx = 0

        admitted_choice = st.radio(
            "Admitted or Readmitted within 30 days",
            ["Unknown", "No", "Yes"],
            index=adm_idx,
            horizontal=True,
            key=f"admitted_{ctx_key}",
        )

    clinical_summary = st.text_area(
        "Clinical Impression & Narrative Plan *",
        value=o_data.get("summary", ""),
        height=100,
        help="Will be scrubbed for PII and summarized via BLUF optimization.",
        key=f"narrative_{ctx_key}",
    )

    # Submission Action
    submit_btn = st.button("💾 Submit & Run GEO Ingest Pipeline", type="primary")

    if submit_btn:
        # Determine final diagnosis string
        if chosen_primary_dx == "Other (kept local, not shared)":
            final_primary_dx = custom_dx.strip() or "Other (unmapped)"
        else:
            final_primary_dx = chosen_primary_dx

        # Validate required fields
        errors = []
        if not dept:
            errors.append("Department is required.")
        if not physician.strip():
            errors.append("Attending physician is required.")
        if age_val is None and not dob_val:
            errors.append("Age or DOB is required.")
        if not final_primary_dx.strip():
            errors.append("Primary diagnosis is required.")
        if not status_choice:
            errors.append("Clinical status is required.")
        if not clinical_summary.strip():
            errors.append("Clinical impression & plan is required.")

        if errors:
            for err in errors:
                st.error(f"⚠️ {err}")
            return

        # Prepare comorbidities list
        final_comorbs = list(chosen_comorbs)
        if extra_comorbs.strip():
            for c in extra_comorbs.split(","):
                clean_c = c.strip()
                if clean_c and clean_c not in final_comorbs:
                    final_comorbs.append(clean_c)

        # Prepare drugs lists
        final_eff_drugs = [d.strip() for d in eff_drugs.split(",") if d.strip()]
        final_contra_drugs = [d.strip() for d in contra_drugs.split(",") if d.strip()]
        final_allergies = [a.strip() for a in drug_allergies.split(",") if a.strip()]

        # Convert timeline editor back to list of dicts
        timeline_list = timeline_editor.to_dict(orient="records") if hasattr(timeline_editor, "to_dict") else []

        # Build record structure
        pid = selected_pid if (mode == "Update existing" and selected_pid) else node.next_patient_id(dept, session_token=token)
        record_to_save = {
            "patient_id": pid,
            "hospital": hospital,
            "department": dept,
            "physician": physician.strip(),
            "visit_date": str(visit_date),
            "personal": {
                "full_name": full_name.strip(),
                "dob": str(dob_val) if dob_val else "",
                "age": int(age_val),
                "gender": gender,
                "phone": phone.strip(),
                "email": email.strip(),
                "address": address.strip(),
                "emergency_contact_name": em_contact.strip(),
                "emergency_contact_phone": "",
            },
            "history": {
                "past_medical": past_med.strip(),
                "surgical": surgical_hist.strip(),
                "family": family_hist.strip(),
                "social": "",
                "current_medications": meds_text.strip(),
            },
            "clinical": {
                "primary_diagnosis": final_primary_dx,
                "comorbidities": final_comorbs,
                "allergies": final_allergies,
                "vitals": {
                    "bp_systolic": int(bp_sys),
                    "bp_diastolic": int(bp_dia),
                    "creatinine": float(creat),
                    "egfr": float(egfr_val),
                    "glucose": int(glucose),
                },
            },
            "uploads": list(uploaded_payloads.keys()),
            "timeline": timeline_list,
            "outcome": {
                "status": status_choice,
                "effective_drugs": final_eff_drugs,
                "contraindicated_drugs": final_contra_drugs,
                "summary": clinical_summary.strip(),
                "days_to_recovery": int(recovery_days) if recovery_days > 0 else None,
                "admitted_30d": 1 if admitted_choice == "Yes" else (0 if admitted_choice == "No" else None),
                "admitted_or_readmitted_30d": 1 if admitted_choice == "Yes" else (0 if admitted_choice == "No" else None),
                "treatment_changed": treatment_changed,
                "change_reason": change_reason,
            },
        }

        try:
            with st.status("🛡️ Running Local Privacy Scrubber & GEO Pipeline...", expanded=True) as ing_st:
                st.write("🔍 Scanning form fields for direct identifiers (Name, Phone, Email, Address, Dates)...")
                result = node.save_patient(record_to_save, uploads=uploaded_payloads, session_token=token)
                st.write("🔒 Tokenizing age into decadal bracket & masking exact dates to ISO week...")
                st.write("🧠 Updating local logistic & ridge predictive models...")
                ing_st.update(label=f"✅ Patient {result['patient_id']} safely de-identified & stored locally", state="complete", expanded=False)
                st.cache_data.clear()
        except PermissionError:
            st.error("🔒 Authentication expired. Please log in again using the sidebar.")
            st.session_state.pop("auth", None)
            st.rerun()
            return

        st.toast(f"Patient {result['patient_id']} saved successfully!", icon="✅")

        # Animated PII Redaction Sweep Card
        safe_name = html.escape(full_name.strip() or "Patient Name")
        components.html(
            f"""
            <!DOCTYPE html>
            <html><head><style>
              body {{ margin:0; padding:0; background:transparent; font-family:'Inter',system-ui,sans-serif; color:#E2E8F0; }}
              .box {{ background:#131722; border:1px solid #2B354C; border-radius:12px; padding:12px 16px; }}
              .hdr {{ font-size:12px; font-weight:700; color:#38BDF8; margin-bottom:8px; display:flex; justify-content:space-between; }}
              .row {{ display:grid; grid-template-columns:1fr 40px 1fr; align-items:center; gap:8px; font-size:12px; }}
              .raw {{ background:#1E293B; border:1px solid #475569; border-radius:8px; padding:8px 10px; }}
              .safe {{ background:#064E3B33; border:1px solid #059669; border-radius:8px; padding:8px 10px; opacity:0; animation: revealSafe 0.55s 0.35s forwards; }}
              .tag-red {{ background:#713F12; color:#FEF08A; padding:1px 6px; border-radius:4px; font-family:monospace; font-weight:700; }}
              .arrow {{ text-align:center; color:#34D399; font-weight:800; animation: pulseArr 1.1s infinite; }}
              @keyframes revealSafe {{ from {{ opacity:0; transform:translateX(-8px); }} to {{ opacity:1; transform:translateX(0); }} }}
              @keyframes pulseArr {{ 0%,100% {{ transform:translateX(0); opacity:0.6; }} 50% {{ transform:translateX(4px); opacity:1; }} }}
            </style></head><body>
              <div class="box">
                <div class="hdr"><span>🛡️ Live Privacy Scrubbing Transformation</span><span style="color:#34D399;">Zero Raw PII Transmitted</span></div>
                <div class="row">
                  <div class="raw"><b>Local Raw Input:</b><br/>{safe_name} · DOB &amp; Contact Stored Only Locally</div>
                  <div class="arrow">➔</div>
                  <div class="safe"><b>Federated Output:</b><br/><span class="tag-red">[REDACTED]</span> · {html.escape(str(record_to_save['clinical']['primary_diagnosis']))} ({int(age_val)//10*10}-{int(age_val)//10*10+9})</div>
                </div>
              </div>
            </body></html>
            """,
            height=96,
            scrolling=False,
        )

        # Render Agent Trace
        if result.get("agent_steps"):
            render_agent_trace(result["agent_steps"], label="GEO & Privacy Pipeline Trace", expanded=True)

        # Result Card
        summary = result.get("summary", {})
        priv_rep = summary.get("privacy_report", {})
        scrub_counts = priv_rep.get("scrubbed_counts", {})
        total_scrubbed = sum(scrub_counts.values())
        share_status = summary.get("share_status", "blocked")
        block_reason = summary.get("block_reason")

        st.markdown(
            card(
                content=f"""
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span class="badge" style="font-size:14px;font-weight:600;">Patient ID: {result['patient_id']}</span>
                    {'<span class="badge badge-peer">🟢 Shared</span>' if share_status == 'shared' else f'<span class="badge badge-warn">🔴 Blocked: {block_reason or "Policy"}</span>'}
                    <span class="badge">{total_scrubbed} items scrubbed</span>
                </div>
                <div style="font-size:13px;color:var(--muted);">
                    BLUF Headline: {summary.get('headline', '')}
                </div>
                """,
                title="GEO Processing Complete",
            ),
            unsafe_allow_html=True,
        )

        # Prediction Badges
        p_col1, p_col2 = st.columns(2)
        risk_raw = result.get("risk", {})
        risk = risk_raw.to_dict() if hasattr(risk_raw, "to_dict") else (risk_raw or {})
        rec_raw = result.get("recovery", {})
        recovery = rec_raw.to_dict() if hasattr(rec_raw, "to_dict") else (rec_raw or {})

        with p_col1:
            band = risk.get("band", "Low")
            prob = risk.get("prob") if risk.get("prob") is not None else risk.get("probability")
            method = risk.get("method", "heuristic")
            if method == "model" and prob is not None:
                risk_label = f"{band} ({int(prob * 100)}%)"
                sub_label = "Estimated from this hospital's past cases"
            else:
                risk_label = f"{band}"
                sub_label = "Rule-based indicator (not a trained model)"

            st.markdown(stat("Admission / Readmission Risk", risk_label, sublabel=sub_label), unsafe_allow_html=True)
            reasons = risk.get("reasons") or []
            if reasons:
                st.caption("Top factors: " + ", ".join(reasons[:3]))

        with p_col2:
            r_method = recovery.get("method", "historical")
            days_val = recovery.get("value") if recovery.get("value") is not None else recovery.get("expected_days")
            if r_method == "model" and days_val is not None:
                mae_val = recovery.get("mae")
                mae_str = f" ± {round(float(mae_val))}" if mae_val is not None else ""
                rec_label = f"≈ {round(float(days_val))} days{mae_str}"
                sub_rec = "Model estimate"
            elif r_method in ("historical", "cohort_median") and days_val is not None:
                sim_n = recovery.get("n") if recovery.get("n") is not None else recovery.get("similar_n", 0)
                rec_label = f"Median {round(float(days_val))} days"
                sub_rec = f"From {sim_n} similar cases"
            else:
                rec_label = "Not enough data"
                sub_rec = "Add more completed cases to train"

            st.markdown(stat("Expected Recovery Time", rec_label, sublabel=sub_rec), unsafe_allow_html=True)

        st.info("💡 See full de-identification and GEO diagnostics in the **🔒 Privacy & GEO Summaries** tab.")
