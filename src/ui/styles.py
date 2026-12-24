from typing import Any
import streamlit as st

_DARK_TOKENS = """
    --bg: #0E1117;
    --surface: #181E2C;
    --surface-2: #131824;
    --surface-hover: #1E293B;
    --border: #2B354C;
    --border-dashed: #334155;
    --text: #F8FAFC;
    --text-body: #E2E8F0;
    --text-strong: #FFFFFF;
    --muted: #94A3B8;
    --primary: #60A5FA;
    --local: #60A5FA;
    --peer: #34D399;
    --public: #A78BFA;
    --warn: #FBBF24;
    --danger: #F87171;
    --banner-bg: #172554;
    --banner-text: #BFDBFE;
    --banner-border: #3B82F6;
    --badge-bg: #1E293B;
    --badge-text: #E2E8F0;
    --badge-border: #334155;
    --badge-local-bg: #1E3A5F;
    --badge-local-text: #93C5FD;
    --badge-local-border: #2563EB;
    --badge-peer-bg: #064E3B;
    --badge-peer-text: #6EE7B7;
    --badge-peer-border: #059669;
    --badge-public-bg: #3B1D5F;
    --badge-public-text: #D8B4FE;
    --badge-public-border: #7C3AED;
    --badge-warn-bg: #451A03;
    --badge-warn-text: #FCD34D;
    --badge-warn-border: #D97706;
    --badge-alg-bg: #312E81;
    --badge-alg-text: #C7D2FE;
    --badge-alg-border: #4F46E5;
    --redact-bg: #713F12;
    --redact-text: #FEF08A;
    --redact-border: #A16207;
    --nav-sec-bg: #181E2C;
    --nav-sec-border: #242E42;
    --nav-sec-text: #CBD5E1;
    --nav-sec-hover-text: #FFFFFF;
    --nav-sec-hover-bg: #1E293B;
    --radius: 14px;
    --shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
"""

_LIGHT_TOKENS = """
    --bg: #F4F7FB;
    --surface: #FFFFFF;
    --surface-2: #EEF2F8;
    --surface-hover: #E2E8F0;
    --border: #CBD5E1;
    --border-dashed: #94A3B8;
    --text: #0F172A;
    --text-body: #1E293B;
    --text-strong: #0F172A;
    --muted: #475569;
    --primary: #2563EB;
    --local: #2563EB;
    --peer: #059669;
    --public: #7C3AED;
    --warn: #D97706;
    --danger: #DC2626;
    --banner-bg: #EFF6FF;
    --banner-text: #1E3A8A;
    --banner-border: #2563EB;
    --badge-bg: #F1F5F9;
    --badge-text: #1E293B;
    --badge-border: #CBD5E1;
    --badge-local-bg: #DBEAFE;
    --badge-local-text: #1E40AF;
    --badge-local-border: #3B82F6;
    --badge-peer-bg: #D1FAE5;
    --badge-peer-text: #065F46;
    --badge-peer-border: #10B981;
    --badge-public-bg: #EDE9FE;
    --badge-public-text: #5B21B6;
    --badge-public-border: #8B5CF6;
    --badge-warn-bg: #FEF3C7;
    --badge-warn-text: #92400E;
    --badge-warn-border: #F59E0B;
    --badge-alg-bg: #E0E7FF;
    --badge-alg-text: #3730A3;
    --badge-alg-border: #6366F1;
    --redact-bg: #FEF08A;
    --redact-text: #713F12;
    --redact-border: #CA8A04;
    --nav-sec-bg: #FFFFFF;
    --nav-sec-border: #CBD5E1;
    --nav-sec-text: #1E293B;
    --nav-sec-hover-text: #0F172A;
    --nav-sec-hover-bg: #EFF6FF;
    --radius: 14px;
    --shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
"""

_LIGHT_STREAMLIT_OVERRIDES = """
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background-color: var(--bg) !important;
    color: var(--text) !important;
}
[data-testid="stSidebar"], [data-testid="stSidebar"] > div:first-child {
    background-color: var(--surface-2) !important;
    color: var(--text) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
[data-testid="stCaptionContainer"],
label, .stRadio label, .stCheckbox label, .stSelectbox label,
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] {
    color: var(--text) !important;
}
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] > div {
    background-color: var(--surface) !important;
    color: var(--text) !important;
    border-color: var(--border) !important;
}
[data-baseweb="tab-list"] button {
    color: var(--muted) !important;
}
[data-baseweb="tab-list"] button[aria-selected="true"] {
    color: var(--primary) !important;
}
[data-testid="stExpander"] {
    background-color: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}
[data-testid="stButton"] button[kind="secondary"] {
    background-color: var(--surface) !important;
    color: var(--text) !important;
    border-color: var(--border) !important;
}
[data-testid="stButton"] button[kind="secondary"]:hover {
    background-color: var(--surface-hover) !important;
    border-color: var(--primary) !important;
}
"""

_BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', "Segoe UI", system-ui, sans-serif;
    color: var(--text);
}

[data-testid="stMainBlockContainer"],
.main .block-container {
    max-width: 100% !important;
    width: 100% !important;
    padding-top: 1.1rem !important;
    padding-bottom: 2rem !important;
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
}

#MainMenu, footer, [data-testid="stAppDeployButton"], [data-testid="stToolbarActions"] {
    visibility: hidden;
    display: none !important;
}

[data-testid="stHeader"] {
    background: transparent !important;
}

.title-gradient {
    font-size: 28px;
    font-weight: 800;
    line-height: 1.2;
    background: linear-gradient(135deg, #2563EB 0%, #7C3AED 50%, #0284C7 100%) !important;
    -webkit-background-clip: text !important;
    -webkit-text-fill-color: transparent !important;
    margin-bottom: 4px;
    letter-spacing: -0.02em;
}

.section-heading {
    font-size: 18px;
    font-weight: 700;
    line-height: 1.3;
    color: var(--text) !important;
    margin-top: 18px;
    margin-bottom: 10px;
    letter-spacing: -0.01em;
}

.caption-muted {
    font-size: 12px;
    font-weight: 400;
    color: var(--muted) !important;
}

.ui-card {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius);
    padding: 18px;
    box-shadow: var(--shadow);
    margin-bottom: 14px;
    color: var(--text-body) !important;
}

.ui-card div, .ui-card p, .ui-card li, .ui-card span {
    color: var(--text-body) !important;
    line-height: 1.5;
}

.ui-card b, .ui-card strong, .ui-card h1, .ui-card h2, .ui-card h3 {
    color: var(--text-strong) !important;
}

.ui-banner {
    background: var(--banner-bg) !important;
    border-left: 4px solid var(--banner-border) !important;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
    color: var(--banner-text) !important;
    margin-bottom: 16px;
}

.badge {
    display: inline-flex;
    align-items: center;
    padding: 3px 10px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 500;
    background: var(--badge-bg);
    color: var(--badge-text) !important;
    border: 1px solid var(--badge-border);
    margin-right: 4px;
}

.badge-local {
    background: var(--badge-local-bg) !important;
    color: var(--badge-local-text) !important;
    border: 1px solid var(--badge-local-border) !important;
}

.badge-peer {
    background: var(--badge-peer-bg) !important;
    color: var(--badge-peer-text) !important;
    border: 1px solid var(--badge-peer-border) !important;
}

.badge-public {
    background: var(--badge-public-bg) !important;
    color: var(--badge-public-text) !important;
    border: 1px solid var(--badge-public-border) !important;
}

.badge-warn {
    background: var(--badge-warn-bg) !important;
    color: var(--badge-warn-text) !important;
    border: 1px solid var(--badge-warn-border) !important;
}

.badge-alg {
    background: var(--badge-alg-bg) !important;
    color: var(--badge-alg-text) !important;
    border: 1px solid var(--badge-alg-border) !important;
}

.redact {
    background-color: var(--redact-bg) !important;
    color: var(--redact-text) !important;
    font-family: monospace;
    padding: 2px 6px;
    border-radius: 4px;
    font-weight: 700;
    border: 1px solid var(--redact-border) !important;
}

.deid-preview-box {
    background: var(--surface-2) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
}

.deid-preview-box * {
    color: var(--text-body) !important;
}

.deid-preview-box h1, .deid-preview-box h2, .deid-preview-box h3, .deid-preview-box h4, .deid-preview-box b, .deid-preview-box strong {
    color: var(--text-strong) !important;
}

.deid-preview-box p, .deid-preview-box li {
    color: var(--text-body) !important;
}

.deid-preview-box .redact {
    background-color: var(--redact-bg) !important;
    color: var(--redact-text) !important;
    border: 1px solid var(--redact-border) !important;
}

