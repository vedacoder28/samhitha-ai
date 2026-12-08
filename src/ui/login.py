import html
import time
from typing import Optional
import streamlit as st
import streamlit.components.v1 as components
import config
from src.node.node import get_node


def _play_access_granted_motion(hospital: str) -> None:
    """Display an animated cryptographic node-unlock 'ACCESS GRANTED' motion card."""
    hosp_esc = html.escape(hospital)
    slot = st.empty()
    with slot.container():
        components.html(
            f"""
            <!DOCTYPE html>
            <html>
            <head>
            <style>
              body {{
                margin: 0;
                padding: 0;
                background: transparent;
                font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
                color: #F8FAFC;
              }}
              .vault {{
                background: radial-gradient(circle at top center, rgba(16, 185, 129, 0.18), #131824 68%);
                border: 1px solid #10B981;
                border-radius: 16px;
                padding: 22px 20px;
                text-align: center;
                box-shadow: 0 0 32px rgba(16, 185, 129, 0.25);
                animation: cardPop 0.45s cubic-bezier(0.16, 1, 0.3, 1) both;
              }}
              @keyframes cardPop {{
                from {{ opacity: 0; transform: scale(0.92) translateY(10px); }}
                to {{ opacity: 1; transform: scale(1) translateY(0); }}
              }}
              .ring-circle {{
                stroke-dasharray: 180;
                stroke-dashoffset: 180;
                animation: drawStroke 0.65s ease-out forwards;
              }}
              .check-path {{
                stroke-dasharray: 45;
                stroke-dashoffset: 45;
                animation: drawStroke 0.4s 0.35s ease-out forwards;
              }}
              @keyframes drawStroke {{
                to {{ stroke-dashoffset: 0; }}
              }}
              .granted-title {{
                margin-top: 10px;
                font-size: 20px;
                font-weight: 800;
                letter-spacing: 0.1em;
                color: #34D399;
                animation: fadeInUp 0.35s 0.2s both;
              }}
              .hosp-sub {{
                font-size: 13px;
                font-weight: 600;
                color: #E2E8F0;
                margin-top: 4px;
                animation: fadeInUp 0.35s 0.3s both;
              }}
              .steps {{
                display: flex;
                justify-content: center;
                gap: 10px;
                flex-wrap: wrap;
                margin-top: 14px;
                font-size: 11px;
              }}
              .step-pill {{
                background: rgba(6, 78, 59, 0.65);
                color: #6EE7B7;
                border: 1px solid #059669;
                padding: 4px 10px;
                border-radius: 999px;
                opacity: 0;
                animation: fadeInUp 0.3s forwards;
              }}
              .s1 {{ animation-delay: 0.25s; }}
              .s2 {{ animation-delay: 0.48s; }}
              .s3 {{ animation-delay: 0.72s; }}
              .bar-track {{
                margin-top: 16px;
                height: 5px;
                width: 100%;
                background: #1E293B;
                border-radius: 999px;
                overflow: hidden;
              }}
              .bar-fill {{
                height: 100%;
                width: 0%;
                background: linear-gradient(90deg, #10B981, #38BDF8);
                animation: fillBar 1.15s 0.1s cubic-bezier(0.22, 1, 0.36, 1) forwards;
              }}
              @keyframes fillBar {{
                to {{ width: 100%; }}
              }}
              @keyframes fadeInUp {{
                from {{ opacity: 0; transform: translateY(6px); }}
                to {{ opacity: 1; transform: translateY(0); }}
              }}
            </style>
            </head>
            <body>
              <div class="vault">
                <svg width="64" height="64" viewBox="0 0 64 64">
                  <circle cx="32" cy="32" r="28" fill="rgba(16, 185, 129, 0.1)" stroke="#10B981" stroke-width="3" class="ring-circle"/>
                  <path d="M20 33 L28 41 L45 23" fill="none" stroke="#34D399" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" class="check-path"/>
                </svg>
                <div class="granted-title">ACCESS GRANTED</div>
                <div class="hosp-sub">🏥 {hosp_esc}</div>
                <div class="steps">
                  <span class="step-pill s1">✓ Scrypt Hash Verified</span>
                  <span class="step-pill s2">✓ Node Keypair Unlocked</span>
                  <span class="step-pill s3">✓ Zero-PHI Session Ready</span>
                </div>
                <div class="bar-track"><div class="bar-fill"></div></div>
              </div>
            </body>
            </html>
            """,
            height=235,
            scrolling=False,
        )
    time.sleep(1.35)


