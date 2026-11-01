import html
from typing import Any


def card(content: str, title: str = "", subtitle: str = "") -> str:
    """Render an HTML surface card container with optional title and subtitle."""
    title_html = (
        f'<div style="font-weight:700;font-size:16px;margin-bottom:4px;color:#FFFFFF;">'
        f"{html.escape(title)}</div>"
        if title
        else ""
    )
    sub_html = (
        f'<div style="font-size:12px;color:#94A3B8;margin-bottom:12px;">'
        f"{html.escape(subtitle)}</div>"
        if subtitle
        else ""
    )
    return (
        f'<div class="ui-card">'
        f"{title_html}{sub_html}<div style=\"color:#E2E8F0;line-height:1.6;\">{content}</div>"
        f"</div>"
    )


def chip(label: str, variant: str = "default", tooltip: str = "") -> str:
    """Render an HTML status chip or badge with variant styling and optional tooltip."""
    cls_map = {
        "local": "badge badge-local",
        "peer": "badge badge-peer",
        "public": "badge badge-public",
        "warn": "badge badge-warn",
        "alg": "badge badge-alg",
        "default": "badge",
    }
    cls = cls_map.get(variant, "badge")
    title_attr = f' title="{html.escape(tooltip)}"' if tooltip else ""
    return f'<span class="{cls}"{title_attr}>{html.escape(label)}</span>'


def stat(label: str, value: Any, sublabel: str = "") -> str:
    """Render a compact KPI stat tile with value, label, and secondary context."""
    val_str = html.escape(str(value) if value is not None else "0")
    lbl_str = html.escape(str(label) if label else "")
    sub_html = (
        f'<div style="font-size:11px;color:#94A3B8;margin-top:2px;">{html.escape(sublabel)}</div>'
        if sublabel
        else ""
    )
    return (
        f'<div class="ui-card" style="padding:14px;text-align:left;">'
        f'<div style="font-size:11px;color:#94A3B8;font-weight:600;letter-spacing:0.04em;text-transform:uppercase;">{lbl_str}</div>'
        f'<div style="font-size:24px;font-weight:800;color:#F8FAFC;margin-top:2px;">{val_str}</div>'
        f"{sub_html}"
        f"</div>"
    )


def step_row(icon: str, action: str, result: str, ms: Any = "") -> str:
    """Render a horizontal agent execution step row showing action, result chip, and latency."""
    ms_text = f"{ms}ms" if isinstance(ms, (int, float)) and ms != "" else str(ms)
    ms_html = (
        f'<span style="font-size:11px;color:#94A3B8;margin-left:auto;">{html.escape(ms_text)}</span>'
        if ms_text
        else ""
    )
    return (
        f'<div style="display:flex;align-items:center;padding:7px 0;border-bottom:1px solid #2B354C;font-size:13px;">'
        f'<span style="margin-right:8px;font-size:14px;">{icon}</span>'
        f'<span style="font-weight:600;margin-right:8px;color:#F8FAFC;">{html.escape(action)}</span>'
        f'<span class="badge" style="font-size:11px;color:#E2E8F0;">{html.escape(result)}</span>'
        f"{ms_html}"
        f"</div>"
    )


def banner(text: str, variant: str = "info") -> str:
    """Render a persistent or dismissable banner bar for compliance or system notices."""
    border_color = "#3B82F6" if variant == "info" else "#F59E0B"
    bg_color = "#172554" if variant == "info" else "#451A03"
    text_color = "#BFDBFE" if variant == "info" else "#FDE68A"
    return (
        f'<div class="ui-banner" style="background:{bg_color} !important;border-left:4px solid {border_color} !important;color:{text_color} !important;">'
        f"{html.escape(text)}"
        f"</div>"
    )


def empty_state(icon: str = "ℹ️", title: str = "No data", hint: str = "") -> str:
    """Render a clean centered empty-state placeholder container."""
    icon_str = icon or "ℹ️"
    title_str = html.escape(title or "No data")
    hint_html = (
        f'<div class="empty-state-hint">{html.escape(hint)}</div>' if hint else ""
    )
    return (
        f'<div class="empty-state">'
        f'<div class="empty-state-icon">{icon_str}</div>'
        f'<div class="empty-state-title">{title_str}</div>'
        f"{hint_html}"
        f"</div>"
    )
