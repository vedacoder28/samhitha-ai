from typing import Any
import streamlit as st
from src.ui.components import step_row


def render_agent_trace(
    steps: list[dict[str, Any]],
    label: str | None = None,
    expanded: bool = False,
) -> None:
    """Render an agent execution trace inside an st.status container with real latency timings."""
    if not steps:
        return

    total_ms = sum(
        int(s.get("ms", 0))
        for s in steps
        if isinstance(s.get("ms"), (int, float))
    )
    n_steps = len(steps)
    status_label = (
        label
        if label
        else f"{n_steps} tools · {total_ms / 1000.0:.2f} s"
    )

    with st.status(status_label, expanded=expanded) as status_box:
        for s in steps:
            icon = s.get("icon", "⚙️")
            action = s.get("action", s.get("tool", "step"))
            result = s.get("result", s.get("result_summary", "completed"))
            ms = s.get("ms", s.get("latency_ms", ""))

            st.markdown(
                step_row(icon=icon, action=action, result=result, ms=ms),
                unsafe_allow_html=True,
            )

            # Optional detailed payload inspect
            if s.get("details"):
                with st.expander(f"Details: {action}", expanded=False):
                    st.json(s["details"])

        status_box.update(label=status_label, state="complete")
