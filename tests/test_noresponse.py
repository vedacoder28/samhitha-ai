import pathlib
from unittest.mock import patch
import config
import pytest
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState
from src.central.public.pubmed import PubmedDoc


def test_empty_nodes_and_empty_public_yields_no_response(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify that when no cases exist and public search returns nothing, status is no_response."""
    state = ConversationState()

    # Updated query to recognized concept 'chronic stable angina' per R1 Task 6 so it proceeds to public retrieval.
    with patch("src.central.chat.tools.search_public") as mock_search_public:
        mock_search_public.return_value = {
            "pubmed": [],
            "medquad": [],
            "status": {"pubmed": "zero_results", "medquad": "not_indexed"},
            "removed_counts": {},
            "keywords": ["Angina"],
        }

        turn = handle_message(
            "Patient with chronic stable angina",
            state=state,
            hospital=config.HOSPITALS[0],
        )

        assert turn.status == "no_response"
        assert "No response found" in turn.reply_text
        assert turn.citations == []
        assert turn.charts == {}
        assert turn.xai is None


def test_empty_nodes_with_public_hits_yields_public_only(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify that when hospital nodes have no cases but PubMed returns studies, status is public_only."""
    state = ConversationState()

    mock_doc = PubmedDoc(
        pmid="99887766",
        title="Clinical Management of Chronic Stable Angina",
        abstract="A cohort study evaluating therapy options for Chronic Stable Angina.",
        journal="Journal of Cardiology",
        year="2024",
        authors="Dr. Researcher",
        url="https://pubmed.ncbi.nlm.nih.gov/99887766/",
    )

    # Updated query to recognized concept 'chronic stable angina' per R1 Task 6 so it proceeds to public retrieval.
    with patch("src.central.chat.tools.search_public") as mock_search_public:
        mock_search_public.return_value = {
            "pubmed": [mock_doc],
            "medquad": [],
            "status": {"pubmed": "ok", "medquad": "not_indexed"},
            "removed_counts": {},
            "keywords": ["Angina"],
        }

        turn = handle_message(
            "Patient with chronic stable angina",
            state=state,
            hospital=config.HOSPITALS[0],
        )

        assert turn.status == "public_only"
        assert (
            "No matching cases in the hospital network; showing public literature only."
            in turn.reply_text
        )
        assert "[PubMed - PMID 99887766]" in turn.reply_text
        assert "[PubMed - PMID 99887766]" in turn.citations