.empty-state {
    text-align: center;
    padding: 32px 16px;
    background: var(--surface) !important;
    border: 1px dashed var(--border-dashed) !important;
    border-radius: var(--radius);
    margin: 16px 0;
}

.empty-state-icon {
    font-size: 36px;
    margin-bottom: 8px;
}

.empty-state-title {
    font-size: 16px;
    font-weight: 600;
    color: var(--text) !important;
    margin-bottom: 4px;
}

.empty-state-hint {
    font-size: 13px;
    color: var(--muted) !important;
}

/* Three-Panel Response Board */
.board-col {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    height: 100%;
    min-height: 280px;
    display: flex;
    flex-direction: column;
    box-shadow: var(--shadow);
    margin-bottom: 14px;
}

.board-col.accent-blue {
    border-top: 4px solid #3B82F6 !important;
}

.board-col.accent-green {
    border-top: 4px solid #10B981 !important;
}

.board-col.accent-purple {
    border-top: 4px solid #8B5CF6 !important;
}

.badge-blue {
    background: var(--badge-local-bg) !important;
    color: var(--badge-local-text) !important;
    border: 1px solid var(--badge-local-border) !important;
}

.badge-green {
    background: var(--badge-peer-bg) !important;
    color: var(--badge-peer-text) !important;
    border: 1px solid var(--badge-peer-border) !important;
}

.badge-purple {
    background: var(--badge-public-bg) !important;
    color: var(--badge-public-text) !important;
    border: 1px solid var(--badge-public-border) !important;
}

.peer-card, .lit-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px;
    margin-bottom: 10px;
    transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}

.peer-card:hover, .lit-card:hover {
    transform: translateY(-2px);
    border-color: #3B82F6;
    box-shadow: 0 6px 20px rgba(37, 99, 235, 0.18);
}

.ui-card, .board-col {
    transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}

.ui-card:hover {
    border-color: #38BDF8 !important;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.18);
}

.badge {
    transition: transform 0.15s ease, filter 0.15s ease;
}

.badge:hover {
    transform: scale(1.03);
    filter: brightness(1.05);
}

@keyframes fadeSlideUp {
    from {
        opacity: 0;
        transform: translateY(12px) scale(0.99);
    }
    to {
        opacity: 1;
        transform: translateY(0) scale(1);
    }
}

@keyframes shakeX {
    0%, 100% { transform: translateX(0); }
    18% { transform: translateX(-8px); }
    36% { transform: translateX(7px); }
    54% { transform: translateX(-5px); }
    72% { transform: translateX(4px); }
    90% { transform: translateX(-2px); }
}

@keyframes heartbeat {
    0% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7); }
    70% { transform: scale(1.05); box-shadow: 0 0 0 7px rgba(16, 185, 129, 0); }
    100% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
}

@keyframes emergencyPulse {
    0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.45); }
    70% { box-shadow: 0 0 0 8px rgba(239, 68, 68, 0); }
    100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
}

@keyframes targetLockGlow {
    0%, 100% { box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.35), 0 0 12px rgba(245, 158, 11, 0.15); }
    50% { box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.65), 0 0 22px rgba(239, 68, 68, 0.35); }
}

@keyframes shimmerSweep {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}

.motion-enter {
    animation: fadeSlideUp 0.42s cubic-bezier(0.16, 1, 0.3, 1) both;
}

.stagger-1 { animation-delay: 0.05s !important; }
.stagger-2 { animation-delay: 0.14s !important; }
.stagger-3 { animation-delay: 0.23s !important; }
.stagger-4 { animation-delay: 0.32s !important; }

.motion-shake {
    animation: shakeX 0.48s cubic-bezier(0.36, 0.07, 0.19, 0.97) both;
}

.live-dot {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #10B981;
    margin-right: 6px;
    animation: heartbeat 1.8s infinite;
    vertical-align: middle;
}

.ui-card, .empty-state {
    animation: fadeSlideUp 0.38s cubic-bezier(0.16, 1, 0.3, 1) both;
}

.board-col {
    animation: fadeSlideUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) both;
}
.board-col.accent-blue { animation-delay: 0.02s; }
.board-col.accent-green { animation-delay: 0.14s; }
.board-col.accent-purple { animation-delay: 0.26s; }

.pulse-alert {
    animation: emergencyPulse 2.2s infinite;
}

.target-lock-card {
    animation: targetLockGlow 2.4s ease-in-out infinite;
    border-radius: 10px;
}

