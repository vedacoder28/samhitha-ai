from typing import Any, Optional
import json
import joblib
import numpy as np
import pandas as pd
import altair as alt
import streamlit as st
import streamlit.components.v1 as components
import config
from src.node.node import get_node
from src.ui.components import card, chip, empty_state, stat
from src.ui.patient_analytics import render_individual_patient_analysis


def _configure_dark_chart(chart: Any, height: int = 280) -> Any:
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


@st.fragment
def _render_overview_fragment(cards: list[dict[str, Any]]) -> None:
    """Render Overview KPIs and interactive cross-filtered charts in a fast partial fragment."""
    sel_depts = st.pills(
        "Filter by Department (Multi-Select)",
        config.DEPARTMENTS,
        selection_mode="multi",
        key="overview_dept_pills",
        help="Click departments to filter metrics and charts dynamically without reloading the page.",
    )
    active_cards = [c for c in cards if c.get("department") in sel_depts] if sel_depts else cards
    active_depts = sel_depts if sel_depts else config.DEPARTMENTS
    rec_days = [c["days_to_recovery"] for c in active_cards if c.get("days_to_recovery") is not None]

    total_n = len(active_cards)
    improved_n = sum(1 for c in active_cards if c.get("status") == "Improved")
    pct_improved = (improved_n / total_n * 100.0) if total_n > 0 else 0.0
    avg_rec_val = float(np.mean(rec_days)) if rec_days else None
    admit_n = sum(1 for c in active_cards if c.get("admitted_30d") == 1)
    pct_admit = (admit_n / total_n * 100.0) if total_n > 0 else 0.0

    avg_rec_target = round(avg_rec_val, 1) if avg_rec_val is not None else 0.0
    avg_rec_has = "true" if avg_rec_val is not None else "false"
    components.html(
        f"""
        <!DOCTYPE html>
        <html><head><style>
          body {{ margin:0; padding:0; background:transparent; font-family:'Inter',system-ui,sans-serif; }}
          .kpi-grid {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; }}
          .kpi-card {{
            background:#181E2C; border:1px solid #2B354C; border-radius:12px; padding:14px 16px;
            box-shadow:0 4px 16px rgba(0,0,0,0.22); transition:transform .2s ease, border-color .2s ease;
          }}
          .kpi-card:hover {{ transform:translateY(-2px); border-color:#38BDF8; }}
          .kpi-lbl {{ font-size:11px; font-weight:600; color:#94A3B8; text-transform:uppercase; letter-spacing:0.04em; }}
          .kpi-val {{ font-size:26px; font-weight:800; color:#F8FAFC; margin-top:4px; }}
          .kpi-sub {{ font-size:11px; color:#64748B; margin-top:2px; }}
          @media (max-width:720px) {{ .kpi-grid {{ grid-template-columns:repeat(2, 1fr); }} }}
        </style></head><body>
          <div class="kpi-grid">
            <div class="kpi-card">
              <div class="kpi-lbl">Total Cases</div>
              <div class="kpi-val" id="k_tot" style="color:#38BDF8;">0</div>
              <div class="kpi-sub">Active node cohort</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">Recovery Rate</div>
              <div class="kpi-val" id="k_rec" style="color:#10B981;">0.0%</div>
              <div class="kpi-sub">{improved_n} improved cases</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">Avg Days to Recovery</div>
              <div class="kpi-val" id="k_days" style="color:#A78BFA;">--</div>
              <div class="kpi-sub">Completed timelines</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">30d Readmission Rate</div>
              <div class="kpi-val" id="k_adm" style="color:#F59E0B;">0.0%</div>
              <div class="kpi-sub">{admit_n} admitted</div>
            </div>
          </div>
          <script>
            function animateVal(id, target, decimals, suffix, enabled=true) {{
              const el = document.getElementById(id);
              if (!enabled) {{ el.textContent = '--'; return; }}
              const start = performance.now();
              const dur = 680;
              function step(now) {{
                const t = Math.min(1, (now - start) / dur);
                const ease = 1 - Math.pow(1 - t, 3);
                const val = target * ease;
                el.textContent = (decimals > 0 ? val.toFixed(decimals) : Math.round(val)) + suffix;
                if (t < 1) requestAnimationFrame(step);
              }}
              requestAnimationFrame(step);
            }}
            animateVal('k_tot', {total_n}, 0, '');
            animateVal('k_rec', {pct_improved:.1f}, 1, '%');
            animateVal('k_days', {avg_rec_target}, 1, ' days', {avg_rec_has});
            animateVal('k_adm', {pct_admit:.1f}, 1, '%');
          </script>
        </body></html>
        """,
        height=105,
        scrolling=False,
    )

    st.markdown("---")

    # Visual Analytics: Interactive Linked 100% Stacked Outcome Distribution by Department
    st.markdown("**Departmental Clinical Outcome Distribution (Click a bar or legend to highlight across charts)**")
    dept_status_data = []
    for d in active_depts:
        d_cards = [c for c in active_cards if c.get("department") == d]
        d_tot = len(d_cards)
        for st_opt in config.STATUS_OPTIONS:
            cnt = sum(1 for c in d_cards if c.get("status") == st_opt)
            pct = (cnt / d_tot * 100.0) if d_tot > 0 else 0.0
            dept_status_data.append({
                "Department": d,
                "Status": st_opt,
                "Cases": cnt,
                "Percentage": round(pct, 1),
            })
    df_dept_status = pd.DataFrame(dept_status_data)

    dept_pick = alt.selection_point(fields=["Department"], empty=True)
    chart_stacked = (
        alt.Chart(df_dept_status)
        .mark_bar()
        .encode(
            y=alt.Y("Department:N", sort=active_depts, title="Department"),
            x=alt.X("Cases:Q", stack="normalize", axis=alt.Axis(format="%"), title="Proportion of Cases (%)"),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(
                    domain=["Improved", "Stable", "Unresponsive", "Adverse Reaction"],
                    range=["#10B981", "#38BDF8", "#F59E0B", "#EF4444"],
                ),
                title="Clinical Outcome",
            ),
            opacity=alt.condition(dept_pick, alt.value(1.0), alt.value(0.35)),
            tooltip=[
                alt.Tooltip("Department:N"),
                alt.Tooltip("Status:N"),
                alt.Tooltip("Cases:Q", title="Patient Cases"),
                alt.Tooltip("Percentage:Q", title="Rate (%)"),
            ],
        )
        .add_params(dept_pick)
        .properties(height=max(160, len(active_depts) * 44))
    )
    st.altair_chart(_configure_dark_chart(chart_stacked, height=max(160, len(active_depts) * 44)), use_container_width=True)

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("**Cases by Clinical Status**")
        status_counts = {}
        for opt in config.STATUS_OPTIONS:
            status_counts[opt] = sum(1 for c in active_cards if c.get("status") == opt)
        st.bar_chart(pd.DataFrame(status_counts.items(), columns=["Status", "Cases"]).set_index("Status"))

    with chart_col2:
        st.markdown("**Cases by Department**")
        dept_counts = {}
        for d in active_depts:
            dept_counts[d] = sum(1 for c in active_cards if c.get("department") == d)
        st.bar_chart(pd.DataFrame(dept_counts.items(), columns=["Department", "Cases"]).set_index("Department"))

    # Interactive Scatter Plot: Age vs. Days to Recovery (Zoom + Pan + Hover)
    rec_cards = [c for c in active_cards if c.get("days_to_recovery") is not None and c.get("age")]
    if rec_cards:
        st.markdown("**Demographics vs. Recovery Velocity (Scroll to Zoom · Drag to Pan)**")
        df_age_rec = pd.DataFrame([
            {
                "Age": c.get("age", 50),
                "Days to Recovery": c.get("days_to_recovery"),
                "Department": c.get("department", "General"),
                "Diagnosis": c.get("primary_diagnosis", "General"),
                "Status": c.get("status", "Unknown"),
                "Patient ID": c.get("patient_id", ""),
            }
            for c in rec_cards
        ])
        legend_sel = alt.selection_point(fields=["Department"], bind="legend")
        scatter_age_rec = (
            alt.Chart(df_age_rec)
            .mark_circle(size=75)
            .encode(
                x=alt.X("Age:Q", title="Patient Age (years)", scale=alt.Scale(zero=False)),
                y=alt.Y("Days to Recovery:Q", title="Days to Recovery (days)", scale=alt.Scale(zero=False)),
                color=alt.Color(
                    "Department:N",
                    scale=alt.Scale(
                        domain=config.DEPARTMENTS,
                        range=["#38BDF8", "#10B981", "#F59E0B", "#A855F7", "#EC4899"],
                    ),
                    title="Department (Click Legend)",
                ),
                opacity=alt.condition(legend_sel, alt.value(0.85), alt.value(0.12)),
                tooltip=[
                    alt.Tooltip("Patient ID:N"),
                    alt.Tooltip("Diagnosis:N"),
                    alt.Tooltip("Age:Q", title="Age"),
                    alt.Tooltip("Days to Recovery:Q", title="Recovery (days)"),
                    alt.Tooltip("Status:N"),
                ],
            )
            .add_params(legend_sel)
            .interactive()
            .properties(height=270)
        )
        st.altair_chart(_configure_dark_chart(scatter_age_rec, height=270), use_container_width=True)


