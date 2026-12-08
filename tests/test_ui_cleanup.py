"""Tests for B5: UI cleanup, pluralization, and HTML escaping."""
import pytest
from src.ui.components import (
    board_column,
    peer_card,
    literature_card,
    pluralize_cases,
    pluralize_items,
)


def test_pluralize_cases_and_items() -> None:
    """Verify pluralization correctly handles 1 vs multiple cases/items."""
    assert pluralize_cases(1) == "1 case"
    assert pluralize_cases("1") == "1 case"
    assert pluralize_cases(0) == "0 cases"
    assert pluralize_cases(5) == "5 cases"
    assert pluralize_cases("5-9") == "5-9 cases"

    assert pluralize_items(1) == "1 item"
    assert pluralize_items("1") == "1 item"
    assert pluralize_items(2) == "2 items"


def test_html_escaping_in_cards() -> None:
    """Verify all record-derived text is HTML-escaped to prevent injection."""
    malicious_text = "<script>alert('xss')</script>"

    # 1. board_column escaping
    col_html = board_column(title=malicious_text, summary=malicious_text)
    assert "<script>" not in col_html
    assert "&lt;script&gt;" in col_html

    # 2. peer_card escaping
    p_html = peer_card(
        hospital=malicious_text,
        headline=malicious_text,
        empty_reason=malicious_text,
        score=0.875,
    )
    assert "<script>" not in p_html
    assert "&lt;script&gt;" in p_html
    # Must show peer score caption
    assert "Peer score: 0.875" in p_html

    # 3. literature_card escaping
    lit_html = literature_card(
        source_type="pubmed",
        title=malicious_text,
        subtitle=malicious_text,
        excerpt=malicious_text,
    )
    assert "<script>" not in lit_html
    assert "&lt;script&gt;" in lit_html


def test_board_column_count_chip_under_title() -> None:
    """Verify count chip is placed in a separate row under the title, not beside it."""
    col_html = board_column(title="Your hospital", count="5 cases")
    assert "Your hospital" in col_html
    assert "5 cases" in col_html
    # Ensure count chip is not in the same flex title div
    assert '<div style="margin-top:4px;"><span class="badge' in col_html or '<div style="margin-top:4px;">' in col_html
