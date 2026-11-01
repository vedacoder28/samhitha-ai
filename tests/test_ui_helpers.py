import pytest
from src.ui.components import banner, card, chip, empty_state, stat, step_row
from src.ui.styles import CUSTOM_CSS, inject_styles


def test_card_rendering_and_escaping() -> None:
    """Verify card helper produces valid HTML structure with proper escaping."""
    html_out = card(content="<b>Content</b>", title="Card <Title>", subtitle="Sub & Title")
    assert '<div class="ui-card">' in html_out
    assert "Card &lt;Title&gt;" in html_out
    assert "Sub &amp; Title" in html_out
    assert "<b>Content</b>" in html_out

    # Empty inputs must not fail
    empty_out = card("")
    assert '<div class="ui-card">' in empty_out


def test_chip_variants_and_tooltips() -> None:
    """Verify chip renders appropriate variant CSS classes and tooltips."""
    c_local = chip("Local Case", variant="local")
    assert "badge badge-local" in c_local
    assert "Local Case" in c_local

    c_peer = chip("Peer Hospital", variant="peer")
    assert "badge badge-peer" in c_peer

    c_public = chip("PubMed", variant="public")
    assert "badge badge-public" in c_public

    c_warn = chip("Blocked", variant="warn")
    assert "badge badge-warn" in c_warn

    c_alg = chip("Algorithm", variant="alg")
    assert "badge badge-alg" in c_alg

    c_tip = chip("With Tooltip", tooltip="Explanation text")
    assert 'title="Explanation text"' in c_tip


def test_stat_tile_rendering() -> None:
    """Verify KPI stat tiles handle numeric and None values cleanly."""
    s_num = stat("Recovered", 42, sublabel="95% rate")
    assert "Recovered" in s_num
    assert "42" in s_num
    assert "95% rate" in s_num

    s_none = stat("Empty", None)
    assert "Empty" in s_none
    assert "0" in s_none


def test_step_row_formatting() -> None:
    """Verify step_row renders icon, action, result, and latency correctly."""
    row = step_row(icon="💾", action="Save Record", result="Saved v1", ms=45)
    assert "💾" in row
    assert "Save Record" in row
    assert "Saved v1" in row
    assert "45ms" in row

    row_empty_ms = step_row(icon="⚙️", action="No Latency", result="ok")
    assert "No Latency" in row_empty_ms


def test_banner_and_empty_state() -> None:
    """Verify persistent banners and empty states render friendly cards."""
    b_info = banner("Compliance Notice", variant="info")
    assert "ui-banner" in b_info
    assert "Compliance Notice" in b_info

    b_warn = banner("Warning Notice", variant="warn")
    assert "ui-banner" in b_warn

    es = empty_state(icon="🔒", title="No Vault Cases", hint="Add patients in Tab 2")
    assert "empty-state" in es
    assert "🔒" in es
    assert "No Vault Cases" in es
    assert "Add patients in Tab 2" in es


def test_styles_token_integrity() -> None:
    """Verify CSS token palette defines all required system colors and badges."""
    required_tokens = [
        "--bg:",
        "--surface:",
        "--border:",
        "--text:",
        "--muted:",
        "--primary:",
        "--local:",
        "--peer:",
        "--public:",
        "--warn:",
        "--danger:",
        "--radius:",
        "--shadow:",
        ".badge",
        ".badge-warn",
        ".badge-alg",
        ".redact",
    ]
    for token in required_tokens:
        assert token in CUSTOM_CSS