@st.cache_data(ttl=60, show_spinner=False)
def _cached_analytics_bundle(hospital: str, token: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Cache hospital cards & aggregated analytics briefly for instant sub-tab switching."""
    node = get_node(hospital)
    return node.card_rows(session_token=token), node.analytics(session_token=token)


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

    cards, analytics_data = _cached_analytics_bundle(hospital, token)
    if not cards:
        st.markdown(
            empty_state("📊", "No data yet", "Add cases in Tab 2 to populate hospital analytics"),
            unsafe_allow_html=True,
        )
        return

    # Precalculate metrics used across multiple sub-tabs
    rec_days = [c["days_to_recovery"] for c in cards if c.get("days_to_recovery") is not None]

    # Sub-section navigation using modern segmented control
    sub_tabs = [
        "Overview",
        "Individual patient analysis",
        "Treatment effectiveness",
        "Trends & alerts",
        "Prediction models",
    ]
    selected_sub = st.segmented_control(
        "Analytics View",
        sub_tabs,
        default="Overview",
        key="tab4_sub_nav",
        label_visibility="collapsed",
    ) or "Overview"

    # =========================================================================
    # 1. Overview
    # =========================================================================
    if selected_sub == "Overview":
        _render_overview_fragment(cards)

    # =========================================================================
    # 2. Individual patient analysis
    # =========================================================================
    elif selected_sub == "Individual patient analysis":
        render_individual_patient_analysis(cards, hospital, node, token)

    # =========================================================================
    # 3. Treatment effectiveness
    # =========================================================================
    elif selected_sub == "Treatment effectiveness":
        eff_raw = analytics_data.get("effectiveness", [])
        if not eff_raw:
            st.info("No treatment records identified yet.")
            return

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
            forest_rows = []
            tradeoff_rows = []

            for t in treatments:
                drug_name = t.get("drug") or t.get("treatment") or "Standard Care"
                n_cases = t.get("cases") if t.get("cases") is not None else t.get("sample_size", 0)
                rate_val = t.get("rate_pct") if t.get("rate_pct") is not None else (t.get("recovery_rate", 0) * 100.0)
                ci_low = t.get("ci_low_pct") if t.get("ci_low_pct") is not None else (t.get("ci_lower", 0) * 100.0)
                ci_high = t.get("ci_high_pct") if t.get("ci_high_pct") is not None else (t.get("ci_upper", 0) * 100.0)
                mean_d = t.get("mean_days") or t.get("avg_days_to_recovery") or "--"
                changed = t.get("changed_count") if t.get("changed_count") is not None else t.get("treatment_changed_count", 0)
                is_low_sample = t.get("low_sample", False) or (n_cases < config.LOW_SAMPLE_N)
                ci_str = f"{int(ci_low)}% - {int(ci_high)}%"
                switch_rate = round((changed / n_cases * 100.0), 1) if n_cases > 0 else 0.0

                table_rows.append({
                    "Treatment": drug_name,
                    "Sample (n)": n_cases,
                    "Recovery Rate": f"{int(rate_val)}%",
                    "Wilson 95% CI": ci_str,
                    "Avg Recovery (days)": f"{mean_d} d" if mean_d != "--" else "--",
                    "Treatment Changed": changed,
                    "Low Sample Alert": "⚠️ < 5 cases" if is_low_sample else "Adequate",
                })

                forest_rows.append({
                    "Treatment": drug_name,
                    "Rate": round(float(rate_val), 1),
                    "CI_Low": max(0.0, round(float(ci_low), 1)),
                    "CI_High": min(100.0, round(float(ci_high), 1)),
                    "Cases": n_cases,
                    "SampleAdequacy": "Low Sample (n < 5)" if is_low_sample else "Adequate (n ≥ 5)",
                })

                tradeoff_rows.append({
                    "Treatment": drug_name,
                    "RecoveryRate": round(float(rate_val), 1),
                    "SwitchRate": switch_rate,
                    "Cases": n_cases,
                    "AvgDays": float(mean_d) if isinstance(mean_d, (int, float)) else 10.0,
                })

            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

            # Forest Plot (Clinical Trial Evidence with 95% Wilson CI Error Whiskers)
            if forest_rows:
                st.markdown(f"**Clinical Trial Forest Plot: Treatment Efficacy & Wilson 95% CI ({chosen_diag})**")
                df_forest = pd.DataFrame(forest_rows)
                chart_height = max(180, len(df_forest) * 45)

                base = alt.Chart(df_forest)
                error_bars = base.mark_rule(size=3, color="#94A3B8").encode(
                    y=alt.Y("Treatment:N", sort="-x", title="Regimen"),
                    x=alt.X("CI_Low:Q", scale=alt.Scale(domain=[0, 100]), title="Recovery Rate (%) [Wilson 95% CI]"),
                    x2="CI_High:Q",
                    tooltip=[
                        alt.Tooltip("Treatment:N"),
                        alt.Tooltip("Rate:Q", title="Recovery Rate (%)"),
                        alt.Tooltip("CI_Low:Q", title="95% CI Lower (%)"),
                        alt.Tooltip("CI_High:Q", title="95% CI Upper (%)"),
                        alt.Tooltip("Cases:Q", title="Sample Size (n)"),
                    ],
                )
                points = base.mark_point(filled=True, size=150).encode(
                    y=alt.Y("Treatment:N", sort="-x"),
                    x=alt.X("Rate:Q"),
                    color=alt.Color(
                        "SampleAdequacy:N",
                        scale=alt.Scale(
                            domain=["Adequate (n ≥ 5)", "Low Sample (n < 5)"],
                            range=["#10B981", "#F59E0B"],
                        ),
                        title="Evidence Tier",
                    ),
                    tooltip=[
                        alt.Tooltip("Treatment:N"),
                        alt.Tooltip("Rate:Q", title="Recovery Rate (%)"),
                        alt.Tooltip("CI_Low:Q", title="95% CI Lower (%)"),
                        alt.Tooltip("CI_High:Q", title="95% CI Upper (%)"),
                        alt.Tooltip("Cases:Q", title="Sample Size (n)"),
                    ],
                )
                ref_line = alt.Chart(pd.DataFrame({"ref": [50.0]})).mark_rule(
                    strokeDash=[4, 4], color="#64748B", size=1.5
                ).encode(x="ref:Q")

                forest_chart = alt.layer(error_bars, points, ref_line).properties(height=chart_height)
                st.altair_chart(_configure_dark_chart(forest_chart, height=chart_height), use_container_width=True)

            # Bubble Plot: Efficacy vs Regimen Tolerability / Switch Rate
            if tradeoff_rows:
                st.markdown(f"**Efficacy vs. Regimen Tolerability Quadrant (Bubble Chart)**")
                df_tradeoff = pd.DataFrame(tradeoff_rows)
                tradeoff_chart = (
                    alt.Chart(df_tradeoff)
                    .mark_circle(opacity=0.85)
                    .encode(
                        x=alt.X("SwitchRate:Q", title="Treatment Discontinuation / Change Rate (%)", scale=alt.Scale(domain=[-5, 105])),
                        y=alt.Y("RecoveryRate:Q", title="Clinical Recovery Rate (%)", scale=alt.Scale(domain=[-5, 105])),
                        size=alt.Size("Cases:Q", scale=alt.Scale(range=[120, 600]), title="Sample Size (n)"),
                        color=alt.Color("Treatment:N", scale=alt.Scale(scheme="tableau10"), title="Treatment"),
                        tooltip=[
                            alt.Tooltip("Treatment:N"),
                            alt.Tooltip("RecoveryRate:Q", title="Recovery Rate (%)"),
                            alt.Tooltip("SwitchRate:Q", title="Change / Switch Rate (%)"),
                            alt.Tooltip("Cases:Q", title="Sample Size (n)"),
                            alt.Tooltip("AvgDays:Q", title="Avg Days to Recovery"),
                        ],
                    )
                    .properties(height=260)
                )
                st.altair_chart(_configure_dark_chart(tradeoff_chart, height=260), use_container_width=True)
                st.caption("Top-left quadrant indicates superior first-line regimens: high recovery rate with minimal regimen switching.")

    # =========================================================================
    # 4. Trends & alerts
    # =========================================================================
    elif selected_sub == "Trends & alerts":
        weekly = analytics_data.get("weekly_counts", {})
        alerts = analytics_data.get("alerts", [])

        # Outbreak alerts strip
        if alerts:
            for al in alerts:
                st.markdown(
                    f'<div class="ui-banner pulse-alert" style="background:#450A0A !important;border-left:4px solid #DC2626 !important;color:#FCA5A5 !important;">'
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
            sorted_weeks = sorted(trend_series.items())
            weeks = [w for w, _ in sorted_weeks]
            counts = [c for _, c in sorted_weeks]

            # Compute Statistical Process Control (SPC) limits
            mean_c = float(np.mean(counts))
            std_c = float(np.std(counts)) if len(counts) > 1 else 1.0
            warn_limit = mean_c + 1.5 * std_c
            action_limit = mean_c + 2.0 * std_c

            spc_data = []
            for w, c in sorted_weeks:
                is_outbreak = (c >= action_limit) and (c > 3)
                is_warn = (c >= warn_limit) and not is_outbreak
                tier = "Outbreak Alarm (>2.0σ)" if is_outbreak else ("Warning (>1.5σ)" if is_warn else "Normal Variation")
                spc_data.append({
                    "Week": str(w),
                    "Cases": c,
                    "Mean": round(mean_c, 2),
                    "Warning_Limit": round(warn_limit, 2),
                    "Action_Limit": round(action_limit, 2),
                    "AlertTier": tier,
                })
            df_spc = pd.DataFrame(spc_data)

            st.markdown(f"**Statistical Process Control (Shewhart Outbreak Chart): {chosen_trend_diag}**")

            # Main incidence line
            line_chart = alt.Chart(df_spc).mark_line(color="#38BDF8", strokeWidth=2.5).encode(
                x=alt.X("Week:O", title="Epidemiological Week", sort=weeks),
                y=alt.Y("Cases:Q", title="Weekly Case Count", scale=alt.Scale(zero=False)),
            )

            # Scatter points with color by Alert Tier
            points_chart = alt.Chart(df_spc).mark_circle(size=90).encode(
                x=alt.X("Week:O", sort=weeks),
                y=alt.Y("Cases:Q"),
                color=alt.Color(
                    "AlertTier:N",
                    scale=alt.Scale(
                        domain=["Normal Variation", "Warning (>1.5σ)", "Outbreak Alarm (>2.0σ)"],
                        range=["#38BDF8", "#F59E0B", "#EF4444"],
                    ),
                    title="Control Tier",
                ),
                tooltip=[
                    alt.Tooltip("Week:O"),
                    alt.Tooltip("Cases:Q", title="Weekly Cases"),
                    alt.Tooltip("Mean:Q", title="Baseline Mean (μ)"),
                    alt.Tooltip("Warning_Limit:Q", title="Warning Limit (μ+1.5σ)"),
                    alt.Tooltip("Action_Limit:Q", title="Alarm Limit (μ+2.0σ)"),
                    alt.Tooltip("AlertTier:N", title="Surveillance Status"),
                ],
            )

            # Threshold rules
            mean_rule = alt.Chart(df_spc).mark_rule(color="#64748B", strokeDash=[4, 4], size=1.5).encode(
                y="Mean:Q",
            )
            warn_rule = alt.Chart(df_spc).mark_rule(color="#F59E0B", strokeDash=[3, 3], size=1.5).encode(
                y="Warning_Limit:Q",
            )
            action_rule = alt.Chart(df_spc).mark_rule(color="#EF4444", strokeDash=[2, 2], size=2).encode(
                y="Action_Limit:Q",
            )

            spc_full = alt.layer(line_chart, points_chart, mean_rule, warn_rule, action_rule).interactive().properties(height=300)
            st.altair_chart(_configure_dark_chart(spc_full, height=300), use_container_width=True)

            c_info1, c_info2, c_info3 = st.columns(3)
            with c_info1:
                st.caption(f"🔵 **Baseline Mean (μ):** {mean_c:.2f} cases/wk")
            with c_info2:
                st.caption(f"🟡 **Warning Limit (μ + 1.5σ):** {warn_limit:.2f} cases/wk")
            with c_info3:
                st.caption(f"🔴 **Action Limit (μ + 2.0σ):** {action_limit:.2f} cases/wk")
        else:
            st.info("No chronological trend series data available for the selected view.")

    # =========================================================================
    # 5. Prediction models
    # =========================================================================
    elif selected_sub == "Prediction models":
        risk_rep = analytics_data.get("risk_report") or {}
        rec_rep = analytics_data.get("recovery_report") or {}

        st.caption("Plain Note: Estimates come from this hospital's own past cases only and never leave it.")

        if st.button("🔄 Retrain Now", key="btn_retrain_models"):
            with st.spinner("Retraining local admission risk and recovery regression models..."):
                node.retrain(session_token=token)
            _cached_analytics_bundle.clear()
            st.toast("Retraining complete.")
            st.rerun()

        m_col1, m_col2 = st.columns(2)

        # Risk Model Card & ROC Curve
        with m_col1:
            risk_status = risk_rep.get("status", "not_enough_data")
            st.markdown(f"**Admission Risk Model (Logistic Regression)**")
            if risk_status == "trained":
                st.markdown(chip("Trained ✓", "peer"), unsafe_allow_html=True)
                risk_n = risk_rep.get("n") or risk_rep.get("train_n") or len(cards)
                cv_auc_val = float(risk_rep.get("cv_auc", 0.0))
                st.write(f"Sample Size (n): {risk_n}")
                st.write(f"Cross-Validation AUC: **{cv_auc_val:.3f}**")
                st.caption(f"Trained at: {risk_rep.get('trained_at', '--')}")

                # Feature contributions horizontal diverging bar chart
                raw_coefs = risk_rep.get("coefficients", {})
                if isinstance(raw_coefs, list):
                    raw_names = risk_rep.get("feature_names", [])
                    coef_dict = dict(zip(raw_names, raw_coefs))
                elif isinstance(raw_coefs, dict):
                    coef_dict = raw_coefs
                else:
                    coef_dict = {}

                if coef_dict:
                    st.markdown("**Feature Contributions (Standardized Weights)**")
                    coef_items = [
                        {
                            "Feature": k.replace("_", " ").title(),
                            "Weight": round(float(v), 3),
                            "Direction": "Increases Risk" if v > 0 else "Lowers Risk",
                        }
                        for k, v in coef_dict.items()
                    ]
                    df_coef = pd.DataFrame(coef_items)
                    coef_chart = (
                        alt.Chart(df_coef)
                        .mark_bar()
                        .encode(
                            y=alt.Y("Feature:N", sort="-x", title=None),
                            x=alt.X("Weight:Q", title="Standardized Coefficient (Weight)"),
                            color=alt.Color(
                                "Direction:N",
                                scale=alt.Scale(
                                    domain=["Increases Risk", "Lowers Risk"],
                                    range=["#EF4444", "#10B981"],
                                ),
                                title="Impact",
                            ),
                            tooltip=["Feature:N", "Weight:Q", "Direction:N"],
                        )
                        .properties(height=240)
                    )
                    st.altair_chart(_configure_dark_chart(coef_chart, height=240), use_container_width=True)

                # ROC Curve with Shaded AUC Area
                st.markdown("**Receiver Operating Characteristic (Empirical ROC Curve)**")
                try:
                    from sklearn.metrics import roc_curve
                    from src.node.analytics.features import card_to_features
                    from src.node.db import get_hospital_dir

                    model_path = get_hospital_dir(hospital) / "models" / "risk.joblib"
                    labeled = [c for c in cards if c.get("admitted_30d") in (0, 1)]
                    if model_path.exists() and len(labeled) >= 10:
                        pipe = joblib.load(model_path)
                        X_test = [card_to_features(c) for c in labeled]
                        y_true = [int(c["admitted_30d"]) for c in labeled]
                        y_probs = pipe.predict_proba(X_test)[:, 1]

                        fpr, tpr, thresh = roc_curve(y_true, y_probs)
                        df_roc = pd.DataFrame({
                            "FPR": np.round(fpr, 3),
                            "TPR": np.round(tpr, 3),
                        })

                        # ROC Line
                        roc_line = alt.Chart(df_roc).mark_line(color="#38BDF8", strokeWidth=2.5).encode(
                            x=alt.X("FPR:Q", scale=alt.Scale(domain=[0, 1]), title="False Positive Rate (1 - Specificity)"),
                            y=alt.Y("TPR:Q", scale=alt.Scale(domain=[0, 1]), title="True Positive Rate (Sensitivity)"),
                            tooltip=["FPR:Q", "TPR:Q"],
                        )
                        # Shaded Area
                        roc_area = alt.Chart(df_roc).mark_area(color="#38BDF8", opacity=0.18).encode(
                            x="FPR:Q",
                            y="TPR:Q",
                        )
                        # Diagonal Chance Line
                        chance_df = pd.DataFrame({"FPR": [0.0, 1.0], "TPR": [0.0, 1.0]})
                        chance_line = alt.Chart(chance_df).mark_line(color="#64748B", strokeDash=[4, 4]).encode(
                            x="FPR:Q",
                            y="TPR:Q",
                        )

                        full_roc = alt.layer(roc_area, chance_line, roc_line).properties(
                            height=250,
                            title=f"ROC Curve (AUC = {cv_auc_val:.3f})",
                        )
                        st.altair_chart(_configure_dark_chart(full_roc, height=250), use_container_width=True)
                        st.caption("Cyan line indicates discrimination ability vs. random guessing (dashed line).")
                except Exception:
                    pass

            elif risk_status == "insufficient_auc" or risk_status == "unreliable":
                st.markdown(chip("Trained but not reliable (AUC < 0.60)", "warn"), unsafe_allow_html=True)
                st.caption("Rule-based heuristic indicator active.")
            else:
                n_total_lbl = risk_rep.get("n", len(cards))
                n_pos_lbl = risk_rep.get("n_pos", 0)
                st.markdown(chip(f"Not enough class balance ({n_total_lbl} cases, {n_pos_lbl} positive; ≥10 per class needed)", "warn"), unsafe_allow_html=True)
                st.caption("Rule-based heuristic indicator active.")

        # Recovery Model Card & Calibration Scatter
        with m_col2:
            rec_status = rec_rep.get("status", "not_enough_data")
            st.markdown(f"**Expected Recovery Model (Ridge Regression)**")
            if rec_status == "trained":
                st.markdown(chip("Trained ✓", "peer"), unsafe_allow_html=True)
                rec_n = rec_rep.get("n") or rec_rep.get("train_n") or len(rec_days)
                rec_mae = rec_rep.get("cv_mae") if rec_rep.get("cv_mae") is not None else rec_rep.get("mae", 0.0)
                st.write(f"Sample Size (n): {rec_n}")
                st.write(f"Mean Absolute Error (MAE): **{rec_mae:.1f} days**")
                st.caption(f"Trained at: {rec_rep.get('trained_at', '--')}")

                r_coefs = rec_rep.get("coefficients", {})
                if isinstance(r_coefs, dict) and r_coefs:
                    st.markdown("**Feature Coefficients (Ridge Weights)**")
                    r_coef_items = [
                        {
                            "Feature": k.replace("_", " ").title(),
                            "Weight": round(float(v), 3),
                            "Effect": "Prolongs Recovery" if v > 0 else "Shortens Recovery",
                        }
                        for k, v in r_coefs.items()
                        if abs(v) > 0.01
                    ]
                    df_r_coef = pd.DataFrame(r_coef_items)
                    r_coef_chart = (
                        alt.Chart(df_r_coef)
                        .mark_bar()
                        .encode(
                            y=alt.Y("Feature:N", sort="-x", title=None),
                            x=alt.X("Weight:Q", title="Coefficient (Days Impact)"),
                            color=alt.Color(
                                "Effect:N",
                                scale=alt.Scale(
                                    domain=["Prolongs Recovery", "Shortens Recovery"],
                                    range=["#F59E0B", "#38BDF8"],
                                ),
                                title="Recovery Effect",
                            ),
                            tooltip=["Feature:N", "Weight:Q", "Effect:N"],
                        )
                        .properties(height=240)
                    )
                    st.altair_chart(_configure_dark_chart(r_coef_chart, height=240), use_container_width=True)

                # Actual vs Predicted Calibration Scatter Plot
                st.markdown("**Model Calibration: Actual vs. Predicted Recovery Days**")
                try:
                    from src.node.analytics.features import card_to_features
                    from src.node.db import get_hospital_dir

                    rec_model_path = get_hospital_dir(hospital) / "models" / "recovery.joblib"
                    labeled_rec = [c for c in cards if c.get("days_to_recovery") is not None]
                    if rec_model_path.exists() and len(labeled_rec) >= 10:
                        rec_pipe = joblib.load(rec_model_path)
                        X_rec = [card_to_features(c) for c in labeled_rec]
                        y_actual = [float(c["days_to_recovery"]) for c in labeled_rec]
                        y_pred = rec_pipe.predict(X_rec)

                        cal_data = []
                        for act, pr, c in zip(y_actual, y_pred, labeled_rec):
                            err = abs(act - pr)
                            cal_data.append({
                                "Actual": round(act, 1),
                                "Predicted": round(float(pr), 1),
                                "Residual": round(err, 1),
                                "Diagnosis": c.get("primary_diagnosis", "General"),
                                "Patient ID": c.get("patient_id", ""),
                            })
                        df_cal = pd.DataFrame(cal_data)

                        max_val = max(df_cal["Actual"].max(), df_cal["Predicted"].max()) + 5
                        diag_line_df = pd.DataFrame({"Actual": [0, max_val], "Predicted": [0, max_val]})

                        cal_line = alt.Chart(diag_line_df).mark_line(color="#38BDF8", strokeDash=[4, 4]).encode(
                            x="Actual:Q",
                            y="Predicted:Q",
                        )
                        cal_scatter = (
                            alt.Chart(df_cal)
                            .mark_circle(size=85, opacity=0.85)
                            .encode(
                                x=alt.X("Actual:Q", title="Observed Actual Days to Recovery", scale=alt.Scale(zero=False)),
                                y=alt.Y("Predicted:Q", title="Model Predicted Days to Recovery", scale=alt.Scale(zero=False)),
                                color=alt.Color(
                                    "Residual:Q",
                                    scale=alt.Scale(scheme="yelloworangered"),
                                    title="|Residual| (d)",
                                ),
                                tooltip=[
                                    alt.Tooltip("Patient ID:N"),
                                    alt.Tooltip("Diagnosis:N"),
                                    alt.Tooltip("Actual:Q", title="Actual (days)"),
                                    alt.Tooltip("Predicted:Q", title="Predicted (days)"),
                                    alt.Tooltip("Residual:Q", title="Absolute Error (days)"),
                                ],
                            )
                        )
                        cal_full = alt.layer(cal_line, cal_scatter).interactive().properties(
                            height=250,
                            title=f"Calibration Scatter (y = x identity line, MAE={rec_mae:.1f}d)",
                        )
                        st.altair_chart(_configure_dark_chart(cal_full, height=250), use_container_width=True)
                        st.caption("Points clustered along the diagonal dashed line indicate accurate recovery prediction.")
                except Exception:
                    pass
            else:
                st.markdown(chip(f"Not enough completed cases ({len(rec_days)} of 30 needed)", "warn"), unsafe_allow_html=True)
                st.caption("Cohort median fallback active.")
