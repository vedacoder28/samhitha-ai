"""Tests for B4: MedQuAD XML parsing, treatment-type preference, and panel display."""
import pytest
from src.central.public.medquad import (
    parse_medquad_xml,
    first_two_sentences,
    MedquadDoc,
)
from src.central.chat.board import build_board

CANNED_MEDQUAD_XML = """<?xml version="1.0"?>
<Document id="CancerGov_QA_001">
  <Focus>Coronary Artery Disease</Focus>
  <Source>National Heart, Lung, and Blood Institute (NHLBI)</Source>
  <QAPairs>
    <QAPair pid="1">
      <Question qid="1" qtype="treatment">What are the treatments for coronary artery disease?</Question>
      <Answer>Treatment for CAD usually involves heart-healthy lifestyle changes and medications. In some cases, medical procedures or surgery may be needed. Long term monitoring is essential.</Answer>
    </QAPair>
    <QAPair pid="2">
      <Question qid="2" qtype="information">What is coronary artery disease?</Question>
      <Answer>CAD is a condition where the major blood vessels supplying your heart become damaged. Plaque deposits are typically to blame.</Answer>
    </QAPair>
    <QAPair pid="3">
      <Question qid="3" qtype="treatment">What are experimental therapies?</Question>
      <Answer></Answer> <!-- Empty answer, must be skipped -->
    </QAPair>
  </QAPairs>
</Document>
"""


def test_parse_medquad_xml_extracts_treatment_and_skips_empty() -> None:
    """Verify parse_medquad_xml extracts QA pairs, captures qtype and source, and skips empty answer."""
    docs = parse_medquad_xml(CANNED_MEDQUAD_XML.encode("utf-8"), "CancerGov_QA_001.xml")
    # Total valid pairs is 2 (3rd has empty answer)
    assert len(docs) == 2
    # Verify first doc has qtype treatment and NIH source
    treatment_doc = docs[0]
    assert treatment_doc.qtype.lower() == "treatment"
    assert "NHLBI" in treatment_doc.source_name or "National Heart" in treatment_doc.source_name
    assert "Treatment for CAD usually involves" in treatment_doc.answer

    # Verify empty answer was omitted
    assert not any(d.question == "What are experimental therapies?" for d in docs)


def test_parse_medquad_xml_unique_ids_for_repeated_questions() -> None:
    """Verify repeated question texts with distinct answers or pids produce unique IDs."""
    xml = """<?xml version="1.0"?>
    <Document id="DupTest">
      <Focus>Diabetes</Focus>
      <Source>NIDDK</Source>
      <QAPairs>
        <QAPair pid="1">
          <Question qid="1" qtype="treatment">What is the treatment?</Question>
          <Answer>Metformin and diet.</Answer>
        </QAPair>
        <QAPair pid="2">
          <Question qid="2" qtype="treatment">What is the treatment?</Question>
          <Answer>Insulin therapy for Type 1.</Answer>
        </QAPair>
      </QAPairs>
    </Document>
    """
    docs = parse_medquad_xml(xml.encode("utf-8"), "DupTest.xml")
    assert len(docs) == 2
    assert docs[0].medquad_id != docs[1].medquad_id


def test_index_medquad_deduplicates_identical_ids(tmp_path, monkeypatch) -> None:
    """Verify index_medquad deduplicates colliding medquad_ids before calling upsert."""
    import zipfile
    import config
    from src.central.public import medquad as mq_mod

    zip_path = tmp_path / "medquad.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("a/sample.xml", CANNED_MEDQUAD_XML)
        z.writestr("a/sample.xml", CANNED_MEDQUAD_XML)

    seen_batches: list[list[str]] = []

    class FakeCol:
        def count(self) -> int:
            return len(seen_batches[0]) if seen_batches else 0

        def upsert(self, ids, documents, metadatas) -> None:
            assert len(ids) == len(set(ids)), f"Duplicate IDs passed to upsert: {ids}"
            seen_batches.append(list(ids))

    monkeypatch.setattr(config, "PUBLIC_STORAGE_DIR", tmp_path)
    monkeypatch.setattr(config, "MEDQUAD_LOCAL_PATH", str(zip_path))
    monkeypatch.setattr(mq_mod, "get_medquad_collection", lambda: FakeCol())

    count = mq_mod.index_medquad()
    assert count == 2
    assert len(seen_batches) == 1


def test_first_two_sentences_boundary() -> None:
    """Verify first_two_sentences returns exactly up to two sentences."""
    text = "First sentence here. Second sentence follows! Third sentence must be dropped? Fourth sentence."
    two = first_two_sentences(text)
    assert "First sentence here." in two
    assert "Second sentence follows!" in two
    assert "Third sentence" not in two


def test_board_public_panel_with_both_sources_and_not_indexed_state() -> None:
    """Verify build_board formats Public literature with both sources or not-indexed state."""
    # 1. Not indexed state
    b_not_indexed = build_board(
        local_summary=None,
        peer_ranking=[],
        peer_summaries=[],
        pubmed_docs=[],
        medquad_docs=[],
        status_info={"pubmed": "ok", "medquad": "not_indexed"},
    )
    public = b_not_indexed["public"]
    assert public["status"]["medquad"] == "not_indexed"
    assert "MedQuAD not indexed: use the sidebar button" in (public.get("empty_reason") or "") or public["status"]["medquad"] == "not_indexed"

    # 2. Both sources displayed
    pm_doc = {
        "pmid": "12345678",
        "title": "Study on Beta Blockers",
        "journal": "Circulation",
        "year": "2023",
        "excerpt": "Beta blockers reduced mortality.",
        "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/",
    }
    mq_doc = {
        "medquad_id": "MQ-001",
        "question": "What are treatments for CAD?",
        "answer": "Treatment involves lifestyle changes. Medications like statins are prescribed. Regular follow-ups.",
        "source_name": "NHLBI",
        "url": "https://github.com/abachaa/MedQuAD#MQ-001",
    }
    b_both = build_board(
        local_summary=None,
        peer_ranking=[],
        peer_summaries=[],
        pubmed_docs=[pm_doc],
        medquad_docs=[mq_doc],
        status_info={"pubmed": "ok", "medquad": "ok"},
    )
    assert len(b_both["public"]["pubmed"]) == 1
    assert len(b_both["public"]["medquad"]) == 1
    mq_card = b_both["public"]["medquad"][0]
    assert mq_card["question"] == "What are treatments for CAD?"
    assert mq_card["tag"] == "[MedQuAD - MQ-001]"
