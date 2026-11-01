import tempfile, pathlib, time, secrets
import config
config.DATA_DIR = pathlib.Path(tempfile.mkdtemp())
from src.privacy.engine import scrub
from src.privacy.regex_rules import find_regex_spans
from src.node.dx_vocab import normalize
from src.node.schemas import ScrubbedQuery
from src.node.aggregate import group_summary
from src.node.db import upsert_card
from src.node.node import get_node
from src.node.crypto import sign_query_payload

print("1. UHID leaks:", scrub("UHID 44112233 admitted", pii_values={}).text)
print("2. partial DOB:", scrub("DOB: March 1962", pii_values={}).text)
print("3. dose destroyed:", scrub("Metoprolol 50 mg daily reviewed by Dr Sharma", pii_values={}).text)
print("4. landline caught:", bool(find_regex_spans("call (080) 23456789")))
print("5. age 'for':", scrub("Referred for 64-year-old male", pii_values={}).text)

ang, ckd = normalize("Chronic Stable Angina"), normalize("CKD Stage 3")
def card(i, d, st="Improved"):
    return dict(patient_id=f"P{i}", department="Cardiology", age_bracket="60-69", age_mid=65, gender="M",
        primary_diagnosis=ang.label, dx_concept=ang.id, comorbidities_csv=ckd.label, comorbidity_concepts_csv=ckd.id,
        egfr_band="45-59 (G3a)", status=st, effective_drugs_csv="Metoprolol", days_to_recovery=d,
        treatment_changed=0, change_reason=None, share_status="shared", visit_week="2026-W40", summary_version=1)
peer_hosp = config.HOSPITALS[1] if len(config.HOSPITALS) > 1 else config.HOSPITALS[0]
q = ScrubbedQuery(diagnosis=ang.label, comorbidities=[ckd.label], age_mid=65, requester=peer_hosp)
s = group_summary([card(i, d) for i, d in enumerate([3, 7, 9, 14, 30])], q, hospital=config.HOSPITALS[0])
print("6. n=5 band:", s["matching_cases"], "| recovery:", s["recovery_days"])
s = group_summary([card(i, 10) for i in range(5)] + [card(5, 10, "Unresponsive")], q, hospital=config.HOSPITALS[0])
print("7. true improved=5, published:", s["outcomes"]["improved"], "| band:", s["rate_band"])

H = config.HOSPITALS[0]
for i in range(6): upsert_card(H, card(i, 10))
try:
    rq = ScrubbedQuery(diagnosis=ang.label, comorbidities=[ckd.label], age_mid=65, requester="Rogue Clinic")
    ts, nonce = time.time(), secrets.token_hex(8)
    sig = sign_query_payload("Rogue Clinic", rq.canonical_json(), ts, nonce)
    print("8. rogue requester:", get_node(H).handle_query(rq, sig, ts, nonce)["eligible"], "(True = accepted)")
except Exception as e:
    print("8. rogue requester rejected:", e)
