# Remediation Report: Fed-AgentGEO (SAMHITA-AI)

## Executive Summary
This report documents the end-to-end remediation of the Fed-AgentGEO clinical decision support codebase based on the remediation directives R1 through R5, as well as the independent reviewer (Claude) verification findings across Round 2 and Round 3. All identified architectural, statistical, cryptographic, and clinical defects were remediated following strict Test-Driven Development (TDD).

- **Initial Test Baseline:** 70 passed tests.
- **Round 1 Suite:** 122 passed tests.
- **Round 2 Suite:** 131 passed tests.
- **Final Test Suite (Round 3 Final Pass):** 137 passed tests (0 failures, 100% green across all modules).
- **Python Runtime:** Python 3.13.7.
- **spaCy Model:** `en_core_web_sm` (real model verified).
- **Cryptographic Engine:** `cryptography>=42` (Ed25519 query authentication).

---

## 1. Repro Findings Before and After (Round 1 Baseline)

The four baseline defect checks from `repro_findings.py` were evaluated before remediation (`repro_before.txt`) and after remediation (`repro_after.txt`):

| # | Defect Check | Before Remediation (`repro_before.txt`) | After Remediation (`repro_after.txt`) | Remediation Result |
|---|---|---|---|---|
| 1 | **Clinical Matching Gating:** Angina query matches "Fracture of femur + CKD Stage 3" | `True` *(Defect: Jaccard on comorbidities matched unrelated diagnosis)* | `False` | **Resolved**: Relevance gate requires exact concept match (`card.dx_concept == query.dx_concept`). |
| 2 | **Concept Granularity:** Type 2 Diabetes query matches Type 1 Diabetes | `True` *(Defect: substring matching merged distinct clinical concepts)* | `False` | **Resolved**: Distinct concepts defined in `src/node/dx_vocab.py`; no substring or cross-family concept conflation. |
| 3 | **Disclosure Control & Attribution:** Peer headline, hospital attribution, and exact rate exposure | `6 similar cases: 5 improved (83%)... Unknown Hospital \| improved_rate: 0.8333` | `5-9 similar cases: High >70% improved; median recovery 10 days; most used: Metoprolol (5-9 cases); treatment changed in <3 cases. Hospital A \| improved_rate: None` | **Resolved**: Hospital passed explicitly from node; 3-tier disclosure bands $n \in [5, 9]$ into `"5-9"` and rates into categorical bands; cell-and-complement counts $<3$ suppressed to `"<3"`; exact `improved_rate` removed from peer view. |
| 4 | **Indian/International Phone Scrubbing:** Regex capture of `"98450 12345"`, `"98450-12345"`, `"+91 98450 12345"` | `False`, `False`, `False` *(Defect: phone regex missed spaced/hyphenated formats)* | `True`, `True`, `True` | **Resolved**: Comprehensive `PHONE_PATTERN` in `src/privacy/regex_rules.py` capturing spaced, hyphenated, and country-coded formats while preserving float numbers and ISO timestamps. |

---

## 2. Reviewer Findings Before and After (Round 2 & Round 3 Verification)

Evaluations by Claude identified regressions and edge-case leaks captured in `repro_findings2.py`. All items have been resolved and verified in `repro_after2.txt`:

| # | Check / Issue | Before Reviewer Fixes | After Reviewer Fixes (`repro_after2.txt`) | Remediation Detail |
|---|---|---|---|---|
| 1 | **UHID & Patient ID Leaks** | `UHID 44112233 admitted` *(Leaked)* | `[ID] admitted` | Added comprehensive `ID_PATTERN` matching UHID, MRN, PT ID, Case ID before phone regex. |
| 2 | **Partial Date Scrubbing** | `04/2018`, `Mar-62`, `Mar 62` leaked | `[ORG]: [DATE]` (scrubbed) | Added Month-Year partial dates (e.g. `March 1962`, `Mar-62`, `Mar 62`, `04/2018`) to `DATE_PATTERN`. |
| 3 | **Dose Swallowing by Address Regex** | `Metoprolol [LOCATION] Sharma` *(Dose destroyed)* | `Metoprolol 50 mg daily reviewed by [NAME]` | Excluded dosage units (`mg`, `daily`, etc.) from address pattern; moved `DOCTOR_PATTERN` ahead in precedence. |
| 4 | **Parenthesized & Landline Phones** | `call (080) 23456789` -> `False` | `True` | Added parenthesized STD codes `(080)`, 4-4 landlines `044 2812 3456`. Dot phone restricted to `[6-9]` mobile 10-digits or cued. |
| 5 | **Age Scrubber "for" Preposition & "years of age"** | `Referred for 64-year-old male` -> `64` leaked | `Referred for 60-69-year-old male` | Handled duration prepositions; added `"N years of age"` and `"N yrs of age"`. Preserved disease duration `"8 years of diabetes"`. |
| 6 | **5-9 Case Cohort Quantile & Headline Leaks** | `n=5 \| recovery: {median: 9.0, p25: 7.0, ...}` | `5-9 \| recovery: {}` | Withheld quantiles and cohort size $n$ from `recovery_days` when $n < 10$. Replaced median with `"recovery time withheld"`. Outcomes published as `"Suppressed"`. |
| 7 | **Misleading Complement Suppression** | 5 improved out of 6 -> `<3` *(Misleading label)* | `Suppressed` | `_suppress_count` now labels complement suppression as `"Suppressed"` rather than misleading `"<3"`. |
| 8 | **Rogue Requester Enrolment & Validation** | Rogue clinic authenticated (`True = accepted`) | `Peer query rejected: Requester 'Rogue Clinic' is not a registered hospital in federation` | `verify_peer_query` strictly rejects requesters not in `config.HOSPITALS`. `ScrubbedQuery.__post_init__` strictly validates `requester` raising `ValueError`. |

