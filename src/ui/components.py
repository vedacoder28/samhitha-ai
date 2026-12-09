import html
from typing import Any, Optional

import config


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


def pluralize_cases(n: Any) -> str:
    """Format case count with proper English pluralization."""
    s = str(n).strip()
    return f"{s} case" if s == "1" else f"{s} cases"


def pluralize_items(n: Any) -> str:
    """Format item count with proper English pluralization."""
    s = str(n).strip()
    return f"{s} item" if s == "1" else f"{s} items"


def board_column(
    title: str = "",
    icon: str = "",
    accent: str = "blue",
    count: str = "",
    summary: str = "",
    body_html: str = "",
) -> str:
    """Render an HTML column card container for the three-panel response board with count under title."""
    accent_clean = html.escape(str(accent or "blue").lower())
    accent_class = f"accent-{accent_clean}"
    title_esc = html.escape(str(title or ""))
    icon_esc = html.escape(str(icon or ""))
    count_chip = (
        f'<span class="badge badge-{accent_clean}" style="font-size:11px;font-weight:600;">{html.escape(str(count))}</span>'
        if count
        else ""
    )
    summary_html = (
        f'<div style="font-size:12px;color:#94A3B8;margin-top:4px;">{html.escape(str(summary))}</div>'
        if summary
        else ""
    )
    return (
        f'<div class="board-col {accent_class}">'
        f'<div class="board-col-header" style="margin-bottom:8px;">'
        f'<div style="display:flex;align-items:center;gap:6px;">'
        f'<span style="font-size:18px;">{icon_esc}</span>'
        f'<span style="font-weight:700;font-size:15px;color:#F8FAFC;">{title_esc}</span>'
        f"</div>"
        f'<div style="margin-top:4px;">{count_chip}</div>'
        f"</div>"
        f"{summary_html}"
        f'<div class="board-col-body" style="margin-top:12px;">'
        f"{body_html or ''}"
        f"</div>"
        f"</div>"
    )


def peer_card(
    hospital: str = "",
    rank: Optional[int] = None,
    score: Optional[float] = None,
    eligible: bool = True,
    headline: str = "",
    treatment_rows: Optional[list[Any]] = None,
    tag: str = "",
    empty_reason: Optional[str] = None,
) -> str:
    """Render an HTML card for a collaborating peer hospital with small peer score caption."""
    hosp_name = html.escape(str(hospital or "Collaborating Hospital"))
    headline_clean = html.escape(str(headline or "")).replace("Suppressed", "withheld")
    tag_chip = chip(html.escape(tag), variant="peer") if tag else ""
    score_caption = (
        f'<div style="font-size:11px;color:#94A3B8;margin-top:2px;">Peer score: {score:.3f}</div>'
        if isinstance(score, (int, float))
        else ""
    )

    if not eligible:
        reason_text = html.escape(str(empty_reason or f"Insufficient cohort (<{config.K_MIN_SHARE})"))
        return (
            f'<div class="peer-card peer-card-ineligible" style="opacity:0.65;border:1px dashed #475569;background:#131722;padding:12px;border-radius:8px;margin-bottom:10px;">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">'
            f'<span style="font-weight:600;color:#94A3B8;font-size:14px;">{hosp_name}</span>'
            f'<span class="badge badge-warn" style="font-size:11px;">Insufficient cohort (&lt;{config.K_MIN_SHARE})</span>'
            f'</div>'
            f'{score_caption}'
            f'<div style="font-size:12px;color:#64748B;">{reason_text}</div>'
            f'</div>'
        )

    rank_badge = (
        f'<span class="badge badge-peer" style="font-size:11px;font-weight:700;">#{rank}</span>'
        if rank is not None
        else ""
    )

    rows_html = ""
    if treatment_rows:
        rows_str = ""
        for tr in treatment_rows:
            if isinstance(tr, (list, tuple)) and len(tr) >= 3:
                drug = tr[0]
                cases = tr[1]
                imp = str(tr[2]).replace("Suppressed", "withheld")
            elif isinstance(tr, dict):
                drug = tr.get("drug", "")
                cases = tr.get("cases", "")
                imp = str(tr.get("improved") or tr.get("rate_band", "")).replace("Suppressed", "withheld")
            else:
                continue
            rows_str += (
                f'<tr style="border-bottom:1px solid #1E293B;font-size:12px;">'
                f'<td style="padding:4px 6px;color:#F1F5F9;">{html.escape(str(drug))}</td>'
                f'<td style="padding:4px 6px;color:#94A3B8;">{html.escape(str(cases))}</td>'
                f'<td style="padding:4px 6px;color:#34D399;">{html.escape(str(imp))}</td>'
                f'</tr>'
            )
        if rows_str:
            rows_html = (
                f'<table style="width:100%;border-collapse:collapse;margin-top:8px;">'
                f'<thead><tr style="font-size:11px;color:#94A3B8;text-align:left;border-bottom:1px solid #334155;">'
                f'<th style="padding:4px 6px;">Drug</th><th style="padding:4px 6px;">Cases</th><th style="padding:4px 6px;">Outcome</th>'
                f'</tr></thead><tbody>{rows_str}</tbody></table>'
            )

    return (
        f'<div class="peer-card" style="background:#181E2C;border:1px solid #2B354C;border-radius:8px;padding:12px;margin-bottom:10px;">'
        f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">'
        f'<div style="display:flex;align-items:center;gap:6px;">'
        f'{rank_badge}'
        f'<span style="font-weight:700;color:#F8FAFC;font-size:14px;">{hosp_name}</span>'
        f'</div>'
        f'</div>'
        f'{score_caption}'
        f'<div style="font-size:12px;color:#CBD5E1;line-height:1.4;margin:6px 0;">{headline_clean}</div>'
        f'{rows_html}'
        f'<div style="margin-top:8px;">{tag_chip}</div>'
        f'</div>'
    )


def literature_card(
    source_type: str = "pubmed",
    title: str = "",
    subtitle: str = "",
    excerpt: str = "",
    tag: str = "",
    url: str = "",
) -> str:
    """Render an HTML card for public medical literature (PubMed or MedQuAD)."""
    stype_lbl = "PubMed" if str(source_type or "").lower() == "pubmed" else "MedQuAD"
    stype_chip = chip(stype_lbl, variant="public")
    tag_chip = chip(tag, variant="public") if tag else ""
    title_esc = html.escape(str(title or "Reference Document"))

    title_html = (
        f'<a href="{html.escape(str(url))}" target="_blank" style="color:#A78BFA;text-decoration:none;font-weight:600;font-size:13px;line-height:1.4;">{title_esc} ↗</a>'
        if url
        else f'<span style="color:#F8FAFC;font-weight:600;font-size:13px;line-height:1.4;">{title_esc}</span>'
    )
    sub_html = (
        f'<div style="font-size:11px;color:#94A3B8;margin-top:2px;">{html.escape(str(subtitle))}</div>'
        if subtitle
        else ""
    )
    excerpt_clean = html.escape(str(excerpt or "")[:300])
    excerpt_html = (
        f'<div style="font-size:12px;color:#CBD5E1;line-height:1.4;margin-top:6px;">{excerpt_clean}</div>'
        if excerpt_clean
        else ""
    )

    return (
        f'<div class="lit-card" style="background:#181E2C;border:1px solid #2B354C;border-radius:8px;padding:12px;margin-bottom:10px;">'
        f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">'
        f'{stype_chip}'
        f'{tag_chip}'
        f'</div>'
        f'<div style="margin-top:4px;">{title_html}</div>'
        f'{sub_html}'
        f'{excerpt_html}'
        f'</div>'
    )
