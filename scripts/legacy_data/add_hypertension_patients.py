"""Add 2 realistic synthetic Hypertension patients to each of the 3 hospitals."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.geo.pipeline import run_submit

hospitals_data = [
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "physician": "Dr. Mahadeva Swamy",
        "patients": [
            {
                "pid": "SMH-CAR-0021",
                "name": "Sunita Kulkarni",
                "age": 52,
                "gender": "Female",
                "phone": "+91 98450123 4567",
                "email": "sunita.kulkarni@healthmail.in",
                "address": "Jayanagar 9th Block, Bengaluru, Karnataka 560069",
                "effective_drugs": ["Amlodipine 5mg", "Telmisartan 40mg"],
                "summary": "Adult female presenting with asymptomatic blood pressure elevation detected on routine health checkup. Commenced on calcium channel blocker and ARB with excellent therapeutic response and blood pressure normalization.",
            },
            {
                "pid": "SMH-CAR-0022",
                "name": "Ramesh Deshpande",
                "age": 56,
                "gender": "Male",
                "phone": "+91 98450123 4568",
                "email": "ramesh.deshpande@healthmail.in",
                "address": "Malleshwaram 8th Cross, Bengaluru, Karnataka 560003",
                "effective_drugs": ["Amlodipine 5mg", "Hydrochlorothiazide 12.5mg"],
                "summary": "Adult male with persistent essential hypertension. Prescribed amlodipine with low-dose thiazide diuretic; blood pressure normalized within two weeks.",
            },
        ],
    },
    {
        "hospital": "MS Ramaiah Hospital",
        "physician": "Dr. Harish Ramachandra",
        "patients": [
            {
                "pid": "MSR-CAR-0021",
                "name": "Anuradha Hegde",
                "age": 54,
                "gender": "Female",
                "phone": "+91 98450123 4569",
                "email": "anuradha.hegde@healthmail.in",
                "address": "Indiranagar, Bengaluru, Karnataka 560038",
                "effective_drugs": ["Amlodipine 5mg", "Telmisartan 40mg"],
                "summary": "Adult female diagnosed with essential hypertension. Blood pressure well managed on daily amlodipine and telmisartan combination regimen.",
            },
            {
                "pid": "MSR-CAR-0022",
                "name": "Praveen Rao",
                "age": 58,
                "gender": "Male",
                "phone": "+91 98450123 4570",
                "email": "praveen.rao@healthmail.in",
                "address": "HSR Layout Sector 2, Bengaluru, Karnataka 560102",
                "effective_drugs": ["Telmisartan 40mg", "Amlodipine 10mg"],
                "summary": "Adult male presenting with stage 2 hypertension. Titrated to combination ARB and CCB; achieved target blood pressure with no adverse events.",
            },
        ],
    },
    {
        "hospital": "BGS Multispeciality Hospital",
        "physician": "Dr. Prakash Balagangadharan",
        "patients": [
            {
                "pid": "BGS-CAR-0021",
                "name": "Kavita Shetty",
                "age": 51,
                "gender": "Female",
                "phone": "+91 98450123 4571",
                "email": "kavita.shetty@healthmail.in",
                "address": "Koramangala 4th Block, Bengaluru, Karnataka 560034",
                "effective_drugs": ["Amlodipine 5mg", "Telmisartan 40mg"],
                "summary": "Adult female presenting with elevated blood pressure. Responded favorably to amlodipine and telmisartan therapy with lifestyle modifications.",
            },
            {
                "pid": "BGS-CAR-0022",
                "name": "Suresh Bhat",
                "age": 55,
                "gender": "Male",
                "phone": "+91 98450123 4572",
                "email": "suresh.bhat@healthmail.in",
                "address": "Rajajinagar 2nd Stage, Bengaluru, Karnataka 560010",
                "effective_drugs": ["Amlodipine 5mg", "Hydrochlorothiazide 12.5mg"],
                "summary": "Adult male presenting with primary hypertension. Commenced on combination anti-hypertensive regimen with complete clinical stabilization.",
            },
        ],
    },
]


def main():
    for h_info in hospitals_data:
        hosp = h_info["hospital"]
        doc = h_info["physician"]
        for p in h_info["patients"]:
            rec = {
                "patient_id": p["pid"],
                "hospital": hosp,
                "department": "Cardiology",
                "physician": doc,
                "visit_date": "2026-05-10",
                "personal": {
                    "full_name": p["name"],
                    "dob": f"{1970 + (55 - p['age'])}-06-15",
                    "age": p["age"],
                    "gender": p["gender"],
                    "phone": p["phone"],
                    "email": p["email"],
                    "address": p["address"],
                    "emergency_contact_name": "Spouse",
                    "emergency_contact_phone": "+91 98450999 8888",
                },
                "history": {
                    "past_medical": "Essential hypertension.",
                    "surgical": "None",
                    "family": "Hypertension reported in siblings.",
                    "social": "Non-smoker, active lifestyle.",
                    "current_medications": ", ".join(p["effective_drugs"]),
                },
                "clinical": {
                    "primary_diagnosis": "Hypertension",
                    "comorbidities": [],
                    "allergies": [],
                    "vitals": {
                        "bp_systolic": 146,
                        "bp_diastolic": 90,
                        "creatinine": 0.9,
                        "egfr": 88.0,
                        "glucose": 95,
                    },
                    "effective_drugs": p["effective_drugs"],
                    "contraindicated_drugs": [],
                },
                "uploads": [],
                "timeline": [
                    {
                        "day_offset": 0,
                        "interval": "Initial Presentation",
                        "vitals": "BP 148/92, HR 74",
                        "interventions": "ECG, routine lab work, initiated Amlodipine and Telmisartan",
                    },
                    {
                        "day_offset": 10,
                        "interval": "Day 10 Follow-up",
                        "vitals": "BP 124/80, HR 70",
                        "interventions": "BP target achieved; continue maintenance regimen",
                    },
                ],
                "outcome": {
                    "status": "Improved",
                    "effective_drugs": p["effective_drugs"],
                    "contraindicated_drugs": [],
                    "summary": p["summary"],
                    "days_to_recovery": 10,
                    "admitted_30d": 0,
                    "admitted_or_readmitted_30d": False,
                    "treatment_changed": False,
                    "change_reason": None,
                },
            }
            res = run_submit(rec)
            print(f"Ingested {p['pid']} ({hosp}): status={res.get('card', {}).get('status')}")


if __name__ == "__main__":
    main()