[data-baseweb="tab-list"] button {
    transition: color 0.18s ease, background-color 0.18s ease, transform 0.15s ease !important;
}
[data-baseweb="tab-list"] button:hover {
    transform: translateY(-1px);
}

/* Always-visible Left Vertical Navigation Rail + Sidebar Nav */
[data-testid="stVerticalBlock"]:has(.left-nav-marker) {
    background: var(--surface-2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    padding: 14px 12px !important;
    box-shadow: var(--shadow) !important;
    position: sticky;
    top: 1.5rem;
}

[data-testid="stSidebar"] [data-testid="stButton"] button,
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button {
    justify-content: flex-start !important;
    text-align: left !important;
    border-radius: 10px !important;
    padding: 0.55rem 0.85rem !important;
    font-weight: 600 !important;
    font-size: 13.5px !important;
    transition: transform 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease !important;
}

[data-testid="stSidebar"] [data-testid="stButton"] button[kind="secondary"],
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button[kind="secondary"] {
    background: var(--nav-sec-bg) !important;
    border: 1px solid var(--nav-sec-border) !important;
    color: var(--nav-sec-text) !important;
}

[data-testid="stSidebar"] [data-testid="stButton"] button[kind="secondary"]:hover,
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button[kind="secondary"]:hover {
    transform: translateX(4px);
    border-color: #38BDF8 !important;
    color: var(--nav-sec-hover-text) !important;
    background: var(--nav-sec-hover-bg) !important;
}

[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"],
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button[kind="primary"] {
    background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%) !important;
    border: 1px solid #38BDF8 !important;
    border-left: 4px solid #38BDF8 !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.35) !important;
}

[data-testid="stFormSubmitButton"] button,
[data-testid="stFormSubmitButton"] button[kind="primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: linear-gradient(90deg, #4F46E5 0%, #0EA5E9 55%, #14B8A6 100%) !important;
    border: none !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
    border-radius: 10px !important;
    box-shadow: 0 6px 18px rgba(79, 70, 229, 0.35) !important;
    transition: transform 0.15s ease, filter 0.15s ease !important;
}
[data-testid="stFormSubmitButton"] button:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
}

@media (max-width: 900px) {
    [data-testid="column"] {
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }
}
"""


def get_theme() -> str:
    """Return the active UI theme ('dark' or 'light')."""
    if st.session_state.get("theme_light_toggle", False):
        return "light"
    return st.session_state.get("ui_theme", "dark")


def configure_chart(chart: Any, height: int = 280) -> Any:
    """Apply the active SAMHITA-AI dark or light theme to Altair charts."""
    is_light = get_theme() == "light"
    view_fill = "#FFFFFF" if is_light else "#0F172A"
    label_color = "#475569" if is_light else "#94A3B8"
    title_color = "#0F172A" if is_light else "#F1F5F9"
    grid_color = "#E2E8F0" if is_light else "#334155"
    domain_color = "#CBD5E1" if is_light else "#475569"
    legend_label = "#334155" if is_light else "#CBD5E1"
    legend_fill = "#F8FAFC" if is_light else "#1E293B"
    legend_stroke = "#CBD5E1" if is_light else "#334155"
    chart_title = "#0F172A" if is_light else "#F8FAFC"

    return (
        chart.properties(height=height)
        .configure_view(stroke=None, fill=view_fill)
        .configure_axis(
            labelColor=label_color,
            titleColor=title_color,
            gridColor=grid_color,
            domainColor=domain_color,
            tickColor=domain_color,
            labelFontSize=11,
            titleFontSize=12,
        )
        .configure_legend(
            labelColor=legend_label,
            titleColor=title_color,
            fillColor=legend_fill,
            strokeColor=legend_stroke,
            padding=8,
            cornerRadius=6,
        )
        .configure_title(
            color=chart_title,
            fontSize=13,
            fontWeight="bold",
        )
    )


def inject_styles() -> None:
    """Inject custom responsive CSS design tokens for dark or light theme into Streamlit."""
    theme = get_theme()
    tokens = _LIGHT_TOKENS if theme == "light" else _DARK_TOKENS
    light_overrides = _LIGHT_STREAMLIT_OVERRIDES if theme == "light" else ""
    css = f"<style>\n:root {{\n{tokens}\n}}\n{_BASE_CSS}\n{light_overrides}\n</style>"
    st.markdown(css, unsafe_allow_html=True)
