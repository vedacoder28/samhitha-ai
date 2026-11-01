from src.node.schemas import ScrubbedQuery
from src.node.similarity import relevance_gate
from src.node.aggregate import group_summary
from src.privacy.regex_rules import find_regex_spans

def card(pid, dx, comorbs, status="Improved", changed=0):
    return dict(patient_id=pid, department="Cardiology", age_bracket="60-69", age_mid=65, gender="M",
                primary_diagnosis=dx, comorbidities_csv=comorbs, egfr_band="45-59 (G3a)", status=status,
                effective_drugs_csv="Metoprolol", days_to_recovery=10, treatment_changed=changed,
                change_reason=("Inadequate response" if changed else None), share_status="shared")

q = ScrubbedQuery(diagnosis="Angina", comorbidities=["CKD Stage 3"], age_mid=65, requester="Hospital B")
print("1. Angina query matches 'Fracture of femur + CKD Stage 3':", relevance_gate(q, card("X", "Fracture of femur", "CKD Stage 3")))
q2 = ScrubbedQuery(diagnosis="Type 2 Diabetes", age_mid=65, requester="Hospital B")
print("2. Type 2 Diabetes query matches Type 1 Diabetes:", relevance_gate(q2, card("Y", "Type 1 Diabetes Mellitus", "")))
cards = [card(f"P{i}", "Chronic stable angina", "CKD Stage 3", "Improved" if i < 5 else "Unresponsive", 1 if i < 2 else 0) for i in range(6)]
s = group_summary(cards, q, hospital="Hospital A", requester_is_self=False)
print("3. Peer headline:", s["headline"])
print("   hospital field:", s["hospital"], "| improved_rate:", s["improved_rate"])
for t in ["98450 12345", "98450-12345", "+91 98450 12345"]:
    print("4. Phone", repr(t), "caught by regex:", bool(find_regex_spans("call " + t)))
