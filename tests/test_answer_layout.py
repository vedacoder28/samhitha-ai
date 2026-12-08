"""Tests for B2: Clean answer layout in answer.py."""
import pytest
import re
from src.central.chat.answer import compose_deterministic_answer


def test_clean_answer_layout_structure() -> None:
    """Verify clean answer layout matches B2 specification exactly."""
    profile = {
        "age_bracket": "40-49",
        "gender": "Male",
        "diagnosis": "Coronary Artery Disease",
        "comorbidities": ["Hypertension", "Dyslipidemia"],
    }

    evidence_items = [
        {
            "tag": "[Local: Hospital A - Cohort #hash123]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {
                "hospital": "Hospital A",
                "query_hash": "hash123",
                "matching_cases": 4,
                "outcomes": {"improved": 3, "stable": 1, "unresponsive": 0, "adverse": 0},
                "recovery_days": {"median": 7.0},
                "local_cases": [
                    {
                        "patient_id": "P01",
                        "primary_diagnosis": "Coronary Artery Disease",
                        "status": "Improved",
                        "effective_drugs": "Aspirin 75mg, Atorvastatin 40mg",
                    },
                    {
                        "patient_id": "P02",
                        "primary_diagnosis": "Coronary Artery Disease",
                        "status": "Improved",
                        "effective_drugs": "Aspirin 75mg, Atorvastatin 40mg",
                    },
                    {
                        "patient_id": "P03",
                        "primary_diagnosis": "Coronary Artery Disease",
                        "status": "Improved",
                        "effective_drugs": "Metoprolol 50mg",
                    },
                ],
            },
        },
        {
            "tag": "[Peer: Hospital B - Cohort #hash456]",
            "source_type": "peer_cohort",
            "title": "Hospital B Cohort",
            "payload": {
                "hospital": "Hospital B",
                "query_hash": "hash456",
                "eligible": True,
                "matching_cases": "5-9",
                "rate_band": "High >70%",
                "treatments": [
                    {"drug": "Aspirin", "cases": "5-9", "rate_band": "High >70%"},
                ],
            },
        },
        {
            "tag": "[PubMed - PMID 12345678]",
            "source_type": "pubmed",
            "title": "Clinical Trial on CAD",
            "excerpt": "Aspirin significantly reduces secondary events in CAD.",
        },
        {
            "tag": "[PubMed - PMID 87654321]",
            "source_type": "pubmed",
            "title": "Second Study on CAD",
            "excerpt": "Beta blockers improve long term survival.",
        },
        {
            "tag": "[MedQuAD - MQ001]",
            "source_type": "medquad",
            "title": "What are treatments for CAD?",
            "excerpt": "Treatment includes lifestyle changes and statins.",
        },
        {
            "tag": "[MedQuAD - MQ002]",
            "source_type": "medquad",
            "title": "What is Coronary Artery Disease?",
            "excerpt": "CAD is narrowing of coronary arteries.",
        },
    ]

    answer = compose_deterministic_answer(evidence_items, status="ok", profile=profile)

    # (a) Profile line
    assert "**Profile:** 40-49, Male, Coronary Artery Disease, Hypertension, Dyslipidemia" in answer

    # (b) What similar patients received
    assert "What similar patients received" in answer
    assert "[Local: Hospital A - Cohort #hash123]" in answer
    assert "[Peer: Hospital B - Cohort #hash456]" in answer
    # Most common regimen among improved cases (Aspirin + Atorvastatin, 2 cases)
    assert "Aspirin, Atorvastatin" in answer or "Aspirin + Atorvastatin" in answer
    assert "median recovery 7" in answer

    # (c) What the literature says: at most 1 PubMed and 1 MedQuAD
    assert "What the literature says" in answer
    assert "[PubMed - PMID 12345678]" in answer
    assert "[PubMed - PMID 87654321]" not in answer  # Max 1 PubMed bullet
    assert "[MedQuAD - MQ001]" in answer
    assert "[MedQuAD - MQ002]" not in answer  # Max 1 MedQuAD bullet

    # (d) Evidence strength line
    assert "Very small cohorts (n<5): anecdotal" in answer

    # (e) Disclaimer
    assert "Decision support only. Final clinical judgment rests with the treating physician." in answer

    # Negative checks:
    # 1. No repeated "Clinical evidence from similar patient cohorts"
    assert "Clinical evidence from similar patient cohorts" not in answer
    # 2. No "Case Experience" bullets
    assert "Case Experience" not in answer
    # 3. No "recommended protocol"
    assert "recommended protocol" not in answer.lower()
    assert "recommendation" not in answer.lower()

    # 4. Every bullet line must carry a citation tag
    for line in answer.splitlines():
        line_s = line.strip()
        if line_s.startswith("- "):
            assert re.search(r"\[.+?\]", line_s), f"Bullet lacks citation tag: {line_s}"


def test_comorbidity_only_matched_cases_excluded_from_regimen() -> None:
    """Verify patients matched only through a comorbidity never appear in the regimen line."""
    profile = {
        "age_bracket": "60-69",
        "gender": "Male",
        "diagnosis": "Angina",
        "comorbidities": ["Diabetes Mellitus"],
    }

    evidence_items = [
        {
            "tag": "[Local: Hospital A - Cohort #hash999]",
            "source_type": "local_cohort",
            "title": "Hospital A Cohort",
            "payload": {
                "hospital": "Hospital A",
                "query_hash": "hash999",
                "matching_cases": 3,
                "outcomes": {"improved": 3, "stable": 0, "unresponsive": 0, "adverse": 0},
                "recovery_days": {"median": 5.0},
                "local_cases": [
                    {
                        "patient_id": "P01",
                        "primary_diagnosis": "Angina",
                        "status": "Improved",
                        "effective_drugs": "Nitroglycerin 0.4mg",
                    },
                    {
                        "patient_id": "P02",
                        "primary_diagnosis": "Angina",
                        "status": "Improved",
                        "effective_drugs": "Nitroglycerin 0.4mg",
                    },
                    {
                        # Matched ONLY on Diabetes Mellitus comorbidity (primary diagnosis is Diabetes)
                        "patient_id": "P03",
                        "primary_diagnosis": "Diabetes Mellitus",
                        "status": "Improved",
                        "effective_drugs": "Metformin 500mg, Metformin 500mg",
                    },
                ],
            },
        }
    ]

    answer = compose_deterministic_answer(evidence_items, status="ok", profile=profile)

    # Regimen should only feature Nitroglycerin, NEVER Metformin
    assert "Nitroglycerin" in answer
    assert "Metformin" not in answer


def test_peer_details_withheld_under_three() -> None:
    """Verify peer bullet states 'details withheld (fewer than 3)' when treatments have < 3 cases."""
    profile = {
        "age_bracket": "50-59",
        "gender": "Female",
        "diagnosis": "Hypertension",
        "comorbidities": [],
    }

    evidence_items = [
        {
            "tag": "[Peer: Hospital C - Cohort #hash777]",
            "source_type": "peer_cohort",
            "title": "Hospital C Cohort",
            "payload": {
                "hospital": "Hospital C",
                "query_hash": "hash777",
                "eligible": True,
                "matching_cases": "2-4",
                "rate_band": None,
                "treatments": [],  # <3 cases so withheld
            },
        }
    ]

    answer = compose_deterministic_answer(evidence_items, status="ok", profile=profile)
    assert "[Peer: Hospital C - Cohort #hash777]" in answer
    assert "details withheld (fewer than 3)" in answer
