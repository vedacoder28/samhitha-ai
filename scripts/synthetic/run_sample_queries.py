"""Run the 3 sample clinical consultation queries in script mode (no UI)."""
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import config
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState
from src.node.node import HospitalNode
from scripts.synthetic.generate_seed import load_credentials


QUERIES = [
    "48 year old male with coronary artery disease and hypertension, dyslipidemia, diabetes",
    "52 year old female with hypertension",
    "type 2 diabetes with CKD stage 3",
]


def run_queries(hospital: str = "Siddaganga Multispeciality Hospital") -> None:
    creds = load_credentials()
    node = HospitalNode(hospital)
    token = None
    if hospital in creds:
        _, token = node.authenticate(creds[hospital])

    print("================================================================================")
    print("                     EVALUATING 3 SAMPLE CONSULTATION QUERIES                   ")
    print(f"Hospital context: {hospital}")
    print("================================================================================\n")

    for i, q in enumerate(QUERIES, 1):
        print(f"Query {i}: \"{q}\"")
        state = ConversationState()
        turn = handle_message(q, state, hospital=hospital, session_token=token)

        board = turn.board or {}
        local_p = board.get("local", {}) or {}
        peers = board.get("peers", []) or []
        public_p = board.get("public", {}) or {}

        local_cohort = local_p.get("matching_cases", 0)
        peer_info = []
        for p in peers:
            p_name = p.get("hospital", "Unknown")
            pub = p.get("published", {}) or {}
            p_band = pub.get("matching_cases", "unknown")
            peer_info.append(f"{p_name} (cohort: {p_band})")

        pm_count = len(public_p.get("pubmed", []))
        mq_count = len(public_p.get("medquad", []))

        print(f"  • Local cohort size: {local_cohort}")
        print(f"  • Qualifying peers: {', '.join(peer_info) if peer_info else 'None'}")
        print(f"  • Public evidence: PubMed returned {pm_count} item(s), MedQuAD returned {mq_count} item(s)")
        print()

    print("================================================================================\n")


if __name__ == "__main__":
    hosp = sys.argv[1] if len(sys.argv) > 1 else "Siddaganga Multispeciality Hospital"
    run_queries(hosp)
