"""Tab 5: Medical Imaging & Scan Diagnostics Component.

Provides deep learning scan analysis (CT & MRI), Grad-CAM visual heatmaps,
structured radiology reporting, and safety guardrails.
"""
from pathlib import Path
from typing import Any, Optional
import base64
import html
import io
import time
import altair as alt
import numpy as np
import pandas as pd
from PIL import Image
import streamlit as st
import streamlit.components.v1 as components

import config
from src.imaging.gradcam import draw_bounding_box
from src.imaging.model import analyze_scan
from src.imaging.report import generate_radiology_report
from src.node.node import get_node
from src.ui.components import card, chip, empty_state, stat


@st.dialog("Clinical Radiology Report", width="large")
def _show_radiology_report_dialog(report_text: str, predicted_class: str) -> None:
    """Display printable EHR-ready radiology report in a modal popup."""
    st.caption(f"Primary Impression: **{predicted_class}** · Local Node Report")
    st.code(report_text, language="text")


@st.fragment
def _render_gradcam_interactive_fragment(res: dict[str, Any]) -> None:
    """Interactive Grad-CAM inspection fragment with live heatmap opacity & bounding box controls."""
    st.markdown("**Explainable Visual AI (Interactive Grad-CAM Activation Studio)**")
    ctrl_c1, ctrl_c2 = st.columns([3, 1])
    with ctrl_c1:
        heatmap_opacity = st.slider(
            "Grad-CAM Heatmap Blend Intensity (%)",
            min_value=0,
            max_value=100,
            value=45,
            step=5,
            key="tab5_heatmap_opacity",
            help="Slide between 0% (raw anatomical scan) and 100% (pure Grad-CAM saliency map) smoothly.",
        )
    with ctrl_c2:
        show_bbox = st.toggle(
            "Show Lesion Bounding Box",
            value=True,
            key="tab5_show_bbox",
            help="Highlight focal region of interest detected by ResNet saliency.",
        )

    orig_np = res["orig_image_np"]
    heat_rgb = res["heatmap_rgb"]
    alpha_heat = float(heatmap_opacity) / 100.0
    dynamic_overlay = np.uint8(
        (1.0 - alpha_heat) * orig_np.astype(np.float32) + alpha_heat * heat_rgb.astype(np.float32)
    )
    if show_bbox and res.get("focal_bbox"):
        dynamic_overlay = draw_bounding_box(
            dynamic_overlay, res["focal_bbox"], color=(239, 68, 68), thickness=2
        )

    v_col1, v_col2, v_col3 = st.columns(3)

    with v_col1:
        st.markdown('<div style="font-size:12px;font-weight:600;color:#94A3B8;margin-bottom:4px;">1. De-identified Scan</div>', unsafe_allow_html=True)
        st.image(orig_np, use_container_width=True, caption="Anatomical CT/MRI Slice")

    with v_col2:
        st.markdown('<div style="font-size:12px;font-weight:600;color:#38BDF8;margin-bottom:4px;">2. Grad-CAM Saliency Heatmap</div>', unsafe_allow_html=True)
        st.image(heat_rgb, use_container_width=True, caption="ResNet-50 Neural Attention Focus")

    with v_col3:
        st.markdown(
            f'<div style="font-size:12px;font-weight:600;color:#F59E0B;margin-bottom:4px;">3. Live Overlay ({heatmap_opacity}% Blend)</div>',
            unsafe_allow_html=True,
        )
        if show_bbox and res.get("focal_bbox"):
            st.markdown('<div class="target-lock-card" style="padding:4px;">', unsafe_allow_html=True)
            st.image(dynamic_overlay, use_container_width=True, caption="🎯 Target Lock Active · Focal Bounding Box")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.image(dynamic_overlay, use_container_width=True, caption="Target Hotspot & Bounding Box")


def _configure_dark_chart(chart: Any, height: int = 180) -> Any:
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


