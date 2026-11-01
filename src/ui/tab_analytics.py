from typing import Any
import numpy as np
import pandas as pd
import streamlit as st
import config
from src.node.node import get_node
from src.ui.components import card, chip, empty_state, stat


def render_tab_analytics(hospital: str) -> None:
    """Render Tab 4: Hospital Analytics covering effectiveness, outbreak alerts, and local models."""
    st.markdown(
        '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Hospital Analytics</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:12px;">'
        f"Aggregated local metrics for {hospital}. Data never leaves this node.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to access hospital analytics.")
        return

    node = get_node(hospital)

    cards = node.card_rows(session_token=token)
    if not cards:
        st.markdown(
            empty_state("📊", "No data yet", "Add cases in Tab 2 to populate hospital analytics"),
            unsafe_allow_html=True,
        )
        return

    analytics_data = node.analytics(session_token=token)

    # Precalculate metrics used across multiple sub-tabs
    rec_days = [c["days_to_recovery"] for c in cards if c.get("days_to_recovery") is not None]

    # Sub-section navigation
    sub_tabs = ["Overview", "Treatment effectiveness", "Trends & alerts", "Prediction models"]
    selected_sub = st.radio("Analytics View", sub_tabs, horizontal=True)

    # 1. Overview
    if selected_sub == "Overview":
        total_n = len(cards)
        improved_n = sum(1 for c in cards if c.get("status") == "Improved")
        pct_improved = (improved_n / total_n * 100.0) if total_n > 0 else 0.0

        avg_rec = round(float(np.mean(rec_days)), 1) if rec_days else "--"

        admit_n = sum(1 for c in cards if c.get("admitted_30d") == 1)
        pct_admit = (admit_n / total_n * 100.0) if total_n > 0 else 0.0

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(stat("Total Cases", total_n), unsafe_allow_html=True)
        with c2:
            st.markdown(stat("Recovery Rate", f"{pct_improved:.1f}%", f"{improved_n} improved"), unsafe_allow_html=True)
        with c3:
            st.markdown(stat("Avg Days to Recovery", f"{avg_rec} days" if avg_rec != "--" else "--"), unsafe_allow_html=True)
        with c4:
            st.markdown(stat("30d Readmission Rate", f"{pct_admit:.1f}%", f"{admit_n} admitted"), unsafe_allow_html=True)

        st.markdown("---")
        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            st.markdown("**Cases by Clinical Status**")
            status_counts = {}
            for opt in config.STATUS_OPTIONS:
                status_counts[opt] = sum(1 for c in cards if c.get("status") == opt)
            st.bar_chart(pd.DataFrame(status_counts.items(), columns=["Status", "Cases"]).set_index("Status"))

        with chart_col2:
            st.markdown("**Cases by Department**")
            dept_counts = {}
            for d in config.DEPARTMENTS:
                dept_counts[d] = sum(1 for c in cards if c.get("department") == d)
            st.bar_chart(pd.DataFrame(dept_counts.items(), columns=["Department", "Cases"]).set_index("Department"))

    # 2. Treatment effectiveness
    elif selected_sub == "Treatment effectiveness":
        eff_raw = analytics_data.get("effectiveness", [])
        if not eff_raw:
            st.info("No treatment records identified yet.")
            return

        # Handle either list of dicts (from backend) or dict of lists
        eff_by_diag: dict[str, list[dict[str, Any]]] = {}
        if isinstance(eff_raw, list):
            for item in eff_raw:
                d_name = item.get("diagnosis", "General")
                eff_by_diag.setdefault(d_name, []).append(item)
        elif isinstance(eff_raw, dict):
            eff_by_diag = eff_raw

        diag_options = sorted(list(eff_by_diag.keys()))
        if not diag_options:
            st.info("No treatment records grouped by diagnosis.")
            return

        chosen_diag = st.selectbox("Select Diagnosis", diag_options)

        treatments = eff_by_diag.get(chosen_diag, [])
        if not treatments:
            st.info(f"No treatment data recorded for {chosen_diag}.")
        else:
            table_rows = []
            plot_data = {}
            for t in treatments:
                is_low_sample = t.get("sample_size", 0) < config.LOW_SAMPLE_N
                ci_str = f"{int(t.get('ci_lower', 0)*100)}% - {int(t.get('ci_upper', 0)*100)}%"
                table_rows.append({
                    "Treatment": t.get("treatment"),
                    "Sample (n)": t.get("sample_size"),
                    "Recovery Rate": f"{int(t.get('recovery_rate', 0)*100)}%",
                    "Wilson 95% CI": ci_str,
                    "Avg Recovery (days)": t.get("avg_days_to_recovery") or "--",
                    "Treatment Changed": t.get("treatment_changed_count", 0),
                    "Low Sample Alert": "⚠️ < 5 cases" if is_low_sample else "Adequate",
                })
                plot_data[t.get("treatment")] = t.get("recovery_rate", 0)

            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

            if plot_data:
                st.markdown(f"**Comparative Recovery Rate: {chosen_diag}**")
                df_plot = pd.DataFrame(plot_data.items(), columns=["Treatment", "Recovery Rate"]).set_index("Treatment")
                st.bar_chart(df_plot, use_container_width=True)
                st.caption("⚠️ Statistics reflect local clinical observations only.")

    # 3. Trends & alerts
    elif selected_sub == "Trends & alerts":
        weekly = analytics_data.get("weekly_counts", {})
        alerts = analytics_data.get("alerts", [])

        # Outbreak alerts strip
        if alerts:
            for al in alerts:
                st.markdown(
                    f'<div class="ui-banner" style="background:#450A0A !important;border-left:4px solid #DC2626 !important;color:#FCA5A5 !important;">'
                    f"🚨 <b>Alert:</b> Cases of <b>{al.get('diagnosis')}</b> rose to <b>{al.get('count')}</b> in week <b>{al.get('week')}</b> "
                    f"(Historical baseline mean: {al.get('baseline_mean', 0.0):.1f}, > 2.0σ spike)"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.success("✅ No statistical outbreak anomalies or case surges detected.")

        # Build chronological weekly series per diagnosis
        diag_weekly: dict[str, dict[str, int]] = {}
        for c in cards:
            d = str(c.get("primary_diagnosis", "General")).strip()
            w = str(c.get("visit_week", "")).strip()
            if d and w:
                if d not in diag_weekly:
                    diag_weekly[d] = {}
                diag_weekly[d][w] = diag_weekly[d].get(w, 0) + 1

        all_diagnoses = sorted(list(diag_weekly.keys()))
        options = ["All Diagnoses"] + all_diagnoses

        chosen_trend_diag = st.selectbox("Select Diagnosis for Weekly Trends", options)

        if chosen_trend_diag == "All Diagnoses":
            trend_series = weekly if isinstance(weekly, dict) else {}
        else:
            trend_series = diag_weekly.get(chosen_trend_diag, {})

        if trend_series:
            df_trend = pd.DataFrame(
                sorted(trend_series.items()),
                columns=["Week", "Case Count"],
            ).set_index("Week")
            st.markdown(f"**Weekly Incidence: {chosen_trend_diag}**")
            st.line_chart(df_trend, use_container_width=True)
        else:
            st.info("No chronological trend series data available for the selected view.")

    # 4. Prediction models
    elif selected_sub == "Prediction models":
        risk_rep = analytics_data.get("risk_report") or {}
        rec_rep = analytics_data.get("recovery_report") or {}

        st.caption("Plain Note: Estimates come from this hospital's own past cases only and never leave it.")

        if st.button("🔄 Retrain Now", key="btn_retrain_models"):
            with st.spinner("Retraining local admission risk and recovery regression models..."):
                node.retrain(session_token=token)
            st.toast("Retraining complete.")
            st.rerun()

        m_col1, m_col2 = st.columns(2)

        # Risk Model Card
        with m_col1:
            risk_status = risk_rep.get("status", "not_enough_data")
            st.markdown(f"**Admission Risk Model (Logistic Regression)**")
            if risk_status == "trained":
                st.markdown(chip("Trained ✓", "peer"), unsafe_allow_html=True)
                st.write(f"Sample Size (n): {risk_rep.get('train_n')}")
                st.write(f"Cross-Validation AUC: {risk_rep.get('cv_auc', 0.0):.3f}")
                st.caption(f"Trained at: {risk_rep.get('trained_at', '--')}")

                # Feature contributions bar chart
                coefs = risk_rep.get("coefficients", {})
                if coefs:
                    st.markdown("**Feature Contributions (Standardized Weights)**")
                    df_c = pd.DataFrame(coefs.items(), columns=["Feature", "Weight"]).set_index("Feature")
                    st.bar_chart(df_c, use_container_width=True)
            elif risk_status == "insufficient_auc":
                st.markdown(chip("Trained but not reliable (AUC < 0.60)", "warn"), unsafe_allow_html=True)
                st.caption("Rule-based heuristic indicator active.")
            else:
                st.markdown(chip(f"Not enough labeled cases ({len(cards)} of 50 needed, with ≥10 per class)", "warn"), unsafe_allow_html=True)
                st.caption("Rule-based heuristic indicator active.")

        # Recovery Model Card
        with m_col2:
            rec_status = rec_rep.get("status", "not_enough_data")
            st.markdown(f"**Expected Recovery Model (Ridge Regression)**")
            if rec_status == "trained":
                st.markdown(chip("Trained ✓", "peer"), unsafe_allow_html=True)
                st.write(f"Sample Size (n): {rec_rep.get('train_n')}")
                st.write(f"Mean Absolute Error (MAE): {rec_rep.get('mae', 0.0):.1f} days")
                st.caption(f"Trained at: {rec_rep.get('trained_at', '--')}")

                r_coefs = rec_rep.get("coefficients", {})
                if r_coefs:
                    st.markdown("**Feature Coefficients**")
                    df_rc = pd.DataFrame(r_coefs.items(), columns=["Feature", "Weight"]).set_index("Feature")
                    st.bar_chart(df_rc, use_container_width=True)
            else:
                st.markdown(chip(f"Not enough completed cases ({len(rec_days)} of 30 needed)", "warn"), unsafe_allow_html=True)
                st.caption("Cohort median fallback active.")
