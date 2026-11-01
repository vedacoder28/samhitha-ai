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

.main .block-container {
    max-width: 1280px;
    padding-top: 1.5rem;
    padding-bottom: 3rem;
}

#MainMenu, footer, header {
    visibility: hidden;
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