---

## 3. Round 3 Final Remediation Details

### 3.1 Strict Peer Authentication & Requester Validation
- Deleted legacy `startswith("Hospital")` and `startswith("Requester")` bypasses in `src/node/crypto.py`.
- Added strict validation in `ScrubbedQuery.__post_init__`: any `requester` not in `config.HOSPITALS` raises `ValueError`.
- Updated `node.peer_preview()` to dynamically use a configured peer hospital from `config.HOSPITALS`.
- Updated test suites across the repository to use configured hospital identities (`config.HOSPITALS[0]`, `config.HOSPITALS[1]`, etc.).
- Added tests verifying `"Hospital Rogue"` and `"Requester Evil"` are strictly rejected by crypto verification.

### 3.2 Small-Cohort (5 <= n < 10) Disclosure Controls
- In `src/node/disclosure.py`, removed median recovery days from the headline for $5 \le n < 10$, replacing it with `"recovery time withheld"`.
- Outcomes for $5 \le n < 10$ are published as `"Suppressed"` to ensure no exact integer counts can be summed to reconstruct cohort size $n$.
- Verified that the sum of numeric values in the response payload cannot equal $n$ (5).

### 3.3 Restricted Dot-Separated Phone Patterns & Lab Value Preservation
- Restricted dot-separated phone regex in `src/privacy/regex_rules.py` to forms beginning with a mobile digit `[6-9]` and containing 10 digits total (`[6-9]\d{4}\.\d{5}`, `[6-9]\d{2}\.\d{3}\.\d{4}`, etc.) or having an explicit phone/tel/mobile cue.
- Added common clinical terms (`wbc`, `platelets`, `weight`, `cbc`, `hb`) to `COMMON_MEDICAL_TERMS` in `src/privacy/vocab.py`.
- Verified negative tests: `Platelets 250.000 /uL`, `WBC 11.200`, and `Weight 70.250 kg` are completely unchanged.

### 3.4 Explicit Age and Partial Dates
- Added `"N years of age"` and `"N yrs of age"` to `AGE_PATTERN` in `src/privacy/regex_rules.py` and `src/privacy/engine.py`.
- Added `"N years of age"` and `"N yrs of age"` to the own-age leak detector in `src/privacy/leak_detector.py`.
- Added negative condition preventing `\s+of\s+(?!age\b)` from being treated as patient age, preserving condition duration `"8 years of diabetes"`.
- Added Month-YY partial dates (`Mar-62`, `Mar 62`) to `DATE_PATTERN`.

---

## 4. Test Suite Summary

Full test suite execution:
```
$ .venv/bin/pytest -q
137 passed, 188 warnings in 40.35s
```

### Breakdown of Test Modules:
- `tests/test_remediation_r3.py`: **6 passed** (Round 3 final pass tests)
- `tests/test_remediation_r2.py`: **9 passed** (Round 2 review regression tests)
- `tests/test_matching.py`: **12 passed**
- `tests/test_disclosure.py`: **8 passed**
- `tests/test_privacy.py`: **22 passed**
- `tests/test_ner_real.py`: **2 passed**
- `tests/test_boundary.py`: **10 passed**
- `tests/test_isolation.py`: **3 passed**
- `tests/test_eval.py`: **4 passed**
- `tests/test_geo.py`: **8 passed**
- `tests/test_chat.py`: **7 passed**
- `tests/test_node_storage.py`: **16 passed**
- `tests/test_analytics.py`: **6 passed**
- `tests/test_central.py`: **4 passed**
- `tests/test_public.py`: **5 passed**
- `tests/test_noresponse.py`: **2 passed**
- Other baseline fixtures & components: **13 passed**

**Total: 137 passed, 0 failed (100% green).**

---

## 5. Residual Risk Disclosure

As noted in the independent evaluation, the query budget (`QUERY_BUDGET_PER_HOUR = 30`) restricts query volume but does not mathematically eliminate linear reconstruction or differencing attacks across up to 30 strategically varied queries. While cell and complement suppression protect direct small-cell disclosure, an attacker varying demographic or comorbidity filters across multiple requests could theoretically attempt reconstruction. Future production deployments should implement formal differential privacy noise or cohort overlap constraints.
