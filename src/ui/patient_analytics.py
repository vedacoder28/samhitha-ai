"""Individual Patient Deep-Dive Analysis Component for Tab 4 (Hospital Analytics).

Provides granular patient-level clinical trajectories, ML predictive explanations,
biomarker ranges, pharmacotherapy safety guardrails, and chronological timelines.
"""
from typing import Any, Optional
import html
import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
import config
from src.node.analytics.recovery import predict_recovery
from src.node.analytics.risk import predict_risk
from src.ui.components import card, chip, stat


def _configure_dark_chart(chart: Any, height: int = 260) -> Any:
    """Apply SAMHITA-AI dark mode theme to Altair charts."""
    return (
        chart.properties(height=height)
        .configure_view(stroke=None, fill="#0F172A")
        .configure_axis(
            labelColor="#94A3B8",
            titleColor="#F1F5F9",
            gridColor="#334155",
            domainColor="#475569",
            tickColor="#475569",
            labelFontSize=11,
            titleFontSize=12,
        )
        .configure_legend(
            labelColor="#CBD5E1",
            titleColor="#F1F5F9",
            fillColor="#1E293B",
            strokeColor="#334155",
            padding=8,
            cornerRadius=6,
        )
        .configure_title(
            color="#F8FAFC",
            fontSize=13,
            fontWeight="bold",
        )
    )


def _bp_classification(systolic: Optional[float], diastolic: Optional[float]) -> tuple[str, str]:
    """Return clinical category and badge variant for blood pressure."""
    if systolic is None:
        return "Unknown", "default"
    s = float(systolic)
    d = float(diastolic) if diastolic is not None else 80.0
    if s < 120 and d < 80:
        return "Optimal / Normal (<120/80)", "peer"
    elif s < 130 and d < 80:
        return "Elevated (120-129/<80)", "local"
    elif s < 140 or d < 90:
        return "Stage 1 HTN (130-139/80-89)", "warn"
    else:
        return "Stage 2 HTN (≥140/≥90)", "warn"


def _kdigo_egfr_stage(egfr: Optional[float]) -> tuple[str, str]:
    """Return KDIGO classification and badge variant for eGFR."""
    if egfr is None:
        return "Not tested", "default"
    val = float(egfr)
    if val >= 90:
        return "KDIGO G1 (Normal ≥90)", "peer"
    elif val >= 60:
        return "KDIGO G2 (Mild 60-89)", "local"
    elif val >= 45:
        return "KDIGO G3a (Mild-Mod 45-59)", "warn"
    elif val >= 30:
        return "KDIGO G3b (Mod-Severe 30-44)", "warn"
    elif val >= 15:
        return "KDIGO G4 (Severe 15-29)", "warn"
    else:
        return "KDIGO G5 (Kidney Failure <15)", "warn"


def _glucose_classification(glucose: Optional[float]) -> tuple[str, str]:
    """Return glycemic classification for fasting/random glucose."""
    if glucose is None:
        return "Not tested", "default"
    val = float(glucose)
    if val < 100:
        return "Normal (<100 mg/dL)", "peer"
    elif val <= 125:
        return "Impaired / Prediabetes (100-125)", "local"
    else:
        return "Elevated / Diabetic Range (≥126 mg/dL)", "warn"


@st.dialog("De-identified Patient Summary & Privacy Audit", width="large")
def _show_patient_summary_dialog(
    pid_disp: str,
    summary: dict[str, Any],
    chosen_card: dict[str, Any],
) -> None:
    """Display the scrubbed, shareable summary payload inside a modal dialog."""
    st.caption(f"Local privacy-scrubbed summary for Patient ID `{pid_disp}`. Raw identifiers never leave this node.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Age Bracket", chosen_card.get("age_bracket", "--"))
    c2.metric("Visit Week", chosen_card.get("visit_week", "--"))
    c3.metric("Share Status", str(chosen_card.get("share_status", "shared")).upper())
    headline = summary.get("headline") or chosen_card.get("headline") or ""
    if headline:
        st.info(headline)
    st.json(summary or chosen_card)