def require_login() -> Optional[str]:
    """Enforce authentication check and render hospital login card if unauthenticated."""
    now = time.time()
    auth_state = st.session_state.get("auth")

    # Check session expiration
    if auth_state and isinstance(auth_state, dict):
        last_active = auth_state.get("last_active", 0)
        idle_limit = config.SESSION_IDLE_MIN * 60
        hosp = auth_state.get("hospital")
        tok = auth_state.get("token")

        node = get_node(hosp) if hosp else None

        if (now - last_active) > idle_limit or not node or not node.validate_session(tok):
            st.session_state.pop("auth", None)
            st.warning("Session expired or invalid. Please log in again.")
            auth_state = None
        else:
            # Refresh active timestamp
            auth_state["last_active"] = now
            return hosp

    # Render login interface in a centered layout
    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.markdown(
            '<div class="ui-card motion-enter" style="padding:24px;text-align:center;">'
            '<div class="title-gradient" style="font-size:28px;margin-bottom:4px;">SAMHITA-AI</div>'
            "<div style=\"font-size:13px;color:#94A3B8;margin-bottom:14px;font-weight:500;\">Doctor's and Clinical Support System</div>"
            '<div style="font-size:15px;font-weight:600;margin-bottom:6px;color:#F8FAFC;">'
            '<span class="live-dot"></span>Hospital Node Login</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        selected_hospital = st.selectbox(
            "SELECT HOSPITAL",
            options=config.HOSPITALS,
            key="login_hospital_select",
        )

        node = get_node(selected_hospital)
        locked = node.is_locked_out()
        if locked:
            rem = node.lockout_remaining_seconds()
            wait_msg = f" Please wait {rem} seconds before trying again." if rem else " Please wait before trying again."
            st.markdown(
                f'<div class="ui-banner motion-shake" style="background:#450A0A !important;border-left:4px solid #EF4444 !important;color:#FCA5A5 !important;">'
                f"🔒 Node is locked due to repeated failed attempts.{html.escape(wait_msg)}"
                f"</div>",
                unsafe_allow_html=True,
            )
            return None

        hospital_has_code = node.has_login_code()

        if not hospital_has_code:
            st.info(
                f"No passcode set for {selected_hospital}. Please establish an initial access code."
            )
            with st.form("login_setup_form", clear_on_submit=False):
                new_code = st.text_input(
                    "Establish Login Code (min 8 chars)",
                    type="password",
                    key="login_new_code",
                )
                confirm_code = st.text_input(
                    "Confirm Login Code",
                    type="password",
                    key="login_confirm_code",
                )
                setup_submitted = st.form_submit_button(
                    "🔐 Set Code & Log In",
                    type="primary",
                    use_container_width=True,
                )

            if setup_submitted:
                if len(new_code) < config.LOGIN_MIN_LEN:
                    st.markdown(
                        f'<div class="ui-banner motion-shake" style="background:#450A0A !important;border-left:4px solid #EF4444 !important;color:#FCA5A5 !important;">'
                        f"Login code must be at least {config.LOGIN_MIN_LEN} characters long."
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                elif new_code != confirm_code:
                    st.markdown(
                        '<div class="ui-banner motion-shake" style="background:#450A0A !important;border-left:4px solid #EF4444 !important;color:#FCA5A5 !important;">'
                        "Login codes do not match."
                        "</div>",
                        unsafe_allow_html=True,
                    )
                else:
                    success = node.set_login_code(new_code)
                    if success:
                        _, token = node.authenticate(new_code)
                        st.session_state["auth"] = {
                            "hospital": selected_hospital,
                            "token": token,
                            "last_active": time.time(),
                        }
                        st.session_state["just_logged_in"] = selected_hospital
                        _play_access_granted_motion(selected_hospital)
                        st.rerun()
                    else:
                        st.error("Failed to set access code. Please try again.")
        else:
            with st.form("login_auth_form", clear_on_submit=False):
                code = st.text_input(
                    "Enter LOGIN CODE (Press Enter or click Login)",
                    type="password",
                    key="login_existing_code",
                )
                login_submitted = st.form_submit_button(
                    "🔓 Login",
                    type="primary",
                    use_container_width=True,
                )

            if login_submitted:
                if not code:
                    st.markdown(
                        '<div class="ui-banner motion-shake" style="background:#450A0A !important;border-left:4px solid #EF4444 !important;color:#FCA5A5 !important;">'
                        "Please enter your login code."
                        "</div>",
                        unsafe_allow_html=True,
                    )
                else:
                    is_valid, token = node.authenticate(code)
                    if is_valid:
                        st.session_state["auth"] = {
                            "hospital": selected_hospital,
                            "token": token,
                            "last_active": time.time(),
                        }
                        st.session_state["just_logged_in"] = selected_hospital
                        _play_access_granted_motion(selected_hospital)
                        st.rerun()
                    else:
                        st.markdown(
                            '<div class="ui-banner motion-shake" style="background:#450A0A !important;border-left:4px solid #EF4444 !important;color:#FCA5A5 !important;">'
                            "❌ Invalid code — authentication denied."
                            "</div>",
                            unsafe_allow_html=True,
                        )

    return None
