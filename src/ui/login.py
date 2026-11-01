import time
from typing import Optional
import streamlit as st
import config
from src.node.node import get_node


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
            '<div class="ui-card" style="padding:24px;text-align:center;">'
            '<div class="title-gradient" style="font-size:28px;margin-bottom:4px;">SAMHITA-AI</div>'
            "<div style=\"font-size:13px;color:#94A3B8;margin-bottom:14px;font-weight:500;\">Doctor's and Clinical Support System</div>"
            '<div style="font-size:15px;font-weight:600;margin-bottom:6px;color:#F8FAFC;">Hospital Node Login</div>'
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
            st.error(
                f"Node is locked due to repeated failed attempts.{wait_msg}"
            )
            return None

        hospital_has_code = node.has_login_code()

        if not hospital_has_code:
            st.info(
                f"No passcode set for {selected_hospital}. Please establish an initial access code."
            )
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

            if st.button("Set Code & Log In", key="btn_set_login_code"):
                if len(new_code) < config.LOGIN_MIN_LEN:
                    st.error(
                        f"Login code must be at least {config.LOGIN_MIN_LEN} characters long."
                    )
                elif new_code != confirm_code:
                    st.error("Login codes do not match.")
                else:
                    success = node.set_login_code(new_code)
                    if success:
                        _, token = node.authenticate(new_code)
                        st.session_state["auth"] = {
                            "hospital": selected_hospital,
                            "token": token,
                            "last_active": time.time(),
                        }
                        st.success(f"Access granted for {selected_hospital}.")
                        st.rerun()
                    else:
                        st.error("Failed to set access code. Please try again.")
        else:
            code = st.text_input(
                "Enter LOGIN CODE",
                type="password",
                key="login_existing_code",
            )
            if st.button("Login", key="btn_submit_login"):
                if not code:
                    st.error("Please enter your login code.")
                else:
                    is_valid, token = node.authenticate(code)
                    if is_valid:
                        st.session_state["auth"] = {
                            "hospital": selected_hospital,
                            "token": token,
                            "last_active": time.time(),
                        }
                        st.success(f"Access granted for {selected_hospital}.")
                        st.rerun()
                    else:
                        st.error("Invalid code")

    return None
