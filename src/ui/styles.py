import streamlit as st

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg: #0E1117;
    --surface: #181E2C;
    --border: #2B354C;
    --text: #F8FAFC;
    --muted: #94A3B8;
    --primary: #60A5FA;
    --local: #60A5FA;
    --peer: #34D399;
    --public: #A78BFA;
    --warn: #FBBF24;
    --danger: #F87171;
    --radius: 14px;
    --shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
}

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
    background: linear-gradient(135deg, #60A5FA 0%, #A78BFA 50%, #38BDF8 100%) !important;
    -webkit-background-clip: text !important;
    -webkit-text-fill-color: transparent !important;
    margin-bottom: 4px;
    letter-spacing: -0.02em;
}

.section-heading {
    font-size: 18px;
    font-weight: 700;
    line-height: 1.3;
    color: #F8FAFC !important;
    margin-top: 18px;
    margin-bottom: 10px;
    letter-spacing: -0.01em;
}

.caption-muted {
    font-size: 12px;
    font-weight: 400;
    color: #94A3B8 !important;
}

.ui-card {
    background: #181E2C !important;
    border: 1px solid #2B354C !important;
    border-radius: var(--radius);
    padding: 18px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.25);
    margin-bottom: 14px;
    color: #F1F5F9 !important;
}

.ui-card div, .ui-card p, .ui-card li, .ui-card span {
    color: #E2E8F0 !important;
    line-height: 1.5;
}

.ui-card b, .ui-card strong, .ui-card h1, .ui-card h2, .ui-card h3 {
    color: #FFFFFF !important;
}

.ui-banner {
    background: #172554 !important;
    border-left: 4px solid #3B82F6 !important;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
    color: #BFDBFE !important;
    margin-bottom: 16px;
}

.badge {
    display: inline-flex;
    align-items: center;
    padding: 3px 10px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 500;
    background: #1E293B;
    color: #E2E8F0 !important;
    border: 1px solid #334155;
    margin-right: 4px;
}

.badge-local {
    background: #1E3A5F !important;
    color: #93C5FD !important;
    border: 1px solid #2563EB !important;
}

.badge-peer {
    background: #064E3B !important;
    color: #6EE7B7 !important;
    border: 1px solid #059669 !important;
}

.badge-public {
    background: #3B1D5F !important;
    color: #D8B4FE !important;
    border: 1px solid #7C3AED !important;
}

.badge-warn {
    background: #451A03 !important;
    color: #FCD34D !important;
    border: 1px solid #D97706 !important;
}

.badge-alg {
    background: #312E81 !important;
    color: #C7D2FE !important;
    border: 1px solid #4F46E5 !important;
}

.redact {
    background-color: #713F12 !important;
    color: #FEF08A !important;
    font-family: monospace;
    padding: 2px 6px;
    border-radius: 4px;
    font-weight: 700;
    border: 1px solid #A16207 !important;
}

.deid-preview-box {
    background: #131722 !important;
    border: 1px solid #2B354C !important;
    color: #F1F5F9 !important;
}

.deid-preview-box * {
    color: #E2E8F0 !important;
}

.deid-preview-box h1, .deid-preview-box h2, .deid-preview-box h3, .deid-preview-box h4, .deid-preview-box b, .deid-preview-box strong {
    color: #FFFFFF !important;
}

.deid-preview-box p, .deid-preview-box li {
    color: #E2E8F0 !important;
}

.deid-preview-box .redact {
    background-color: #713F12 !important;
    color: #FEF08A !important;
    border: 1px solid #A16207 !important;
}

.empty-state {
    text-align: center;
    padding: 32px 16px;
    background: #181E2C !important;
    border: 1px dashed #334155 !important;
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
    color: #F8FAFC !important;
    margin-bottom: 4px;
}

.empty-state-hint {
    font-size: 13px;
    color: #94A3B8 !important;
}

/* Three-Panel Response Board */
.board-col {
    background: #181E2C;
    border: 1px solid #2B354C;
    border-radius: var(--radius);
    padding: 16px;
    height: 100%;
    min-height: 280px;
    display: flex;
    flex-direction: column;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.25);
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
    background: #1E3A5F !important;
    color: #93C5FD !important;
    border: 1px solid #2563EB !important;
}

.badge-green {
    background: #064E3B !important;
    color: #6EE7B7 !important;
    border: 1px solid #059669 !important;
}

.badge-purple {
    background: #3B1D5F !important;
    color: #D8B4FE !important;
    border: 1px solid #7C3AED !important;
}

.peer-card, .lit-card {
    background: #181E2C;
    border: 1px solid #2B354C;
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
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.45);
}

.badge {
    transition: transform 0.15s ease, filter 0.15s ease;
}

.badge:hover {
    transform: scale(1.03);
    filter: brightness(1.1);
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

/* Smooth Tab & Segmented Control transitions */
[data-baseweb="tab-list"] button {
    transition: color 0.18s ease, background-color 0.18s ease, transform 0.15s ease !important;
}
[data-baseweb="tab-list"] button:hover {
    transform: translateY(-1px);
}

/* Always-visible Left Vertical Navigation Rail + Sidebar Nav */
[data-testid="stVerticalBlock"]:has(.left-nav-marker) {
    background: #131824 !important;
    border: 1px solid #2B354C !important;
    border-radius: 14px !important;
    padding: 14px 12px !important;
    box-shadow: 0 6px 22px rgba(0, 0, 0, 0.32) !important;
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
    background: #181E2C !important;
    border: 1px solid #242E42 !important;
    color: #CBD5E1 !important;
}

[data-testid="stSidebar"] [data-testid="stButton"] button[kind="secondary"]:hover,
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button[kind="secondary"]:hover {
    transform: translateX(4px);
    border-color: #38BDF8 !important;
    color: #FFFFFF !important;
    background: #1E293B !important;
}

[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"],
[data-testid="stVerticalBlock"]:has(.left-nav-marker) [data-testid="stButton"] button[kind="primary"] {
    background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%) !important;
    border: 1px solid #38BDF8 !important;
    border-left: 4px solid #38BDF8 !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.35) !important;
}

@media (max-width: 900px) {
    [data-testid="column"] {
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }
}
</style>
"""


def inject_styles() -> None:
    """Inject custom responsive CSS design tokens, typography, and badges into Streamlit."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
