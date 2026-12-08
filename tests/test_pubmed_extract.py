"""Tests for B3: PubMed extraction and conclusion parsing."""
import pytest
from src.central.public.pubmed import (
    parse_pubmed_xml,
    extract_conclusion_sentence,
    is_doc_relevant,
    build_pubmed_query,
)

CANNED_STRUCTURED_XML = """<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>31000001</PMID>
      <Article>
        <ArticleTitle>Guidelines on Coronary Artery Disease Management</ArticleTitle>
        <Journal>
          <Title>European Heart Journal</Title>
          <JournalIssue><PubDate><Year>2023</Year></PubDate></JournalIssue>
        </Journal>
        <Abstract>
          <AbstractText Label="BACKGROUND">CAD is a major cause of death worldwide.</AbstractText>
          <AbstractText Label="METHODS">We conducted a randomized trial of 5000 patients.</AbstractText>
          <AbstractText Label="RESULTS">Dual antiplatelet therapy reduced major adverse cardiac events significantly.</AbstractText>
          <AbstractText Label="CONCLUSIONS">Dual antiplatelet therapy should be maintained for 12 months in high-risk patients with acute coronary syndrome.</AbstractText>
        </Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""

CANNED_UNSTRUCTURED_XML = """<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>31000002</PMID>
      <Article>
        <ArticleTitle>Beta-blockers in heart failure review</ArticleTitle>
        <Journal>
          <Title>Lancet Cardiology</Title>
          <JournalIssue><PubDate><Year>2022</Year></PubDate></JournalIssue>
        </Journal>
        <Abstract>
          <AbstractText>Heart failure remains challenging to treat. We reviewed 50 clinical trials covering various beta-blocker regimens. Metoprolol succinate significantly reduced all-cause mortality across all sub-cohorts.</AbstractText>
        </Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_parse_pubmed_xml_structured_conclusion() -> None:
    """Verify structured abstract extracts the exact CONCLUSIONS section."""
    docs = parse_pubmed_xml(CANNED_STRUCTURED_XML)
    assert len(docs) == 1
    doc = docs[0]
    assert doc.pmid == "31000001"
    assert doc.journal == "European Heart Journal"
    assert doc.year == "2023"
    assert doc.url == "https://pubmed.ncbi.nlm.nih.gov/31000001/"
    assert "Dual antiplatelet therapy should be maintained" in doc.conclusion
    assert len(doc.conclusion) <= 240


def test_parse_pubmed_xml_unstructured_conclusion() -> None:
    """Verify unstructured abstract extracts the last sentence as conclusion."""
    docs = parse_pubmed_xml(CANNED_UNSTRUCTURED_XML)
    assert len(docs) == 1
    doc = docs[0]
    assert doc.pmid == "31000002"
    assert "Metoprolol succinate significantly reduced all-cause mortality" in doc.conclusion
    assert len(doc.conclusion) <= 240


def test_extract_conclusion_sentence_boundary_cut() -> None:
    """Verify long conclusion is cut at sentence boundary and is <= 240 chars."""
    long_text = (
        "First short sentence. "
        + "Second very informative clinical sentence detailing positive outcomes in patients. "
        + ("A" * 300)
    )
    res = extract_conclusion_sentence(long_text)
    assert len(res) <= 240
    # Must not cut mid-sentence with no boundary
    assert res.endswith(".") or res.endswith("...")


def test_build_pubmed_query_prefers_guidelines_and_falls_back() -> None:
    """Verify query prefers guidelines/reviews publication types."""
    concept_labels = ["coronary artery disease", "hypertension"]
    q_filtered, q_unfiltered = build_pubmed_query(concept_labels)
    assert "guideline[pt]" in q_filtered or "review[pt]" in q_filtered
    assert "guideline[pt]" not in q_unfiltered
    assert '"coronary artery disease"[Title/Abstract]' in q_filtered


def test_pubmed_whole_word_relevance_gate() -> None:
    """Verify whole-word relevance gate matches primary concept tokens strictly."""
    docs = parse_pubmed_xml(CANNED_STRUCTURED_XML)
    doc = docs[0]
    # Primary concept: coronary artery disease
    assert is_doc_relevant(doc, ["coronary artery disease"])
    # Irrelevant concept
    assert not is_doc_relevant(doc, ["nephrotic syndrome"])
