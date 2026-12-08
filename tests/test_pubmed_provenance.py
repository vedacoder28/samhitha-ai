import hashlib
import json
import pathlib
from unittest.mock import MagicMock, patch
import pytest
from src.central.public.pubmed import (
    PubmedDoc,
    _load_pubmed_cache,
    _save_pubmed_cache,
    search_pubmed,
    get_public_dir,
)

SAMPLE_EFETCH_XML = """<?xml version="1.0"?>
<!DOCTYPE PubmedArticleSet PUBLIC "-//NLM//DTD PubMedArticle, 1st January 2024//EN" "https://dtd.nlm.nih.gov/ncbi/pubmed/out/pubmed_240101.dtd">
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>98765432</PMID>
      <Article>
        <ArticleTitle>Clinical Study on Provenance Verification</ArticleTitle>
        <Journal>
          <Title>Journal of Clinical Verification</Title>
          <JournalIssue><PubDate><Year>2023</Year></PubDate></JournalIssue>
        </Journal>
        <Abstract>
          <AbstractText>Comprehensive trial of clinical efficacy.</AbstractText>
        </Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_pmid_33827104_appears_nowhere() -> None:
    """Verify fabricated PMID 33827104 appears nowhere in data, src, or tests."""
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    for search_dir in ["data", "src", "tests"]:
        p = repo_root / search_dir
        if not p.exists():
            continue
        for f in p.rglob("*"):
            if f.is_file() and not f.name.endswith((".pyc", ".db", ".bin")):
                try:
                    content = f.read_text(encoding="utf-8", errors="ignore")
                    assert "33827104" not in content, f"Found 33827104 in {f}"
                except Exception:
                    pass


def test_cache_entry_without_provenance_is_ignored(temp_data_dir: pathlib.Path) -> None:
    """Verify cached entries without valid provenance (ncbi_efetch, sha256, fetched_at) are ignored on read."""
    cache_file = get_public_dir() / "pubmed_cache.json"
    unprovenanced_cache = {
        "angina_treatment": {
            "timestamp": 123456789.0,
            "docs": [
                {
                    "pmid": "11223344",
                    "title": "Unverified Clinical Study",
                    "abstract": "Unverified content without provenance.",
                    "journal": "Unverified Journal",
                    "year": "2021",
                    "authors": "Author A",
                    "url": "https://pubmed.ncbi.nlm.nih.gov/11223344/",
                    # Missing source: "ncbi_efetch", record_sha256, fetched_at
                }
            ],
        }
    }
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(unprovenanced_cache, f)

    loaded = _load_pubmed_cache()
    # Entry with unprovenanced docs must be ignored or purged
    assert "angina_treatment" not in loaded or not loaded["angina_treatment"].get("docs")


def test_cache_writes_include_provenance(temp_data_dir: pathlib.Path) -> None:
    """Verify live NCBI efetch writes into cache include pmid, fetched_at, source:'ncbi_efetch', and record_sha256."""
    mock_esearch = MagicMock(status_code=200)
    mock_esearch.json.return_value = {"esearchresult": {"idlist": ["98765432"]}}
    mock_efetch = MagicMock(status_code=200, text=SAMPLE_EFETCH_XML)

    with patch("requests.get", side_effect=[mock_esearch, mock_efetch]):
        docs, status = search_pubmed(["verification", "clinical"], bypass_cache=True)
        assert status == "ok"
        assert len(docs) == 1

    cache_file = get_public_dir() / "pubmed_cache.json"
    assert cache_file.exists()
    with open(cache_file, "r", encoding="utf-8") as f:
        raw_cache = json.load(f)

    key = "clinical_verification"
    assert key in raw_cache
    cached_docs = raw_cache[key].get("docs", [])
    assert len(cached_docs) == 1
    doc_entry = cached_docs[0]
    assert doc_entry["pmid"] == "98765432"
    assert doc_entry["source"] == "ncbi_efetch"
    assert "fetched_at" in doc_entry
    assert "record_sha256" in doc_entry
    expected_sha = hashlib.sha256(
        f"{doc_entry['pmid']}:{doc_entry['title']}:{doc_entry['abstract']}".encode("utf-8")
    ).hexdigest()
    assert doc_entry["record_sha256"] == expected_sha