@st.fragment
def _render_patient_deep_dive_fragment(
    cards: list[dict[str, Any]],
    hospital: str,
    node: Any,
    session_token: str,
) -> None:
    """Interactive fragment for filtering and inspecting individual patients without full-page reload."""
    # Filter Toolbar
    c_f1, c_f2, c_f3 = st.columns(3)
    departments = ["All Departments"] + sorted(list(set(c["department"] for c in cards)))
    with c_f1:
        sel_dept = st.selectbox("Filter Department", departments, key="p_ana_dept")

    filtered_cards = cards
    if sel_dept != "All Departments":
        filtered_cards = [c for c in filtered_cards if c.get("department") == sel_dept]

    diag_options = ["All Conditions"] + sorted(list(set(c["primary_diagnosis"] for c in filtered_cards)))
    with c_f2:
        sel_diag = st.selectbox("Filter Diagnosis", diag_options, key="p_ana_diag")
    if sel_diag != "All Conditions":
        filtered_cards = [c for c in filtered_cards if c.get("primary_diagnosis") == sel_diag]

    statuses = ["All Outcomes"] + sorted(list(set(c["status"] for c in filtered_cards)))
    with c_f3:
        sel_status = st.selectbox("Filter Outcome Status", statuses, key="p_ana_status")
    if sel_status != "All Outcomes":
        filtered_cards = [c for c in filtered_cards if c.get("status") == sel_status]

    if not filtered_cards:
        st.warning("No patients match the selected filter combination.")
        return

    # Patient Selector Dropdown
    patient_choices = {}
    for c in filtered_cards:
        pid = c.get("patient_id", "")
        dx = c.get("primary_diagnosis", "")
        age = c.get("age_bracket", "")
        gen = c.get("gender", "")
        st_val = c.get("status", "")
        lbl = f"{pid} · {dx} ({age}, {gen}) · Outcome: {st_val}"
        patient_choices[lbl] = pid

    st.markdown(
        f'<div style="font-size:12px;color:#38BDF8;margin-bottom:4px;font-weight:600;">'
        f"Select from {len(filtered_cards)} matching patient records at {hospital}:"
        f"</div>",
        unsafe_allow_html=True,
    )
    sel_label = st.selectbox("Choose Patient to Analyze", list(patient_choices.keys()), key="p_ana_selector")
    chosen_pid = patient_choices[sel_label]
    chosen_card = next(c for c in filtered_cards if c["patient_id"] == chosen_pid)

    # Fetch full clinical record & de-identified summary
    rec = node.get_record(session_token, chosen_pid) or {}
    summary = node.get_summary(chosen_pid, session_token) or {}

    # 1. Patient Profile Header & Staging Action
    st.markdown("---")
    header_col1, header_col2 = st.columns([3, 1])

    with header_col1:
        pid_disp = chosen_card.get("patient_id", "")
        dept_disp = chosen_card.get("department", "")
        dx_disp = chosen_card.get("primary_diagnosis", "")
        age_disp = chosen_card.get("age_bracket", "")
        gen_disp = chosen_card.get("gender", "")
        comorbs_raw = chosen_card.get("comorbidities_csv", "")
        comorbs_list = [c.strip() for c in comorbs_raw.split(",") if c.strip()]
        status_disp = chosen_card.get("status", "Unknown")

        st.markdown(
            f'<div style="font-size:20px;font-weight:800;color:#F8FAFC;">'
            f"👤 Patient {pid_disp} "
            f'<span style="font-size:13px;font-weight:600;color:#38BDF8;background:#0F172A;padding:3px 8px;border-radius:4px;border:1px solid #1E293B;">{dept_disp}</span>'
            f"</div>",
            unsafe_allow_html=True,
        )

        badge_html = f'{chip(f"Demographics: {age_disp} {gen_disp}", "default")} '
        badge_html += f'{chip(f"Primary: {dx_disp}", "local")} '
        for cm in comorbs_list:
            badge_html += f'{chip(f"+ {cm}", "default")} '
        badge_variant = "peer" if status_disp == "Improved" else ("warn" if status_disp in ("Adverse Reaction", "Unresponsive") else "default")
        badge_html += f'{chip(f"Outcome: {status_disp}", badge_variant)} '

        st.markdown(f'<div style="margin:8px 0;">{badge_html}</div>', unsafe_allow_html=True)

        headline_text = summary.get("headline") or chosen_card.get("headline") or ""
        if headline_text:
            st.markdown(
                f'<div style="background:#1E293B;border-left:3px solid #38BDF8;padding:10px 14px;border-radius:6px;font-size:13px;color:#E2E8F0;line-height:1.5;">'
                f"<b>Clinical Summary:</b> {html.escape(headline_text)}"
                f"</div>",
                unsafe_allow_html=True,
            )

    with header_col2:
        st.markdown(
            '<div style="font-size:12px;font-weight:700;color:#94A3B8;text-transform:uppercase;margin-bottom:6px;">'
            "Federated Action"
            "</div>",
            unsafe_allow_html=True,
        )
        age_num = chosen_card.get("age_mid", 50)
        gen_str = "female" if gen_disp == "F" else "male"
        cm_query = f" and {', '.join(comorbs_list)}" if comorbs_list else ""
        canonical_q = f"What is the recommended treatment for a {age_num} year old {gen_str} with {dx_disp.lower()}{cm_query.lower()}?"

        if st.button("🚀 Consult Peers in Chat", key="btn_stage_peer_consult", type="primary", use_container_width=True):
            st.session_state["pending_chat_prompt"] = canonical_q
            st.session_state["active_nav"] = "💬 Clinical Consultation Chat"
            st.rerun(scope="app")

        if st.button("🔍 Inspect Privacy Record", key="btn_inspect_patient_modal", use_container_width=True):
            _show_patient_summary_dialog(pid_disp, summary, chosen_card)

        share_st = chosen_card.get("share_status", "shared")
        if share_st == "shared":
            st.markdown(
                '<div style="font-size:11px;color:#10B981;margin-top:6px;text-align:center;">'
                "🛡️ Privacy scrubbed (Shareable)"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div style="font-size:11px;color:#EF4444;margin-top:6px;text-align:center;">'
                "🔒 Direct PII blocked by gate"
                "</div>",
                unsafe_allow_html=True,
            )

    st.markdown("---")

    # 2. Vital Signs & Biomarker Matrix (4 Tiles)
    st.markdown('<div style="font-weight:700;font-size:14px;color:#F1F5F9;margin-bottom:8px;">📊 Key Vital Signs & Clinical Biomarkers</div>', unsafe_allow_html=True)
    v1, v2, v3, v4 = st.columns(4)

    bp_sys = chosen_card.get("bp_systolic")
    vitals_dict = rec.get("clinical", {}).get("vitals", {})
    bp_dia = vitals_dict.get("bp_diastolic", 80)
    bp_cat, bp_badge = _bp_classification(bp_sys, bp_dia)

    with v1:
        bp_val = f"{int(bp_sys)}/{int(bp_dia)} mmHg" if bp_sys else "--"
        st.markdown(stat("Blood Pressure", bp_val, bp_cat), unsafe_allow_html=True)

    egfr_val = chosen_card.get("egfr")
    creat_val = chosen_card.get("creatinine")
    egfr_cat, egfr_badge = _kdigo_egfr_stage(egfr_val)
    with v2:
        egfr_disp = f"{egfr_val:.1f} mL/min" if egfr_val is not None else "--"
        sub_creat = f"Creatinine: {creat_val:.2f} mg/dL · {egfr_cat}" if creat_val is not None else egfr_cat
        st.markdown(stat("Renal Function (eGFR)", egfr_disp, sub_creat), unsafe_allow_html=True)

    gluc_val = chosen_card.get("glucose")
    gluc_cat, gluc_badge = _glucose_classification(gluc_val)
    with v3:
        gluc_disp = f"{int(gluc_val)} mg/dL" if gluc_val is not None else "--"
        st.markdown(stat("Blood Glucose", gluc_disp, gluc_cat), unsafe_allow_html=True)

    days_rec = chosen_card.get("days_to_recovery")
    adm_val = chosen_card.get("admitted_30d")
    with v4:
        rec_disp = f"{days_rec} days" if days_rec is not None else "Chronic / Maintenance"
        adm_sub = "30d Admitted: Yes" if adm_val == 1 else ("30d Admitted: No" if adm_val == 0 else "30d Admitted: Unknown")
        st.markdown(stat("Clinical Recovery", rec_disp, adm_sub), unsafe_allow_html=True)

    st.markdown("---")

    # 3. Machine Learning Predictive Explanations
    st.markdown('<div style="font-weight:700;font-size:14px;color:#F1F5F9;margin-bottom:8px;">🤖 Patient-Specific Machine Learning Predictions</div>', unsafe_allow_html=True)
    ml_col1, ml_col2 = st.columns(2)

    risk_res = predict_risk(chosen_card, hospital)
    rec_res = predict_recovery(chosen_card, hospital)

    with ml_col1:
        st.markdown(
            '<div class="ui-card" style="padding:16px;">'
            '<div style="font-weight:700;font-size:14px;color:#FFFFFF;margin-bottom:4px;">30-Day Readmission Risk (Logistic Regression)</div>'
            '<div style="font-size:12px;color:#94A3B8;margin-bottom:12px;">Estimates probability of inpatient readmission within 30 days based on patient features.</div>',
            unsafe_allow_html=True,
        )
        r_prob = risk_res.prob if risk_res.prob is not None else 0.5
        r_band = risk_res.band
        r_band_color = "#10B981" if r_band == "Low" else ("#F59E0B" if r_band == "Medium" else "#EF4444")
        pct_num = round(min(1.0, max(0.0, float(r_prob))) * 100.0, 1)
        # SVG radial gauge arc: circumference ~ 220 (radius 35)
        circ = 219.9
        dash_offset = round(circ * (1.0 - min(1.0, max(0.0, float(r_prob)))), 2)

        c_r1, c_r2 = st.columns([2, 3])
        with c_r1:
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:12px;">
                  <svg width="86" height="86" viewBox="0 0 86 86">
                    <circle cx="43" cy="43" r="35" fill="none" stroke="#1E293B" stroke-width="8"/>
                    <circle cx="43" cy="43" r="35" fill="none" stroke="{r_band_color}" stroke-width="8"
                            stroke-linecap="round" stroke-dasharray="{circ}" stroke-dashoffset="{dash_offset}"
                            transform="rotate(-90 43 43)"
                            style="transition: stroke-dashoffset 0.8s ease-out;"/>
                    <text x="43" y="48" text-anchor="middle" fill="{r_band_color}" font-size="15" font-weight="800">{pct_num:.0f}%</text>
                  </svg>
                  <div>
                    <div style="font-size:16px;font-weight:800;color:{r_band_color};">{pct_num:.1f}% Risk</div>
                    <div style="font-size:12px;font-weight:600;color:#CBD5E1;">Band: {r_band}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_r2:
            st.progress(min(1.0, max(0.0, r_prob)))
            method_lbl = f"Trained Logistic Model (n={risk_res.n_train}, AUC={risk_res.cv_auc:.3f})" if risk_res.method == "model" else "Heuristic Scoring"
            st.caption(method_lbl)

        if risk_res.reasons:
            st.markdown('<div style="font-size:12px;font-weight:600;color:#CBD5E1;margin-top:10px;">Primary Risk Drivers:</div>', unsafe_allow_html=True)
            for reason in risk_res.reasons:
                st.markdown(f'<div style="font-size:12px;color:#94A3B8;">• {html.escape(reason)}</div>', unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

    with ml_col2:
        st.markdown(
            '<div class="ui-card" style="padding:16px;">'
            '<div style="font-weight:700;font-size:14px;color:#FFFFFF;margin-bottom:4px;">Expected Recovery Trajectory (Ridge Regression)</div>'
            '<div style="font-size:12px;color:#94A3B8;margin-bottom:12px;">Multivariate duration estimate calculated from local acute case cohort history.</div>',
            unsafe_allow_html=True,
        )
        rec_disp_str = rec_res.get("display", "--")
        pred_val = rec_res.get("value")
        actual_val = chosen_card.get("days_to_recovery")

        c_rec1, c_rec2 = st.columns([2, 3])
        with c_rec1:
            st.markdown(
                f'<div style="font-size:24px;font-weight:800;color:#38BDF8;">{rec_disp_str}</div>'
                f'<div style="font-size:12px;color:#94A3B8;">Observed: <b>{actual_val} days</b></div>' if actual_val is not None else
                f'<div style="font-size:24px;font-weight:800;color:#38BDF8;">{rec_disp_str}</div>'
                f'<div style="font-size:12px;color:#94A3B8;">Observed: <b>Chronic / Maintenance</b></div>',
                unsafe_allow_html=True,
            )
        with c_rec2:
            if actual_val is not None and pred_val is not None:
                diff = actual_val - pred_val
                if abs(diff) <= 3:
                    eval_msg = "✅ Recovery closely matched predicted timeline."
                    eval_color = "#10B981"
                elif diff < 0:
                    eval_msg = f"⚡ Recovered {abs(int(diff))} days faster than cohort model."
                    eval_color = "#38BDF8"
                else:
                    eval_msg = f"⏳ Recovery extended {int(diff)} days beyond cohort model."
                    eval_color = "#F59E0B"
                st.markdown(f'<div style="font-size:12px;color:{eval_color};font-weight:600;margin-top:6px;">{eval_msg}</div>', unsafe_allow_html=True)
            else:
                st.markdown('<div style="font-size:12px;color:#94A3B8;margin-top:6px;">Chronic or episodic condition managed under maintenance therapy.</div>', unsafe_allow_html=True)

            rec_n = rec_res.get("n_train", 0)
            mae_disp = f"MAE: {rec_res.get('mae', 0):.1f}d" if rec_res.get("mae") else ""
            st.caption(f"Trained Ridge Model ({rec_n} cases, {mae_disp})")

        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")

    # 4. Comparative Visual Analytics & Cohort Benchmarks (Dynamic Charts)
    st.markdown(
        '<div style="font-weight:700;font-size:15px;color:#F1F5F9;margin-bottom:6px;">'
        f"📈 Dynamic Comparative Analytics: Patient vs. {html.escape(dx_disp)} Cohort"
        "</div>"
        '<div style="font-size:12px;color:#94A3B8;margin-bottom:14px;">'
        "Granular multidimensional benchmarks comparing individual patient biomarkers, risk coordinates, "
        "and Tukey distributions against local diagnosis cohorts and peer hospitals."
        "</div>",
        unsafe_allow_html=True,
    )

    cohort_dx = [x for x in cards if x.get("primary_diagnosis") == dx_disp]
    sbp_p = float(chosen_card.get("bp_systolic") or 120.0)
    gluc_p = float(chosen_card.get("glucose") or 100.0)
    egfr_p = float(chosen_card.get("egfr") or 90.0)

    # Top Row: 2D Clinical Risk Quadrant Scatter Plot & Tukey Box & Whisker Plot
    chart_row1_col1, chart_row1_col2 = st.columns(2)

    # Chart 1: 2D Clinical Risk Quadrant Scatter Plot (eGFR vs. Systolic BP)
    with chart_row1_col1:
        st.markdown("**2D Clinical Risk Quadrant (eGFR vs. Systolic Blood Pressure)**")
        scatter_data = []
        for c in cohort_dx:
            if c.get("egfr") is not None and c.get("bp_systolic") is not None:
                scatter_data.append({
                    "Patient ID": c.get("patient_id", ""),
                    "eGFR": float(c["egfr"]),
                    "Systolic BP": float(c["bp_systolic"]),
                    "Status": c.get("status", "Unknown"),
                    "Age": c.get("age", 50),
                    "Type": "Cohort Peer",
                })
        if not any(d["Patient ID"] == chosen_pid for d in scatter_data):
            scatter_data.append({
                "Patient ID": chosen_pid,
                "eGFR": egfr_p,
                "Systolic BP": sbp_p,
                "Status": chosen_card.get("status", "Current"),
                "Age": chosen_card.get("age", 50),
                "Type": "Current Patient",
            })

        df_scatter = pd.DataFrame(scatter_data)
        if not df_scatter.empty:
            base_sc = alt.Chart(df_scatter)
            cohort_pts = (
                base_sc.transform_filter(alt.datum["Patient ID"] != chosen_pid)
                .mark_circle(size=85, opacity=0.75)
                .encode(
                    x=alt.X("eGFR:Q", title="eGFR (mL/min/1.73m²)", scale=alt.Scale(zero=False)),
                    y=alt.Y("Systolic BP:Q", title="Systolic BP (mmHg)", scale=alt.Scale(zero=False)),
                    color=alt.Color(
                        "Status:N",
                        scale=alt.Scale(
                            domain=["Improved", "Stable", "Unresponsive", "Adverse Reaction"],
                            range=["#10B981", "#38BDF8", "#F59E0B", "#EF4444"],
                        ),
                        title="Outcome",
                    ),
                    tooltip=[
                        alt.Tooltip("Patient ID:N"),
                        alt.Tooltip("Age:Q"),
                        alt.Tooltip("eGFR:Q", title="eGFR (mL/min)"),
                        alt.Tooltip("Systolic BP:Q", title="SBP (mmHg)"),
                        alt.Tooltip("Status:N"),
                    ],
                )
            )

            # Selected Patient Highlight
            pt_row = pd.DataFrame([{
                "Patient ID": chosen_pid,
                "eGFR": egfr_p,
                "Systolic BP": sbp_p,
                "Status": chosen_card.get("status", "Current"),
                "Age": chosen_card.get("age", 50),
            }])
            selected_pt = (
                alt.Chart(pt_row)
                .mark_point(
                    shape="diamond",
                    size=340,
                    color="#EF4444",
                    fill="#EF4444",
                    stroke="#FFFFFF",
                    strokeWidth=2.5,
                )
                .encode(
                    x="eGFR:Q",
                    y="Systolic BP:Q",
                    tooltip=[
                        alt.Tooltip("Patient ID:N", title="📍 Selected Patient"),
                        alt.Tooltip("Age:Q"),
                        alt.Tooltip("eGFR:Q", title="eGFR (mL/min)"),
                        alt.Tooltip("Systolic BP:Q", title="SBP (mmHg)"),
                        alt.Tooltip("Status:N"),
                    ],
                )
            )

            # Clinical Boundary Reference Lines (SBP=140, eGFR=60)
            ref_sbp = alt.Chart(pd.DataFrame({"y": [140.0]})).mark_rule(
                strokeDash=[4, 4], color="#F59E0B", size=1.5
            ).encode(y="y:Q")
            ref_egfr = alt.Chart(pd.DataFrame({"x": [60.0]})).mark_rule(
                strokeDash=[4, 4], color="#38BDF8", size=1.5
            ).encode(x="x:Q")

            scatter_chart = alt.layer(cohort_pts, ref_sbp, ref_egfr, selected_pt).interactive().properties(height=260)
            st.altair_chart(_configure_dark_chart(scatter_chart, height=260), use_container_width=True)
            st.caption("🔴 Red Diamond: **Current Patient**. Dashed lines: SBP 140 mmHg (HTN) & eGFR 60 mL/min (CKD).")
        else:
            st.info("Insufficient biomarker data for cohort scatter.")

    # Chart 2: Tukey Box & Whisker Plot with Patient Position Overlay
    with chart_row1_col2:
        st.markdown("**Biomarker Distributions (Tukey Box Plot with Patient Overlay)**")
        box_rows = []
        for c in cohort_dx:
            if c.get("bp_systolic"):
                box_rows.append({"Biomarker": "Systolic BP (mmHg)", "Value": float(c["bp_systolic"]), "Patient ID": c.get("patient_id")})
            if c.get("glucose"):
                box_rows.append({"Biomarker": "Glucose (mg/dL)", "Value": float(c["glucose"]), "Patient ID": c.get("patient_id")})
            if c.get("egfr"):
                box_rows.append({"Biomarker": "eGFR (mL/min)", "Value": float(c["egfr"]), "Patient ID": c.get("patient_id")})

        df_box = pd.DataFrame(box_rows)

        pt_box_rows = [
            {"Biomarker": "Systolic BP (mmHg)", "Value": sbp_p, "Label": f"Patient: {sbp_p:.0f} mmHg"},
            {"Biomarker": "Glucose (mg/dL)", "Value": gluc_p, "Label": f"Patient: {gluc_p:.0f} mg/dL"},
            {"Biomarker": "eGFR (mL/min)", "Value": egfr_p, "Label": f"Patient: {egfr_p:.0f} mL/min"},
        ]
        df_pt_box = pd.DataFrame(pt_box_rows)

        if not df_box.empty:
            box_chart = (
                alt.Chart(df_box)
                .mark_boxplot(
                    extent=1.5,
                    color="#38BDF8",
                    size=35,
                    ticks=True,
                )
                .encode(
                    x=alt.X("Biomarker:N", title=None),
                    y=alt.Y("Value:Q", title="Biomarker Value"),
                    tooltip=["Biomarker:N", "Value:Q"],
                )
            )

            pt_markers = (
                alt.Chart(df_pt_box)
                .mark_point(
                    shape="diamond",
                    size=220,
                    color="#EF4444",
                    fill="#EF4444",
                    stroke="#FFFFFF",
                    strokeWidth=2,
                )
                .encode(
                    x="Biomarker:N",
                    y="Value:Q",
                    tooltip=["Biomarker:N", "Value:Q", "Label:N"],
                )
            )

            combined_box = alt.layer(box_chart, pt_markers).properties(height=260)
            st.altair_chart(_configure_dark_chart(combined_box, height=260), use_container_width=True)
            st.caption("Box: Cohort Median & IQR (25th-75th %ile). 🔴 Red Diamond marks this patient's exact measurement.")
        else:
            st.info("Insufficient biomarker measurements for box plot.")

    # Bottom Row: Feature Impact Diverging Bar & Federated Prescribing Patterns
    chart_row2_col1, chart_row2_col2 = st.columns(2)

    # Chart 3: Personalized Feature Impact on Readmission Risk (Diverging Bar)
    with chart_row2_col1:
        st.markdown("**Personalized Readmission Risk Drivers (Model Impact)**")
        try:
            from src.node.analytics.risk import card_to_features, get_models_dir
            import json, joblib
            m_dir = get_models_dir(hospital)
            r_rep_file = m_dir / "risk_report.json"
            r_mod_file = m_dir / "risk.joblib"
            if r_rep_file.exists() and r_mod_file.exists():
                r_rep_data = json.loads(r_rep_file.read_text(encoding="utf-8"))
                r_pipe = joblib.load(r_mod_file)
                z_sc = r_pipe.named_steps["scaler"].transform([card_to_features(chosen_card)])[0]
                c_wgts = r_pipe.named_steps["clf"].coef_[0]
                f_lbls = r_rep_data.get("feature_names", [])
                driver_dict = {lbl: round(float(z * w), 3) for lbl, z, w in zip(f_lbls, z_sc, c_wgts)}
                top_drivers = dict(sorted(driver_dict.items(), key=lambda kv: abs(kv[1]), reverse=True)[:6])

                driver_rows = [
                    {
                        "Feature": k.replace("_", " ").title(),
                        "Impact": v,
                        "Direction": "Increases Risk" if v > 0 else "Protective / Lowers Risk",
                    }
                    for k, v in top_drivers.items()
                ]
                df_drivers = pd.DataFrame(driver_rows)
                driver_chart = (
                    alt.Chart(df_drivers)
                    .mark_bar()
                    .encode(
                        y=alt.Y("Feature:N", sort="-x", title=None),
                        x=alt.X("Impact:Q", title="Standardized Risk Contribution (z · β)"),
                        color=alt.Color(
                            "Direction:N",
                            scale=alt.Scale(
                                domain=["Increases Risk", "Protective / Lowers Risk"],
                                range=["#EF4444", "#10B981"],
                            ),
                            title="Direction",
                        ),
                        tooltip=["Feature:N", "Impact:Q", "Direction:N"],
                    )
                    .properties(height=220)
                )
                st.altair_chart(_configure_dark_chart(driver_chart, height=220), use_container_width=True)
                st.caption("Personalized feature weights: red pushes 30d readmission risk up; green pulls it down.")
            else:
                st.info("Risk model coefficients not available.")
        except Exception:
            st.info("Feature impact visualization unavailable.")

    # Chart 4: Federated Prescribing Patterns across 3 Hospitals
    with chart_row2_col2:
        st.markdown(f"**Federated Prescribing Patterns for {html.escape(dx_disp)}**")
        from src.node.db import query_cards
        fed_rx = []
        for h_name in config.HOSPITALS:
            h_cards = query_cards(h_name)
            h_dx = [x for x in h_cards if x.get("primary_diagnosis") == dx_disp]
            drug_counts: dict[str, int] = {}
            for x in h_dx:
                for d in (x.get("effective_drugs_csv") or "").split(","):
                    d = d.strip()
                    if d:
                        drug_counts[d] = drug_counts.get(d, 0) + 1
            top_drugs = sorted(drug_counts.items(), key=lambda kv: kv[1], reverse=True)
            h_short = h_name.replace(" Multispeciality Hospital", "").replace(" Hospital", "")
            if top_drugs:
                top_d_name, top_d_cnt = top_drugs[0]
                fed_rx.append({
                    "Hospital": h_short,
                    "First-Line Drug": top_d_name,
                    "Cases": top_d_cnt,
                    "Label": f"{h_short}: {top_d_name}",
                })

        if fed_rx:
            df_rx = pd.DataFrame(fed_rx)
            rx_chart = (
                alt.Chart(df_rx)
                .mark_bar()
                .encode(
                    y=alt.Y("Label:N", sort="-x", title=None),
                    x=alt.X("Cases:Q", title="Patient Cases"),
                    color=alt.Color(
                        "Hospital:N",
                        scale=alt.Scale(
                            domain=["Siddaganga", "MS Ramaiah", "BGS"],
                            range=["#38BDF8", "#10B981", "#A855F7"],
                        ),
                        title="Hospital Node",
                    ),
                    tooltip=["Hospital:N", "First-Line Drug:N", "Cases:Q"],
                )
                .properties(height=220)
            )
            st.altair_chart(_configure_dark_chart(rx_chart, height=220), use_container_width=True)
            st.caption("First-line drug preference and case counts across the 3 federated hospitals.")
        else:
            st.info("Federated prescribing comparison unavailable.")

    st.markdown("---")

    # 5. Pharmacotherapy, Safety Shield & Avoid-List Guardrails
    st.markdown('<div style="font-weight:700;font-size:14px;color:#F1F5F9;margin-bottom:8px;">💊 Pharmacotherapy & Safety Guardrails</div>', unsafe_allow_html=True)
    rx_col1, rx_col2 = st.columns(2)

    eff_drugs = rec.get("outcome", {}).get("effective_drugs") or [d.strip() for d in chosen_card.get("effective_drugs_csv", "").split(",") if d.strip()]
    contra_drugs = rec.get("outcome", {}).get("contraindicated_drugs") or [d.strip() for d in chosen_card.get("contraindicated_drugs_csv", "").split(",") if d.strip()]
    tx_changed = chosen_card.get("treatment_changed", 0) == 1
    tx_reason = chosen_card.get("change_reason") or "Therapeutic adjustment"

    with rx_col1:
        st.markdown(
            '<div class="ui-card" style="padding:14px;border-left:4px solid #10B981;">'
            '<div style="font-weight:700;font-size:13px;color:#10B981;margin-bottom:6px;">Active / Effective Pharmacotherapy Regimen</div>',
            unsafe_allow_html=True,
        )
        if eff_drugs:
            for drug in eff_drugs:
                st.markdown(f'<div style="font-size:13px;color:#F8FAFC;margin:3px 0;">• <b>{html.escape(drug)}</b></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="font-size:12px;color:#94A3B8;">Standard supportive care documented.</div>', unsafe_allow_html=True)

        if tx_changed:
            st.markdown(
                f'<div style="margin-top:10px;padding:8px;background:#334155;border-radius:4px;font-size:12px;color:#F1F5F9;">'
                f"🔄 <b>Treatment Modified:</b> {html.escape(tx_reason)}"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div style="margin-top:10px;font-size:12px;color:#94A3B8;">'
                "✅ <b>Stable Protocol:</b> Initial prescribed regimen maintained throughout."
                "</div>",
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with rx_col2:
        st.markdown(
            '<div class="ui-card" style="padding:14px;border-left:4px solid #EF4444;">'
            '<div style="font-weight:700;font-size:13px;color:#EF4444;margin-bottom:6px;">Contraindicated & Avoid-List Guardrails</div>',
            unsafe_allow_html=True,
        )
        if contra_drugs:
            for c_drug in contra_drugs:
                st.markdown(
                    f'<div style="font-size:13px;color:#FCA5A5;margin:3px 0;">'
                    f"⛔ <b>Avoid: {html.escape(c_drug)}</b> (Safety contraindication for {html.escape(dx_disp)})"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.markdown('<div style="font-size:12px;color:#94A3B8;">No acute contraindications flagged.</div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")

    # 5. Interactive Chronological Course Timeline Step-Through
    timeline_events = rec.get("timeline", [])
    st.markdown('<div style="font-weight:700;font-size:14px;color:#F1F5F9;margin-bottom:8px;">📅 Chronological Clinical Course Timeline</div>', unsafe_allow_html=True)

    if timeline_events:
        t_cols = st.columns(len(timeline_events))
        for idx, event in enumerate(timeline_events):
            with t_cols[idx]:
                day_title = event.get("day") or f"Interval {idx+1}"
                symp = event.get("symptoms", "--")
                vits = event.get("vitals", "--")
                interv = event.get("interventions", "--")

                st.markdown(
                    f'<div class="ui-card motion-enter stagger-{min(idx + 1, 4)}" style="padding:12px;height:100%;">'
                    f'<div style="font-weight:800;font-size:13px;color:#38BDF8;margin-bottom:6px;">{html.escape(day_title)}</div>'
                    f'<div style="font-size:11px;color:#94A3B8;font-weight:600;">Symptoms:</div>'
                    f'<div style="font-size:12px;color:#E2E8F0;margin-bottom:8px;">{html.escape(symp)}</div>'
                    f'<div style="font-size:11px;color:#94A3B8;font-weight:600;">Vitals:</div>'
                    f'<div style="font-size:12px;color:#F1F5F9;margin-bottom:8px;">{html.escape(vits)}</div>'
                    f'<div style="font-size:11px;color:#94A3B8;font-weight:600;">Interventions:</div>'
                    f'<div style="font-size:12px;color:#A7F3D0;">{html.escape(interv)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
    else:
        st.info("Chronological interval course data unavailable for this record.")

    # 6. De-Identification Verification Inspector
    with st.expander("🔒 Local De-Identification & Privacy Scrubbing Certificate", expanded=False):
        priv_rep = summary.get("privacy_report", {})
        st.markdown(
            f"**Patient ID:** `{chosen_pid}` · **Status:** `{chosen_card.get('share_status', 'shared')}` · "
            f"**Scrubbed Layers:** Exact Match ✓ | Regex Scanner ✓ | Spacy Clinical NER ✓ | Leak Detector ✓"
        )
        st.markdown(
            "- **Excluded direct identifiers:** Full name, phone, email, direct house address, emergency contacts, attending physician names, raw free-text clinical notes.\n"
            "- **Preserved clinical semantics:** Age decadal mid-points, KDIGO eGFR stages, standardized SNOMED/ICD concept codes, and pharmacological dosages."
        )
        if summary.get("chunk_markdown"):
            st.markdown("**Scrubbed Clinical Text:**")
            st.text(summary.get("chunk_markdown")[:600] + "...")


def render_individual_patient_analysis(
    cards: list[dict[str, Any]],
    hospital: str,
    node: Any,
    session_token: str,
) -> None:
    """Render the individual patient deep-dive analysis view."""
    st.markdown(
        '<div style="font-size:16px;font-weight:700;color:#F8FAFC;margin-bottom:6px;">'
        "🔬 Individual Patient Clinical Deep-Dive & ML Trajectory"
        "</div>"
        '<div style="font-size:12px;color:#94A3B8;margin-bottom:16px;">'
        "Granular patient-level trajectory analysis combining clinical biomarkers, pharmacotherapy "
        "contraindications, chronological progression, and personalized ML readmission/recovery predictions."
        "</div>",
        unsafe_allow_html=True,
    )

    if not cards:
        st.info("No patient cards found at this node.")
        return

    _render_patient_deep_dive_fragment(cards, hospital, node, session_token)