def render_tab_imaging(hospital: str) -> None:
    """Render Tab 5: Medical Imaging & Scan Diagnostics."""
    st.markdown(
        '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Medical Imaging & Scan Diagnostics</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:12px;">'
        "Local Deep Learning (ResNet-50) & Grad-CAM visual explainability for CT and MRI scans. "
        "Scans are de-identified locally; zero raw image pixels leave this node.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to access medical imaging diagnostics.")
        return

    node = get_node(hospital)

    # State management for active image
    if "imaging_active_scan" not in st.session_state:
        st.session_state["imaging_active_scan"] = None
    if "imaging_active_label" not in st.session_state:
        st.session_state["imaging_active_label"] = ""
    if "imaging_selected_pid" not in st.session_state:
        st.session_state["imaging_selected_pid"] = ""

    # Upload Section
    up_c1, up_c2 = st.columns([3, 1])
    with up_c1:
        uploaded_file = st.file_uploader(
            "Upload Head CT or Brain MRI Scan (DICOM, PNG, JPG)",
            type=["png", "jpg", "jpeg", "dcm"],
            key="tab5_file_uploader",
            help="Image will be scrubbed of burnt-in corner demographic text locally before inference.",
        )
        was_upload = st.session_state.get("imaging_is_upload", False)
        if uploaded_file is not None:
            st.session_state["imaging_active_scan"] = uploaded_file
            st.session_state["imaging_active_label"] = f"Uploaded File: {uploaded_file.name}"
            st.session_state["imaging_is_upload"] = True
        elif was_upload and uploaded_file is None:
            # User clicked the 'x' mark to remove/delete the uploaded file
            st.session_state["imaging_active_scan"] = None
            st.session_state["imaging_active_label"] = ""
            st.session_state["imaging_is_upload"] = False
            st.session_state["imaging_last_animated_label"] = ""
            st.rerun()

    with up_c2:
        deid_toggle = st.toggle("Privacy Shield (Corner Scrubbing)", value=True, help="Automatically zeros out corner patient names/MRNs.")

    active_scan = st.session_state.get("imaging_active_scan")

    if not active_scan:
        st.markdown(
            empty_state(
                "🔬",
                "No Medical Scan Uploaded",
                "Upload a Head CT or Brain MRI scan file above (PNG, JPG, JPEG, DICOM) to execute automated deep learning diagnostics and Grad-CAM visualization.",
            ),
            unsafe_allow_html=True,
        )
        return

    # Run Analysis + Neural Scan Sweep Animation on new scan load
    active_lbl = st.session_state.get("imaging_active_label", "Clinical Study")
    try:
        res = analyze_scan(active_scan, deidentify=deid_toggle)
    except Exception as e:
        st.error(f"Failed to process scan: {e}")
        return

    if st.session_state.get("imaging_last_animated_label") != active_lbl:
        st.session_state["imaging_last_animated_label"] = active_lbl
        thumb_pil = Image.fromarray(res["orig_image_np"]).resize((150, 150))
        buf = io.BytesIO()
        thumb_pil.save(buf, format="PNG")
        b64_img = base64.b64encode(buf.getvalue()).decode("ascii")
        scan_slot = st.empty()
        with scan_slot.container():
            components.html(
                f"""
                <!DOCTYPE html>
                <html><head><style>
                  body {{ margin:0; padding:0; background:transparent; font-family:'Inter',system-ui,sans-serif; color:#E2E8F0; }}
                  .scanner-card {{
                    background:#131824; border:1px solid #38BDF8; border-radius:14px; padding:14px 18px;
                    display:flex; align-items:center; gap:18px; box-shadow:0 0 24px rgba(56,189,248,0.2);
                  }}
                  .img-box {{
                    position:relative; width:110px; height:110px; border-radius:10px; overflow:hidden;
                    border:1px solid #334155; flex-shrink:0;
                  }}
                  .img-box img {{ width:100%; height:100%; object-fit:cover; display:block; }}
                  .laser {{
                    position:absolute; left:0; right:0; height:3px;
                    background:linear-gradient(90deg, transparent, #38BDF8, #FFFFFF, #38BDF8, transparent);
                    box-shadow:0 0 12px #38BDF8, 0 0 22px #38BDF8;
                    animation:sweep 0.9s ease-in-out infinite alternate;
                  }}
                  @keyframes sweep {{ from {{ top:2px; }} to {{ top:104px; }} }}
                  .info {{ flex:1; }}
                  .t1 {{ font-size:14px; font-weight:700; color:#38BDF8; margin-bottom:4px; }}
                  .t2 {{ font-size:12px; color:#94A3B8; margin-bottom:10px; }}
                  .pbar {{ height:5px; background:#1E293B; border-radius:999px; overflow:hidden; }}
                  .pfill {{ height:100%; width:0%; background:linear-gradient(90deg,#38BDF8,#10B981); animation:fillS 0.95s ease-out forwards; }}
                  @keyframes fillS {{ to {{ width:100%; }} }}
                </style></head><body>
                  <div class="scanner-card">
                    <div class="img-box">
                      <img src="data:image/png;base64,{b64_img}" />
                      <div class="laser"></div>
                    </div>
                    <div class="info">
                      <div class="t1">🔬 ResNet-50 Neural Inference &amp; Grad-CAM Scan Active</div>
                      <div class="t2">Scrubbing peripheral PHI · Profiling Hounsfield intensity · Localizing saliency heatmap...</div>
                      <div class="pbar"><div class="pfill"></div></div>
                    </div>
                  </div>
                </body></html>
                """,
                height=145,
                scrolling=False,
            )
        time.sleep(1.05)
        scan_slot.empty()

    # Scan metadata badge with clear button
    lbl = st.session_state.get("imaging_active_label", "Clinical Study")
    b_col1, b_col2 = st.columns([5, 1])
    with b_col1:
        st.markdown(
            f'<div style="background:#1E293B;padding:8px 12px;border-radius:6px;margin:4px 0 10px 0;display:flex;justify-content:space-between;align-items:center;">'
            f'<div><span style="color:#94A3B8;font-size:12px;">Active Examination:</span> <b style="color:#F8FAFC;font-size:13px;">{html.escape(lbl)}</b></div>'
            f'<div><span class="badge badge-local">Local Node Processing</span> <span class="badge badge-peer">ResNet-50 XAI</span></div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    with b_col2:
        if st.button("🗑️ Clear", key="btn_clear_active_scan", help="Clear current scan and reset view", use_container_width=True):
            st.session_state["imaging_active_scan"] = None
            st.session_state["imaging_active_label"] = ""
            st.session_state["imaging_is_upload"] = False
            st.session_state["imaging_last_animated_label"] = ""
            st.rerun()

    # Interactive 3-Panel Grad-CAM Studio (Fragment)
    _render_gradcam_interactive_fragment(res)

    st.markdown("---")

    # Diagnostic Findings & Probabilities
    d_col1, d_col2 = st.columns([3, 2])

    with d_col1:
        urgency_color = {
            "CRITICAL EMERGENCY / CODE RED": "#EF4444",
            "STAT / ACUTE EMERGENCY": "#F59E0B",
            "URGENT NEUROSURGERY ONCOLOGY": "#A855F7",
            "ROUTINE / NON-EMERGENCY": "#10B981",
        }.get(res["urgency"], "#38BDF8")

        st.markdown(
            f'<div class="ui-card" style="border-left:4px solid {urgency_color};padding:16px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
            f'<span style="font-size:18px;font-weight:700;color:#FFFFFF;">{html.escape(res["predicted_class"])}</span>'
            f'<span style="background:{urgency_color}22;color:{urgency_color};border:1px solid {urgency_color};padding:4px 10px;border-radius:12px;font-size:11px;font-weight:700;">{html.escape(res["urgency"])}</span>'
            f"</div>"
            f'<div style="font-size:13px;color:#94A3B8;margin-bottom:10px;">'
            f'Confidence: <b style="color:#F8FAFC;">{res["confidence_pct"]}%</b> · Modality: <b>{html.escape(res["modality"])}</b>'
            f"</div>"
            f'<div style="font-size:13px;color:#E2E8F0;line-height:1.6;margin-bottom:12px;">'
            f'<b>Radiological Findings:</b> {html.escape(res["findings"])}'
            f"</div>"
            f'<div style="font-size:12px;color:#94A3B8;">'
            f'<b>Differential:</b> {html.escape(res["differential"])}'
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Pharmacotherapy Safety Guardrail Box
        pulse_cls = " pulse-alert" if "CRITICAL" in res["urgency"] or "STAT" in res["urgency"] else ""
        st.markdown(
            f'<div class="ui-card{pulse_cls}" style="border-left:4px solid #EF4444;background:#450A0A22;padding:14px;margin-top:12px;">'
            f'<div style="font-weight:700;font-size:13px;color:#FCA5A5;margin-bottom:6px;">🛡️ SAMHITA-AI Pharmacotherapy Safety Guardrail</div>'
            f'<div style="font-size:12px;color:#F8FAFC;margin-bottom:8px;line-height:1.5;">{html.escape(res["safety_guardrail"])}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        # Action Buttons: Consult in Tab 1, View Report Modal, & Download Report
        btn_c1, btn_c2, btn_c3 = st.columns(3)
        with btn_c1:
            consult_prompt = (
                f"Patient imaging shows {res['predicted_class']}. "
                f"What are the recommended first-line therapies and peer hospital outcomes?"
            )
            if st.button("💬 Consult in Chat", key="btn_send_scan_to_tab1", type="primary", use_container_width=True):
                st.session_state["pending_chat_prompt"] = consult_prompt
                st.session_state["active_nav"] = "💬 Clinical Consultation Chat"
                st.rerun()

        report_text = generate_radiology_report(res, hospital=hospital, patient_id=None)
        with btn_c2:
            if st.button("📄 View Report", key="btn_view_rad_report", use_container_width=True):
                _show_radiology_report_dialog(report_text, res["predicted_class"])

        with btn_c3:
            st.download_button(
                "📥 Download (.txt)",
                data=report_text,
                file_name="SAMHITA_Radiology_Report.txt",
                mime="text/plain",
                use_container_width=True,
            )

    with d_col2:
        # Altair Quantitative Probabilities Bar Chart
        st.markdown("**Diagnostic Probabilities (%)**")
        df_probs = pd.DataFrame(
            [
                {
                    "Condition": k,
                    "Probability": v,
                    "Color": (
                        "#EF4444"
                        if k == "Intracranial Hemorrhage"
                        else (
                            "#F59E0B"
                            if k == "Acute Ischemic Infarction"
                            else ("#A855F7" if k == "Neoplasm / Lesion" else "#10B981")
                        )
                    ),
                }
                for k, v in res["probabilities"].items()
            ]
        )

        prob_chart = (
            alt.Chart(df_probs)
            .mark_bar()
            .encode(
                y=alt.Y("Condition:N", sort="-x", title=None),
                x=alt.X("Probability:Q", scale=alt.Scale(domain=[0, 100]), title="Model Probability (%)"),
                color=alt.Color(
                    "Condition:N",
                    scale=alt.Scale(
                        domain=[
                            "Intracranial Hemorrhage",
                            "Acute Ischemic Infarction",
                            "Neoplasm / Lesion",
                            "Normal / Non-Pathological",
                        ],
                        range=["#EF4444", "#F59E0B", "#A855F7", "#10B981"],
                    ),
                    legend=None,
                ),
                tooltip=["Condition:N", alt.Tooltip("Probability:Q", title="Probability (%)")],
            )
            .properties(height=180)
        )
        st.altair_chart(_configure_dark_chart(prob_chart, height=180), use_container_width=True)

        # Medication contraindications & recommendations
        st.markdown("**Drug Safety Shield Summary**")
        if res.get("contraindicated_drugs"):
            for cd in res["contraindicated_drugs"]:
                st.markdown(f'<div style="font-size:12px;color:#FCA5A5;margin:3px 0;">🚫 <b>Contraindicated:</b> {html.escape(cd)}</div>', unsafe_allow_html=True)

        if res.get("recommended_drugs"):
            for rd in res["recommended_drugs"][:3]:
                st.markdown(f'<div style="font-size:12px;color:#86EFAC;margin:3px 0;">✓ <b>Recommended:</b> {html.escape(rd)}</div>', unsafe_allow_html=True)
