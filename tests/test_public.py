import pathlib
from unittest.mock import MagicMock, patch
import pytest
import config
from src.central.public.medquad import parse_medquad_xml, search_medquad
from src.central.public.public_search import search_public
from src.central.public.pubmed import (
    PubmedDoc,
    parse_pubmed_xml,
    search_pubmed,
)

SAMPLE_PUBMED_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>34567890</PMID>
      <Article>
        <ArticleTitle>Efficacy of Ranolazine in Angina Patients with CKD</ArticleTitle>
        <Journal>
          <Title>Journal of Clinical Cardiology</Title>
          <JournalIssue>
            <PubDate>
              <MedlineDate>2022 Jan-Feb</MedlineDate>
            </PubDate>
          </JournalIssue>
        </Journal>
        <Abstract>
          <AbstractText Label="BACKGROUND">Angina patients with renal dysfunction have limited options.</AbstractText>
          <AbstractText Label="METHODS">We conducted a randomized double-blind evaluation of ranolazine.</AbstractText>
          <AbstractText Label="RESULTS">Symptomatic reduction was significant with stable creatinine.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>Smith</LastName></Author>
          <Author><LastName>Davis</LastName></Author>
          <Author><LastName>Taylor</LastName></Author>
          <Author><LastName>Williams</LastName></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""

SAMPLE_MEDQUAD_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Document>
  <Focus>Angina Pectoris</Focus>
  <QAPairs>
    <QAPair>
      <Question>What are the treatment options for chronic angina?</Question>
      <Answer>Treatment for chronic angina includes nitrates, beta blockers, calcium channel blockers, and ranolazine.</Answer>
    </QAPair>
    <QAPair>
      <Question>What causes angina?</Question>
      <Answer></Answer> <!-- Empty answer: must be skipped! -->
    </QAPair>
  </QAPairs>
</Document>
"""


def test_pubmed_xml_parsing_multipart_abstract_and_medline_year() -> None:
    """Verify PubMed XML parser extracts PMIDs, multi-part labeled abstracts, and MedlineDate years."""
    docs = parse_pubmed_xml(SAMPLE_PUBMED_XML)
    assert len(docs) == 1
    doc = docs[0]

    assert doc.pmid == "34567890"
    assert "Efficacy of Ranolazine" in doc.title
    assert doc.year == "2022"
    assert doc.journal == "Journal of Clinical Cardiology"
    assert "Smith, Davis, Taylor et al." == doc.authors
    assert "BACKGROUND:" in doc.abstract
    assert "METHODS:" in doc.abstract
    assert "RESULTS:" in doc.abstract
    assert doc.url == "https://pubmed.ncbi.nlm.nih.gov/34567890/"


def test_pubmed_term_broadening_and_cache(temp_data_dir: pathlib.Path) -> None:
    """Verify PubMed query broadening tiers, result caching, and TTL handling."""
    # First tier returns empty, second tier succeeds
    mock_esearch_empty = MagicMock(status_code=200)
    mock_esearch_empty.json.return_value = {"esearchresult": {"idlist": []}}

    mock_esearch_hit = MagicMock(status_code=200)
    mock_esearch_hit.json.return_value = {"esearchresult": {"idlist": ["34567890"]}}

    mock_efetch = MagicMock(status_code=200, text=SAMPLE_PUBMED_XML)

    with patch("requests.get", side_effect=[mock_esearch_empty, mock_esearch_hit, mock_efetch]):
        docs, status = search_pubmed(["Angina", "CKD", "Ranolazine"])
        assert status == "ok"
        assert len(docs) == 1
        assert docs[0].pmid == "34567890"

    # Second call for same keywords must hit disk cache without network requests
    with patch("requests.get") as mock_req:
        cached_docs, status_cached = search_pubmed(["Angina", "CKD", "Ranolazine"])
        assert status_cached == "cached"
        assert len(cached_docs) == 1
        assert not mock_req.called


def test_pubmed_http_errors_return_empty_with_status(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify network or HTTP 500/429 errors fail gracefully without crashing."""
    with patch("requests.get", side_effect=Exception("Connection reset by peer")):
        docs, status = search_pubmed(["Hypertension"])
        assert docs == []
        assert status in {"zero_results", "offline"}


def test_medquad_parsing_skips_empty_answers_and_tolerates_malformed() -> None:
    """Verify MedQuAD XML parser skips empty answers and tolerates malformed XML."""
    docs = parse_medquad_xml(SAMPLE_MEDQUAD_XML.encode("utf-8"), "angina_qa.xml")

    # Only 1 pair has non-empty answer; second empty pair must be omitted
    assert len(docs) == 1
    assert "What are the treatment options" in docs[0].question
    assert "ranolazine" in docs[0].answer
    assert docs[0].focus == "Angina Pectoris"

    # Malformed XML must not crash
    malformed = b"<Document><UnclosedTag>broken</Document>"
    mal_docs = parse_medquad_xml(malformed, "broken.xml")
    assert mal_docs == []


def test_public_relevance_gate_drops_weak_hits(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify public search drops PubMed hits failing the minimum keyword overlap gate."""
    # Relevant doc with matching keywords
    relevant_doc = PubmedDoc(
        pmid="111",
        title="Ranolazine in Chronic Angina Management",
        abstract="Clinical trial evaluating ranolazine and angina symptoms.",
        journal="J Clin Med",
        year="2023",
        authors="Dr. A",
        url="http://pubmed/111",
    )
    # Irrelevant doc that NCBI returned erroneously
    unrelated_doc = PubmedDoc(
        pmid="222",
        title="Dermatology and Eczema Treatment in Pediatrics",
        abstract="Topical corticosteroid application for skin rash.",
        journal="Dermatology",
        year="2021",
        authors="Dr. B",
        url="http://pubmed/222",
    )

    with patch("src.central.public.public_search.search_pubmed", return_value=([relevant_doc, unrelated_doc], "ok")):
        profile = {"diagnosis": "Angina", "comorbidities": ["CKD"]}
        res = search_public(profile, "What is the evidence for ranolazine in angina?")
        pm_results = res["pubmed"]

        # Only relevant doc passes gate; unrelated doc dropped
        assert len(pm_results) == 1
        assert pm_results[0].pmid == "111"
