from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import pathlib
import re
import time
from typing import Any, Optional
import xml.etree.ElementTree as ET
import requests
import config

logger = logging.getLogger(__name__)

_LAST_PUBMED_CALL_TS: float = 0.0


@dataclass
class PubmedDoc:
    """Standardized PubMed peer-reviewed literature document metadata and excerpt."""

    pmid: str
    title: str
    abstract: str
    journal: str
    year: str
    authors: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        """Convert PubmedDoc instance to dictionary."""
        return asdict(self)


def get_public_dir() -> pathlib.Path:
    """Return public knowledge base directory path."""
    p_dir = config.PUBLIC_STORAGE_DIR
    p_dir.mkdir(parents=True, exist_ok=True)
    return p_dir


def _load_pubmed_cache() -> dict[str, Any]:
    """Load cached PubMed search results from disk."""
    cache_file = get_public_dir() / "pubmed_cache.json"
    if not cache_file.exists():
        return {}
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_pubmed_cache(cache: dict[str, Any]) -> None:
    """Persist PubMed search results cache to disk atomically."""
    cache_file = get_public_dir() / "pubmed_cache.json"
    temp_path = cache_file.with_suffix(".tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2)
        os.replace(temp_path, cache_file)
    except Exception as exc:
        logger.warning("Failed to save PubMed cache: %s", exc)
        if temp_path.exists():
            temp_path.unlink()


def _throttle_ncbi() -> None:
    """Enforce minimum interval between consecutive NCBI API requests."""
    global _LAST_PUBMED_CALL_TS
    now = time.perf_counter()
    elapsed = now - _LAST_PUBMED_CALL_TS
    if elapsed < config.PUBMED_MIN_INTERVAL_S:
        time.sleep(config.PUBMED_MIN_INTERVAL_S - elapsed)
    _LAST_PUBMED_CALL_TS = time.perf_counter()


def parse_pubmed_xml(xml_content: str) -> list[PubmedDoc]:
    """Parse NCBI efetch XML payload extracting PMIDs, titles, abstracts, and metadata."""
    docs: list[PubmedDoc] = []
    if not xml_content.strip():
        return docs

    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        logger.warning("Failed to parse PubMed XML: %s", exc)
        return docs

    for article in root.findall(".//PubmedArticle"):
        pmid_elem = article.find(".//MedlineCitation/PMID")
        pmid = pmid_elem.text.strip() if pmid_elem is not None and pmid_elem.text else ""
        if not pmid:
            continue

        # Title via itertext()
        title_elem = article.find(".//ArticleTitle")
        title = (
            "".join(title_elem.itertext()).strip()
            if title_elem is not None
            else "Untitled"
        )

        # Multi-part abstract texts with section labels
        abstract_parts = []
        for ab in article.findall(".//Abstract/AbstractText"):
            label = ab.get("Label")
            text = "".join(ab.itertext()).strip()
            if text:
                if label:
                    abstract_parts.append(f"{label}: {text}")
                else:
                    abstract_parts.append(text)
        abstract = " ".join(abstract_parts) if abstract_parts else ""

        # Journal title
        journal_elem = article.find(".//Journal/Title")
        journal = (
            journal_elem.text.strip()
            if journal_elem is not None and journal_elem.text
            else "Medical Journal"
        )

        # Publication Year from PubDate/Year or MedlineDate
        year = "2024"
        year_elem = article.find(".//JournalIssue/PubDate/Year")
        if year_elem is not None and year_elem.text:
            year = year_elem.text.strip()
        else:
            medline_date = article.find(".//JournalIssue/PubDate/MedlineDate")
            if medline_date is not None and medline_date.text:
                m = re.search(r"\b(19|20)\d{2}\b", medline_date.text)
                if m:
                    year = m.group(0)

        # Authors (up to 3 last names)
        author_names = []
        for author in article.findall(".//AuthorList/Author")[:3]:
            last_name = author.find("LastName")
            if last_name is not None and last_name.text:
                author_names.append(last_name.text.strip())
        authors_str = (
            ", ".join(author_names) + (" et al." if len(author_names) >= 3 else "")
            if author_names
            else "Medical Staff"
        )

        docs.append(
            PubmedDoc(
                pmid=pmid,
                title=title,
                abstract=abstract,
                journal=journal,
                year=year,
                authors=authors_str,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            )
        )

    return docs


def search_pubmed(
    keywords: list[str], retmax: int = config.PUBMED_RETMAX
) -> tuple[list[PubmedDoc], str]:
    """Search PubMed using NCBI E-utilities with query broadening, caching, and rate limiting."""
    if not keywords:
        return ([], "empty_query")

    cache = _load_pubmed_cache()
    canonical_key = "_".join(sorted([k.lower().strip() for k in keywords]))
    now_ts = datetime.now(timezone.utc).timestamp()

    # Check valid cache entry within TTL
    if canonical_key in cache:
        entry = cache[canonical_key]
        cached_ts = entry.get("timestamp", 0)
        ttl_seconds = config.PUBMED_CACHE_TTL_DAYS * 86400
        if (now_ts - cached_ts) < ttl_seconds:
            cached_docs = [PubmedDoc(**d) for d in entry.get("docs", [])]
            return (cached_docs, "cached")

    # Try 3 query broadening tiers: 3 keywords -> 2 keywords -> 1 keyword
    base_phrases = [f'"{k}"[Title/Abstract]' for k in keywords[:3]]
    broadening_tiers = [
        " AND ".join(base_phrases) + " AND (treatment[tiab] OR therapy[tiab] OR management[tiab])",
        " AND ".join(base_phrases[:2]),
        base_phrases[0] if base_phrases else "",
    ]

    esearch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    efetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    params_common: dict[str, Any] = {
        "tool": "fed-agentgeo",
    }
    if config.NCBI_EMAIL:
        params_common["email"] = config.NCBI_EMAIL
    if config.NCBI_API_KEY:
        params_common["api_key"] = config.NCBI_API_KEY

    pmids: list[str] = []
    for term in broadening_tiers:
        if not term.strip():
            continue
        try:
            _throttle_ncbi()
            esearch_params = dict(params_common)
            esearch_params.update(
                {
                    "db": "pubmed",
                    "retmode": "json",
                    "sort": "relevance",
                    "retmax": retmax,
                    "term": term,
                }
            )
            resp = requests.get(
                esearch_url, params=esearch_params, timeout=config.HTTP_TIMEOUT_S
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            id_list = data.get("esearchresult", {}).get("idlist", [])
            if id_list:
                pmids = id_list
                break
        except Exception as exc:
            logger.warning("PubMed esearch failed for term '%s': %s", term, exc)
            continue

    if not pmids:
        # Cache negative result to prevent redundant calls
        cache[canonical_key] = {"timestamp": now_ts, "docs": []}
        _save_pubmed_cache(cache)
        return ([], "zero_results")

    # Fetch full XML for discovered PMIDs
    try:
        _throttle_ncbi()
        efetch_params = dict(params_common)
        efetch_params.update(
            {
                "db": "pubmed",
                "retmode": "xml",
                "id": ",".join(pmids),
            }
        )
        fetch_resp = requests.get(
            efetch_url, params=efetch_params, timeout=config.HTTP_TIMEOUT_S
        )
        if fetch_resp.status_code != 200:
            return ([], f"http_error_{fetch_resp.status_code}")

        parsed_docs = parse_pubmed_xml(fetch_resp.text)
        cache[canonical_key] = {
            "timestamp": now_ts,
            "docs": [d.to_dict() for d in parsed_docs],
        }
        _save_pubmed_cache(cache)
        return (parsed_docs, "ok")
    except Exception as exc:
        logger.warning("PubMed efetch request failed: %s", exc)
        return ([], "offline")


def check_pubmed_online() -> bool:
    """Check if NCBI E-utilities service is reachable via a lightweight ping."""
    try:
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi"
        params = {"db": "pubmed", "retmode": "json", "tool": "fed-agentgeo"}
        resp = requests.get(url, params=params, timeout=3.0)
        return resp.status_code == 200
    except Exception:
        return False
