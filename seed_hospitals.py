"""Seed 15 clinically rich records across Siddaganga, MS Ramaiah, and BGS Hospitals.

Run directly via:
    python seed_hospitals.py
"""
import os
import sys
from datetime import date
from typing import Any

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from src.geo.pipeline import run_submit
from src.node.auth import has_code, set_code
from src.node.db import init_db


import secrets

DATASETS: list[dict[str, Any]] = [
    # =========================================================================
    # HOSPITAL 1: Siddaganga Multispeciality Hospital (SMH)
    # =========================================================================
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "department": "Cardiology",
        "physician": "Dr. Manjunath Swamy",
        "visit_date": "2026-10-15",
        "personal": {
            "full_name": "Ramesh Kumar",
            "age": 62,
            "gender": "Male",
            "dob": "1964-04-12",
            "phone": "+91 98450 12345",
            "email": "ramesh.kumar64@gmail.com",
            "address": "B.H. Road, Tumakuru, Karnataka 572102",
            "emergency_contact_name": "Suresh Kumar (Son) +91 98450 12346",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Chronic stable angina for 3 years, Stage 3 CKD diagnosed 2024, essential hypertension for 10 years.",
            "family": "Father had MI at age 58. Mother had Type 2 Diabetes.",
            "surgical": "Percutaneous coronary intervention (PCI with DES to LAD) in 2021.",
            "social": "Non-smoker, retired school teacher.",
            "current_medications": "Aspirin 75mg OD, Atorvastatin 40mg HS, Metoprolol Succinate 50mg OD, Amlodipine 5mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Stable Angina",
            "comorbidities": ["CKD Stage 3", "Hypertension"],
            "allergies": ["Penicillin"],
            "vitals": {
                "bp_systolic": 138,
                "bp_diastolic": 86,
                "creatinine": 1.6,
                "egfr": 48.0,
                "glucose": 112,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Exertional retrosternal angina (CCS Class III) refractory to beta-blockers", "Vitals": "BP 138/86, HR 68", "Interventions": "Initiated Ranolazine 500mg BD; avoided high-dose nitrates"},
            {"Day": 7, "Symptoms": "Anginal frequency reduced from 5/week to 1/week; renal panel stable", "Vitals": "BP 132/82, HR 66", "Interventions": "Maintained Ranolazine 500mg BD"},
            {"Day": 14, "Symptoms": "Complete resolution of rest symptoms; functional capacity improved to CCS Class I", "Vitals": "BP 128/80, HR 64", "Interventions": "Discharged on maintenance therapy; OPD review at 1 month"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Ranolazine 500mg BD", "Metoprolol Succinate 50mg"],
            "contraindicated_drugs": ["High-dose Nitrates (hypotension risk)"],
            "days_to_recovery": 14,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "62-year-old male with chronic stable angina and CKD stage 3. Addition of Ranolazine 500mg twice daily provided rapid symptomatic angina relief without compromising renal clearance or provoking bradycardia. Functional recovery achieved in 14 days.",
        },
    },
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "department": "Cardiology",
        "physician": "Dr. Shilpa Shivakumar",
        "visit_date": "2026-10-18",
        "personal": {
            "full_name": "Sunita Rao",
            "age": 58,
            "gender": "Female",
            "dob": "1968-08-25",
            "phone": "+91 94481 23456",
            "email": "sunita.rao58@outlook.com",
            "address": "SS Puram, Tumakuru, Karnataka 572103",
            "emergency_contact_name": "Mahesh Rao (Husband) +91 94481 23457",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Heart failure with preserved ejection fraction (HFpEF, LVEF 52%), paroxysmal Atrial Fibrillation.",
            "family": "Maternal history of stroke and hypertension.",
            "surgical": "None.",
            "social": "Homemaker, vegetarian diet.",
            "current_medications": "Furosemide 20mg OD, Telmisartan 40mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Heart Failure",
            "comorbidities": ["Atrial Fibrillation", "Hypertension"],
            "allergies": ["Sulfa drugs"],
            "vitals": {
                "bp_systolic": 142,
                "bp_diastolic": 88,
                "creatinine": 1.1,
                "egfr": 68.0,
                "glucose": 105,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Orthopnea, bilateral lower limb edema (2+), palpitation episodes", "Vitals": "BP 142/88, HR 92 irregularly irregular", "Interventions": "Switched Telmisartan to Sacubitril/Valsartan 24/26mg BD; added Empagliflozin 10mg OD; Apixaban 5mg BD"},
            {"Day": 10, "Symptoms": "Edema resolved, orthopnea subsided, heart rate controlled", "Vitals": "BP 124/76, HR 74 irregular", "Interventions": "Titrated Sacubitril/Valsartan to 49/51mg BD"},
            {"Day": 21, "Symptoms": "Euvolemic status confirmed, 6-minute walk distance improved by 85m", "Vitals": "BP 120/78, HR 70", "Interventions": "Maintenance therapy finalized"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Sacubitril/Valsartan", "Empagliflozin", "Apixaban"],
            "contraindicated_drugs": ["Diltiazem (HF caution)"],
            "days_to_recovery": 21,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "58-year-old female presenting with HFpEF exacerbation and paroxysmal atrial fibrillation. Guideline-directed medical therapy initiation with Sacubitril/Valsartan, SGLT2 inhibitor (Empagliflozin), and Apixaban achieved rapid decongestion, symptom resolution, and stroke risk prophylaxis.",
        },
    },
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "department": "Nephrology",
        "physician": "Dr. Chethan Patil",
        "visit_date": "2026-10-12",
        "personal": {
            "full_name": "Manjunath Gowda",
            "age": 67,
            "gender": "Male",
            "dob": "1959-11-03",
            "phone": "+91 98801 34567",
            "email": "m.gowda59@rediffmail.com",
            "address": "Gubbi Gate, Tumakuru, Karnataka 572101",
            "emergency_contact_name": "Shantha Gowda (Wife) +91 98801 34568",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Longstanding Type 2 Diabetes (22 years), Diabetic Kidney Disease stage 4, macroalbuminuria.",
            "family": "Sister on maintenance hemodialysis.",
            "surgical": "Cataract surgery bilateral (2022).",
            "social": "Agriculturalist, retired.",
            "current_medications": "Metformin discontinued earlier, Glimepiride 1mg OD, Amlodipine 10mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "CKD Stage 3",
            "comorbidities": ["Type 2 Diabetes", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 150,
                "bp_diastolic": 92,
                "creatinine": 2.4,
                "egfr": 28.0,
                "glucose": 164,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Fatigue, mild periorbital puffiness, worsening glycemic spikes", "Vitals": "BP 150/92, Creat 2.4, eGFR 28", "Interventions": "Stopped Glimepiride; initiated Linagliptin 5mg OD; added Torsemide 10mg OD; dietary potassium restriction"},
            {"Day": 15, "Symptoms": "Puffiness regressed, blood sugars stabilized without hypoglycemia", "Vitals": "BP 136/84, Creat 2.3", "Interventions": "Continued Linagliptin 5mg OD, added Sodium Bicarbonate 500mg BD"},
            {"Day": 30, "Symptoms": "Renal parameters stabilized, eGFR preserved at 29 mL/min", "Vitals": "BP 130/80, Glucose 128", "Interventions": "Established routine nephrology follow-up every 8 weeks"},
        ],
        "outcome": {
            "status": "Stable",
            "effective_drugs": ["Linagliptin 5mg", "Torsemide 10mg"],
            "contraindicated_drugs": ["Metformin (eGFR < 30)", "NSAIDs"],
            "days_to_recovery": 30,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Contraindication",
            "summary": "67-year-old diabetic male with advanced CKD (Stage 4, eGFR 28 mL/min). Sulfonylurea safely transitioned to Linagliptin (no renal dose adjustment required) combined with loop diuretic titration. Blood pressure and metabolic parameters successfully stabilized without dialysis indication.",
        },
    },
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "department": "Endocrinology",
        "physician": "Dr. Archana Deshmukh",
        "visit_date": "2026-10-20",
        "personal": {
            "full_name": "Lakshmi Devi",
            "age": 52,
            "gender": "Female",
            "dob": "1974-03-14",
            "phone": "+91 97312 45678",
            "email": "lakshmi.devi74@gmail.com",
            "address": "Batawadi, Tumakuru, Karnataka 572107",
            "emergency_contact_name": "Girish D (Brother) +91 97312 45679",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Type 2 Diabetes Mellitus for 8 years (HbA1c 9.4%), severe mixed hyperlipidemia.",
            "family": "Mother and two maternal aunts with T2DM and early CAD.",
            "surgical": "Appendectomy (2008).",
            "social": "Bank employee, sedentary lifestyle.",
            "current_medications": "Metformin 1000mg BD, Glimepiride 2mg BD.",
        },
        "clinical": {
            "primary_diagnosis": "Type 2 Diabetes",
            "comorbidities": ["Hyperlipidemia", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 136,
                "bp_diastolic": 84,
                "creatinine": 0.8,
                "egfr": 95.0,
                "glucose": 240,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Polyuria, nocturia, postprandial fatigue, uncontrolled hyperglycemia", "Vitals": "FBS 210, PPBS 290, HbA1c 9.4%", "Interventions": "Tapered Glimepiride; introduced oral Semaglutide 3mg OD; added Rosuvastatin 20mg HS"},
            {"Day": 10, "Symptoms": "Mild transient nausea on day 2-4, now resolved; glycemic readings dropping", "Vitals": "FBS 145, PPBS 180", "Interventions": "Escalated oral Semaglutide to 7mg OD"},
            {"Day": 18, "Symptoms": "Fasting glucose normalized to 110 mg/dL, weight reduced by 2.2 kg", "Vitals": "BP 122/78, PPBS 142", "Interventions": "Target HbA1c < 7.0% within 3 months; lifestyle counseling"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Semaglutide 7mg", "Metformin 1000mg BD", "Rosuvastatin 20mg"],
            "contraindicated_drugs": [],
            "days_to_recovery": 18,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "52-year-old female with secondary sulfonylurea failure and high atherosclerotic cardiovascular risk. Successfully transitioned to GLP-1 receptor agonist therapy (Semaglutide) with high-intensity statin, yielding pronounced glycemic control and weight reduction with excellent tolerance.",
        },
    },
    {
        "hospital": "Siddaganga Multispeciality Hospital",
        "department": "Neurology",
        "physician": "Dr. Naveen Kumar S",
        "visit_date": "2026-10-10",
        "personal": {
            "full_name": "Suresh Patil",
            "age": 64,
            "gender": "Male",
            "dob": "1962-07-19",
            "phone": "+91 96113 56789",
            "email": "spatil.tumkur@yahoo.com",
            "address": "Ashok Nagar, Tumakuru, Karnataka 572102",
            "emergency_contact_name": "Deepa Patil (Daughter) +91 96113 56780",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Acute ischemic stroke (right MCA territory) presented within subacute window, Grade 2 hypertension.",
            "family": "No known hereditary neurological disorders.",
            "surgical": "None.",
            "social": "Former smoker (quit 5 years ago).",
            "current_medications": "Aspirin 150mg OD, Amlodipine 5mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Hypertension",
            "comorbidities": ["Hyperlipidemia"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 164,
                "bp_diastolic": 98,
                "creatinine": 1.0,
                "egfr": 78.0,
                "glucose": 134,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Left hemiparesis (power 3/5 upper, 4/5 lower), mild dysarthria", "Vitals": "BP 164/98, NIHSS 6", "Interventions": "MRI confirmed non-hemorrhagic right MCA infarct; initiated Dual Antiplatelet Therapy (Aspirin + Clopidogrel) and Atorvastatin 80mg"},
            {"Day": 14, "Symptoms": "Motor strength improved to 4+/5; speech articulation clear", "Vitals": "BP 132/84, NIHSS 2", "Interventions": "Switched to single antiplatelet Clopidogrel 75mg; added Telmisartan 40mg"},
            {"Day": 28, "Symptoms": "Independent ambulation achieved, mRS score 1 (minimal residual deficit)", "Vitals": "BP 126/80", "Interventions": "Outpatient neuro-physiotherapy protocol continued"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Clopidogrel 75mg", "Atorvastatin 80mg", "Telmisartan 40mg"],
            "contraindicated_drugs": ["Anticoagulation in acute phase (large infarct rule out)"],
            "days_to_recovery": 28,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": False,
            "change_reason": None,
            "summary": "64-year-old male with acute right MCA ischemic stroke and untreated hypertension. Early antiplatelet loading, high-potency statin therapy, and gradual blood pressure normalization fostered rapid neurological recovery with functional independence by week 4.",
        },
    },

    # =========================================================================
    # HOSPITAL 2: MS Ramaiah Hospital (MSR)
    # =========================================================================
    {
        "hospital": "MS Ramaiah Hospital",
        "department": "Cardiology",
        "physician": "Dr. Pradeep Narayan",
        "visit_date": "2026-10-14",
        "personal": {
            "full_name": "Anand Murthy",
            "age": 65,
            "gender": "Male",
            "dob": "1961-09-15",
            "phone": "+91 98451 67890",
            "email": "anand.murthy@msramaiah.org",
            "address": "Mathikere, Bengaluru, Karnataka 560054",
            "emergency_contact_name": "Suma Murthy (Wife) +91 98451 67891",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Chronic stable angina with moderate renal insufficiency (CKD Stage 3), multi-vessel CAD managed medically.",
            "family": "Strong family history of ischemic heart disease (father and elder brother).",
            "surgical": "CABG (LIMA to LAD, SVG to OM) in 2017.",
            "social": "Non-smoker, teetotaler, retired scientist.",
            "current_medications": "Carvedilol 25mg BD, Aspirin 75mg OD, Isosorbide Mononitrate 30mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Stable Angina",
            "comorbidities": ["CKD Stage 3", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 134,
                "bp_diastolic": 82,
                "creatinine": 1.7,
                "egfr": 44.0,
                "glucose": 118,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Recurrent angina on walking 100 meters despite nitrate and beta-blocker therapy; nitrate-induced headaches", "Vitals": "BP 134/82, HR 62", "Interventions": "Tapered Isosorbide Mononitrate; initiated Ranolazine 500mg BD; maintained Carvedilol"},
            {"Day": 6, "Symptoms": "Headaches resolved completely; angina threshold extended to 400 meters", "Vitals": "BP 128/78, HR 60", "Interventions": "Creatinine re-evaluated: stable at 1.7 mg/dL; continued Ranolazine"},
            {"Day": 12, "Symptoms": "Zero angina episodes over preceding 5 days; excellent drug tolerance", "Vitals": "BP 122/76, HR 62", "Interventions": "Discharged on stable secondary prophylaxis regimen"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Ranolazine 500mg BD", "Carvedilol 25mg BD"],
            "contraindicated_drugs": ["Long-acting Nitrates (intolerable cephalea)"],
            "days_to_recovery": 12,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Adverse reaction",
            "summary": "65-year-old post-CABG male with recurrent microvascular angina, CKD stage 3, and debilitating nitrate-induced headaches. Switching from nitrates to Ranolazine 500mg BD eliminated headaches, restored exercise tolerance, and preserved renal function over a 12-day titration window.",
        },
    },
    {
        "hospital": "MS Ramaiah Hospital",
        "department": "Cardiology",
        "physician": "Dr. Harish Joshi",
        "visit_date": "2026-10-17",
        "personal": {
            "full_name": "Priya Sharma",
            "age": 54,
            "gender": "Female",
            "dob": "1972-06-18",
            "phone": "+91 98452 78901",
            "email": "priya.sharma@gmail.com",
            "address": "New BEL Road, Bengaluru, Karnataka 560054",
            "emergency_contact_name": "Rohan Sharma (Son) +91 98452 78902",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Recurrent paroxysmal atrial fibrillation, mild systemic hypertension.",
            "family": "Mother had valvular atrial fibrillation.",
            "surgical": "None.",
            "social": "Software engineer, reports chronic workplace stress.",
            "current_medications": "Amiodarone 200mg OD started 4 weeks ago, Telmisartan 20mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Atrial Fibrillation",
            "comorbidities": ["Hypertension"],
            "allergies": ["Iodine / Contrast media"],
            "vitals": {
                "bp_systolic": 122,
                "bp_diastolic": 76,
                "creatinine": 0.9,
                "egfr": 82.0,
                "glucose": 98,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Severe lightheadedness, fatigue; ECG revealed marked QTc prolongation (510 ms) on Amiodarone", "Vitals": "BP 122/76, HR 52, QTc 510ms", "Interventions": "Amiodarone promptly discontinued due to cardiotoxicity; telemetry monitoring initiated"},
            {"Day": 4, "Symptoms": "QTc normalized to 440 ms; started rate control with Diltiazem CD 120mg OD plus Dabigatran 150mg BD", "Vitals": "BP 118/74, HR 72, QTc 438ms", "Interventions": "Telemetry continued, potassium and magnesium normalized"},
            {"Day": 9, "Symptoms": "Asymptomatic, heart rate well controlled at 68-76 bpm in sinus rhythm", "Vitals": "BP 120/75, HR 72", "Interventions": "Discharged on safe rate-control and direct oral anticoagulant strategy"},
        ],
        "outcome": {
            "status": "Adverse Reaction",
            "effective_drugs": ["Diltiazem CD 120mg", "Dabigatran 150mg BD"],
            "contraindicated_drugs": ["Amiodarone (severe QTc prolongation)"],
            "days_to_recovery": 9,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Adverse reaction",
            "summary": "54-year-old female with paroxysmal AF who developed drug-induced QTc prolongation (>500 ms) secondary to Amiodarone. Amiodarone cessation and replacement with rate-limiting calcium antagonist (Diltiazem) and Dabigatran prevented ventricular tachyarrhythmias and re-established clinical stability.",
        },
    },
    {
        "hospital": "MS Ramaiah Hospital",
        "department": "Nephrology",
        "physician": "Dr. Sandeep Kumar M",
        "visit_date": "2026-10-11",
        "personal": {
            "full_name": "Venkatesh Prasad",
            "age": 70,
            "gender": "Male",
            "dob": "1956-02-08",
            "phone": "+91 98453 89012",
            "email": "vprasad.blr@gmail.com",
            "address": "Sanjay Nagar, Bengaluru, Karnataka 560094",
            "emergency_contact_name": "Kavitha Prasad (Daughter) +91 98453 89013",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Chronic hypertensive nephrosclerosis, recurrent hyperkalemia episodes on RAAS inhibitors, CKD Stage 3b.",
            "family": "Father died of end-stage renal disease.",
            "surgical": "TURP for benign prostatic hyperplasia (2020).",
            "social": "Retired civil servant.",
            "current_medications": "Amlodipine 10mg OD, Clonidine 0.1mg TDS.",
        },
        "clinical": {
            "primary_diagnosis": "CKD Stage 3",
            "comorbidities": ["Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 158,
                "bp_diastolic": 96,
                "creatinine": 2.1,
                "egfr": 33.0,
                "glucose": 104,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Resistant hypertension (158/96 mmHg), bilateral pedal edema, serum potassium 5.6 mEq/L", "Vitals": "BP 158/96, K+ 5.6, Creat 2.1", "Interventions": "Initiated Patiromer 8.4g OD (potassium binder); added Chlorthalidone 12.5mg OD; started Telmisartan 20mg"},
            {"Day": 8, "Symptoms": "Potassium decreased to 4.6 mEq/L; BP improved to 138/86 mmHg", "Vitals": "BP 138/86, K+ 4.6, eGFR 34", "Interventions": "Maintained Patiromer, titrated Telmisartan to 40mg OD for renoprotection"},
            {"Day": 16, "Symptoms": "Blood pressure fully controlled at 128/80 mmHg with normal electrolytes", "Vitals": "BP 128/80, K+ 4.4, Creat 2.0", "Interventions": "Renal clinic review scheduled at 6 weeks"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Patiromer 8.4g", "Chlorthalidone 12.5mg", "Telmisartan 40mg"],
            "contraindicated_drugs": ["Potassium-sparing diuretics (Spironolactone)"],
            "days_to_recovery": 16,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "70-year-old male with Stage 3b CKD, resistant hypertension, and recurrent hyperkalemia. Introduction of the non-absorbed potassium binder Patiromer allowed safe reintroduction of guideline-directed ARB therapy, unlocking substantial blood pressure and proteinuria control.",
        },
    },
    {
        "hospital": "MS Ramaiah Hospital",
        "department": "Endocrinology",
        "physician": "Dr. Deepthi Rao",
        "visit_date": "2026-10-19",
        "personal": {
            "full_name": "Geetha Narayan",
            "age": 49,
            "gender": "Female",
            "dob": "1977-12-05",
            "phone": "+91 98454 90123",
            "email": "geetha.narayan@gmail.com",
            "address": "RMV 2nd Stage, Bengaluru, Karnataka 560094",
            "emergency_contact_name": "Narayan K (Husband) +91 98454 90124",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Severe metabolic syndrome, poorly managed T2DM, presented in early diabetic ketoacidosis (DKA).",
            "family": "Both parents have diabetes and ischemic heart disease.",
            "surgical": "Cholecystectomy (2018).",
            "social": "School principal, high work stress.",
            "current_medications": "Irregular Metformin 500mg.",
        },
        "clinical": {
            "primary_diagnosis": "Type 2 Diabetes",
            "comorbidities": ["Hyperlipidemia", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 130,
                "bp_diastolic": 80,
                "creatinine": 1.2,
                "egfr": 72.0,
                "glucose": 380,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Nausea, vomiting, Kussmaul breathing, blood glucose 380 mg/dL, positive urine ketones", "Vitals": "BP 130/80, pH 7.28, HCO3 14", "Interventions": "ICU admission; regular IV insulin infusion (0.1 U/kg/hr) + aggressive IV crystalloid rehydration"},
            {"Day": 3, "Symptoms": "Ketosis resolved, anion gap normalized, tolerating oral diet", "Vitals": "Glucose 160, HCO3 23", "Interventions": "Transitioned to subcutaneous basal-bolus insulin: Glargine 18U HS + Aspart 6U TID"},
            {"Day": 7, "Symptoms": "Pre-prandial sugars stable (100-130 mg/dL); education on carb counting completed", "Vitals": "BP 122/78, Glucose 118", "Interventions": "Discharged on basal insulin + Metformin 1000mg BD; outpatient CGM monitoring"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Insulin Glargine", "Insulin Aspart", "Metformin 1000mg"],
            "contraindicated_drugs": ["SGLT2 inhibitors (due to recent DKA history)"],
            "days_to_recovery": 7,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "49-year-old female with acute DKA secondary to unmanaged diabetes. Intensive intravenous insulin protocol achieved rapid closure of anion gap, followed by transition to basal-bolus regimen and metformin, restoring metabolic balance in 7 days.",
        },
    },
    {
        "hospital": "MS Ramaiah Hospital",
        "department": "Neurology",
        "physician": "Dr. Vivek Murthy",
        "visit_date": "2026-10-13",
        "personal": {
            "full_name": "Rajesh Hegde",
            "age": 61,
            "gender": "Male",
            "dob": "1965-05-20",
            "phone": "+91 98455 01234",
            "email": "rhegde.blr@gmail.com",
            "address": "Sadashivanagar, Bengaluru, Karnataka 560080",
            "emergency_contact_name": "Anita Hegde (Wife) +91 98455 01235",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Focal epilepsy with impaired awareness secondary to cortical gliosis from prior infarct (2023).",
            "family": "No history of epilepsy in immediate family.",
            "surgical": "None.",
            "social": "Chartered accountant.",
            "current_medications": "Phenytoin 300mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Hypertension",
            "comorbidities": ["Hyperlipidemia"],
            "allergies": ["Phenytoin (gingival hyperplasia, ataxia)"],
            "vitals": {
                "bp_systolic": 138,
                "bp_diastolic": 86,
                "creatinine": 1.0,
                "egfr": 79.0,
                "glucose": 115,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Breakthrough focal seizures (3 in 48 hours), severe gingival hyperplasia and ataxia from toxic Phenytoin level (28 mcg/mL)", "Vitals": "BP 138/86, Ataxia present", "Interventions": "Phenytoin tapering initiated; loaded Levetiracetam 1000mg IV followed by 750mg BD"},
            {"Day": 10, "Symptoms": "Zero further seizures; ataxia completely resolved as Phenytoin cleared", "Vitals": "BP 130/82", "Interventions": "Added Lacosamide 50mg BD for synergistic focal seizure control"},
            {"Day": 25, "Symptoms": "Seizure-free for 24 consecutive days; cognitive sharpness restored; EEG background normalized", "Vitals": "BP 124/80", "Interventions": "Maintained on Levetiracetam 750mg BD + Lacosamide 100mg BD"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Levetiracetam 750mg BD", "Lacosamide 100mg BD"],
            "contraindicated_drugs": ["Phenytoin (neurotoxicity and gingival hypertrophy)"],
            "days_to_recovery": 25,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Adverse reaction",
            "summary": "61-year-old male with post-stroke focal epilepsy and Phenytoin toxicity. Successful withdrawal of Phenytoin and substitution with Levetiracetam plus Lacosamide completely halted seizure activity, eliminated neurotoxicity, and restored full functional cognition.",
        },
    },

    # =========================================================================
    # HOSPITAL 3: BGS Multispeciality Hospital (BGS)
    # =========================================================================
    {
        "hospital": "BGS Multispeciality Hospital",
        "department": "Cardiology",
        "physician": "Dr. Raghavendra Bhat",
        "visit_date": "2026-10-16",
        "personal": {
            "full_name": "Krishnamurthy Bhat",
            "age": 63,
            "gender": "Male",
            "dob": "1963-01-22",
            "phone": "+91 94490 12345",
            "email": "kmbhat.kengeri@gmail.com",
            "address": "Kengeri Satellite Town, Bengaluru, Karnataka 560060",
            "emergency_contact_name": "Radha Bhat (Wife) +91 94490 12346",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Coronary microvascular disease (INOCA), stable angina CCS II, stage 3 CKD.",
            "family": "Father died of myocardial infarction at age 62.",
            "surgical": "Coronary angiography (2025) showed non-obstructive CAD with microvascular spasm.",
            "social": "Retired postal officer.",
            "current_medications": "Bisoprolol 5mg OD, Atorvastatin 20mg HS.",
        },
        "clinical": {
            "primary_diagnosis": "Stable Angina",
            "comorbidities": ["CKD Stage 3", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 132,
                "bp_diastolic": 80,
                "creatinine": 1.5,
                "egfr": 50.0,
                "glucose": 108,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Recurrent retrosternal tightness with cold exertion; baseline resting HR 78 bpm", "Vitals": "BP 132/80, HR 78", "Interventions": "Added Ranolazine 500mg BD; titrated Bisoprolol to 7.5mg OD; lifestyle cardiac rehab"},
            {"Day": 5, "Symptoms": "Marked reduction in daily angina episodes; no postural drop in BP", "Vitals": "BP 126/78, HR 64", "Interventions": "Continued Ranolazine 500mg BD"},
            {"Day": 10, "Symptoms": "Completely free of angina on moderate treadmill exertion; renal labs stable", "Vitals": "BP 124/76, HR 62", "Interventions": "Discharged with OPD review in 6 weeks"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Ranolazine 500mg BD", "Bisoprolol 7.5mg OD"],
            "contraindicated_drugs": [],
            "days_to_recovery": 10,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": False,
            "change_reason": None,
            "summary": "63-year-old male with microvascular angina (INOCA) and stage 3 chronic kidney disease. First-line addition of late sodium channel blocker Ranolazine combined with beta-blocker achieved rapid symptomatic relief without adverse hemodynamic effects or renal decrement.",
        },
    },
    {
        "hospital": "BGS Multispeciality Hospital",
        "department": "Cardiology",
        "physician": "Dr. Girish Gowda",
        "visit_date": "2026-10-18",
        "personal": {
            "full_name": "Shobha Rani",
            "age": 69,
            "gender": "Female",
            "dob": "1957-08-11",
            "phone": "+91 94491 23456",
            "email": "shobharani.bgs@gmail.com",
            "address": "Ullal Main Road, Bengaluru, Karnataka 560056",
            "emergency_contact_name": "Prakash (Son) +91 94491 23457",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Ischemic cardiomyopathy, NYHA Class III congestive heart failure (LVEF 30%), Type 2 Diabetes.",
            "family": "Mother had congestive cardiac failure.",
            "surgical": "PCI to LAD and LCx (2019).",
            "social": "Homemaker.",
            "current_medications": "Furosemide 40mg OD, Ramipril 2.5mg OD, Carvedilol 6.25mg BD.",
        },
        "clinical": {
            "primary_diagnosis": "Heart Failure",
            "comorbidities": ["Type 2 Diabetes", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 118,
                "bp_diastolic": 72,
                "creatinine": 1.3,
                "egfr": 55.0,
                "glucose": 145,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Paroxysmal nocturnal dyspnea, bilateral crepitations, jugular venous distension 4cm", "Vitals": "BP 118/72, HR 88, SpO2 93%", "Interventions": "IV Furosemide 40mg BD; transitioned Ramipril to Sacubitril/Valsartan 24/26mg; initiated Dapagliflozin 10mg OD"},
            {"Day": 8, "Symptoms": "Significant diuresis (net -3.5L over 7 days), lungs clear on auscultation", "Vitals": "BP 112/70, HR 72, SpO2 98%", "Interventions": "Added Spironolactone 25mg OD; switched to oral Torsemide 20mg OD"},
            {"Day": 19, "Symptoms": "NYHA functional class improved from Class III to Class I/II; walking 1 km without dyspnea", "Vitals": "BP 114/72, HR 68", "Interventions": "Discharged on guideline-directed quadruple medical therapy"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Sacubitril/Valsartan", "Dapagliflozin 10mg", "Spironolactone 25mg", "Torsemide 20mg"],
            "contraindicated_drugs": ["Non-dihydropyridine CCBs"],
            "days_to_recovery": 19,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "69-year-old female with decompensated heart failure with reduced ejection fraction (HFrEF) and diabetes. Comprehensive quadruple GDMT implementation (ARNI + SGLT2i + MRA + beta-blocker) produced rapid decongestion and functional improvement over 19 days.",
        },
    },
    {
        "hospital": "BGS Multispeciality Hospital",
        "department": "Nephrology",
        "physician": "Dr. Muralidhar K",
        "visit_date": "2026-10-13",
        "personal": {
            "full_name": "Chandrashekariah",
            "age": 73,
            "gender": "Male",
            "dob": "1953-04-09",
            "phone": "+91 94492 34567",
            "email": "cshekhar.bgs@yahoo.com",
            "address": "Rajarajeshwari Nagar, Bengaluru, Karnataka 560098",
            "emergency_contact_name": "Nandish C (Son) +91 94492 34568",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Chronic Kidney Disease Stage 3b (eGFR 35 mL/min), renal anemia (Hb 8.9 g/dL), secondary hyperparathyroidism.",
            "family": "No renal cysts or hereditary nephropathies.",
            "surgical": "None.",
            "social": "Retired civil engineer.",
            "current_medications": "Telmisartan 40mg OD, Torsemide 10mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "CKD Stage 3",
            "comorbidities": ["Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 144,
                "bp_diastolic": 86,
                "creatinine": 2.0,
                "egfr": 35.0,
                "glucose": 102,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Significant exertional breathlessness, pallor, fatigue, Hb 8.9 g/dL, Ferritin 80 ng/mL", "Vitals": "BP 144/86, Hb 8.9", "Interventions": "Started Darbepoetin alfa 25 mcg subcutaneous every 2 weeks; IV Ferric Carboxymaltose 500mg single dose; Calcium Acetate 667mg TID with meals"},
            {"Day": 15, "Symptoms": "Fatigue improved, reticulocyte count increased to 2.8%", "Vitals": "BP 136/82", "Interventions": "Second dose of Darbepoetin alfa administered"},
            {"Day": 35, "Symptoms": "Hemoglobin risen to 11.2 g/dL; energy levels substantially restored; eGFR stable at 36 mL/min", "Vitals": "BP 130/80, Hb 11.2, Creat 1.9", "Interventions": "Darbepoetin maintenance scheduled once monthly"},
        ],
        "outcome": {
            "status": "Stable",
            "effective_drugs": ["Darbepoetin alfa", "Ferric Carboxymaltose", "Calcium Acetate"],
            "contraindicated_drugs": ["NSAIDs"],
            "days_to_recovery": 35,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": False,
            "change_reason": None,
            "summary": "73-year-old male with symptomatic anemia of chronic kidney disease (Stage 3b). Correction with erythropoietin-stimulating agent (Darbepoetin) and parenteral iron repletion successfully increased hemoglobin from 8.9 to 11.2 g/dL and halted renal progression without hypertensive crisis.",
        },
    },
    {
        "hospital": "BGS Multispeciality Hospital",
        "department": "Endocrinology",
        "physician": "Dr. Sneha Hegde",
        "visit_date": "2026-10-15",
        "personal": {
            "full_name": "Meenakshi Sundaram",
            "age": 56,
            "gender": "Female",
            "dob": "1970-10-30",
            "phone": "+91 94493 45678",
            "email": "meenakshi.s@gmail.com",
            "address": "Nagarbhavi 2nd Stage, Bengaluru, Karnataka 560072",
            "emergency_contact_name": "Sundaram V (Husband) +91 94493 45679",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Uncontrolled Type 2 Diabetes for 11 years (HbA1c 8.8%), diabetic peripheral neuropathy with burning feet.",
            "family": "Mother had diabetic foot ulcer.",
            "surgical": "Total abdominal hysterectomy (2016).",
            "social": "College lecturer.",
            "current_medications": "Metformin 1000mg BD, Teneligliptin 20mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Type 2 Diabetes",
            "comorbidities": ["Hyperlipidemia", "Hypertension"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 134,
                "bp_diastolic": 82,
                "creatinine": 0.9,
                "egfr": 86.0,
                "glucose": 215,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Painful burning paresthesias in distal lower extremities, sleep disruption, FBS 190, PPBS 265", "Vitals": "BP 134/82, PPBS 265", "Interventions": "Switched Teneligliptin to Dulaglutide 0.75mg weekly subcutaneous; added Pregabalin 75mg HS for neuropathic pain"},
            {"Day": 10, "Symptoms": "Neuropathic pain reduced by 60%; postprandial glucose declining", "Vitals": "PPBS 175", "Interventions": "Escalated Dulaglutide to 1.5mg weekly"},
            {"Day": 20, "Symptoms": "Fasting blood sugar 108 mg/dL; sleeping comfortably through the night; 1.8 kg weight loss", "Vitals": "BP 122/78, FBS 108, PPBS 140", "Interventions": "Target HbA1c < 7.0% achievable; continued Pregabalin maintenance"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Dulaglutide 1.5mg", "Pregabalin 75mg", "Metformin 1000mg"],
            "contraindicated_drugs": [],
            "days_to_recovery": 20,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": True,
            "change_reason": "Inadequate response",
            "summary": "56-year-old female with uncontrolled diabetes and painful peripheral neuropathy. Introduction of once-weekly Dulaglutide together with bedtime Pregabalin rapidly restored glycemic control, relieved neuropathic discomfort, and stimulated beneficial weight reduction.",
        },
    },
    {
        "hospital": "BGS Multispeciality Hospital",
        "department": "Neurology",
        "physician": "Dr. Anand Teertha",
        "visit_date": "2026-10-12",
        "personal": {
            "full_name": "Basavaraj K",
            "age": 59,
            "gender": "Male",
            "dob": "1967-06-04",
            "phone": "+91 94494 56789",
            "email": "basavaraj.k@gmail.com",
            "address": "Vijayanagar, Bengaluru, Karnataka 560040",
            "emergency_contact_name": "Vijayalakshmi (Wife) +91 94494 56780",
            "emergency_contact_phone": "",
        },
        "history": {
            "past_medical": "Two episodes of transient ischemic attack (TIA - amaurosis fugax left eye), severe internal carotid stenosis (75% left ICA), hypertension.",
            "family": "Father had ischemic stroke at age 66.",
            "surgical": "None.",
            "social": "Businessman, non-smoker.",
            "current_medications": "Aspirin 75mg OD, Telmisartan 40mg OD.",
        },
        "clinical": {
            "primary_diagnosis": "Hypertension",
            "comorbidities": ["Hyperlipidemia"],
            "allergies": [],
            "vitals": {
                "bp_systolic": 152,
                "bp_diastolic": 90,
                "creatinine": 1.1,
                "egfr": 76.0,
                "glucose": 120,
            },
        },
        "timeline": [
            {"Day": 1, "Symptoms": "Transient monocular visual loss in left eye lasting 8 minutes; left carotid bruit audible", "Vitals": "BP 152/90, Carotid Doppler: 75% ICA stenosis", "Interventions": "Commenced DAPT: Aspirin 75mg + Clopidogrel 75mg; Rosuvastatin 40mg HS; vascular surgery consult for Carotid Endarterectomy (CEA)"},
            {"Day": 6, "Symptoms": "No further TIA episodes; successful uneventful Left Carotid Endarterectomy performed", "Vitals": "BP 134/82", "Interventions": "Post-op neuro monitoring in ICU for 24h, then transferred to step-down ward"},
            {"Day": 14, "Symptoms": "Surgical incision healing well; neurologically intact; patent carotid on follow-up duplex", "Vitals": "BP 124/78", "Interventions": "Discharged on Clopidogrel 75mg + Rosuvastatin 20mg + Telmisartan 40mg"},
        ],
        "outcome": {
            "status": "Improved",
            "effective_drugs": ["Aspirin + Clopidogrel (DAPT)", "Rosuvastatin 40mg", "Telmisartan 40mg"],
            "contraindicated_drugs": [],
            "days_to_recovery": 14,
            "admitted_or_readmitted_30d": "No",
            "treatment_changed": False,
            "change_reason": None,
            "summary": "59-year-old male with recurrent TIAs and critical internal carotid artery stenosis. Urgent initiation of dual antiplatelet therapy and high-dose statin followed by prompt carotid endarterectomy prevented completed stroke and achieved full recovery.",
        },
    },
]


def seed_database() -> None:
    """Ingest all 15 synthetic clinical cases across the three hospital nodes."""
    print("=" * 70)
    print("🌱 SAMHITA-AI: Seeding 15 Clinical Records across 3 Hospital Nodes")
    print("=" * 70)

    # 1. Ensure hospital databases exist and generate credentials (or use SEED_NODE_CODE if set)
    cred_file = config.DATA_DIR / ".seed_credentials.txt"
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    credentials_map: dict[str, str] = {}
    preset_code = os.getenv("SEED_NODE_CODE", "").strip()
    if preset_code and len(preset_code) < config.LOGIN_MIN_LEN:
        print(
            f"⚠️ SEED_NODE_CODE is shorter than {config.LOGIN_MIN_LEN} characters; falling back to random codes."
        )
        preset_code = ""

    for hospital in config.HOSPITALS:
        init_db(hospital)
        if not has_code(hospital):
            initial_code = preset_code or secrets.token_hex(6)  # 12 hex characters
            set_code(hospital, initial_code)
            credentials_map[hospital] = initial_code
            print(f"🔒 Established initial access credentials for '{hospital}'")
        else:
            print(f"🔑 Credentials already configured for '{hospital}'")

    if credentials_map:
        with open(cred_file, "a", encoding="utf-8") as f:
            for h, c in credentials_map.items():
                f.write(f"{h}: {c}\n")

    print("\n📦 Processing patient submissions through privacy-preserving GEO pipeline...")
    ingested_count = 0
    for idx, record in enumerate(DATASETS, start=1):
        hosp = record["hospital"]
        dept = record["department"]
        name = record["personal"]["full_name"]
        diag = record["clinical"]["primary_diagnosis"]

        result = run_submit(record)
        pid = result["card"]["patient_id"]
        trace_len = len(result.get("trace_steps", []))
        print(f"  [{idx:02d}/15] {hosp} -> {pid} ({name} | {dept} | {diag}) [Trace: {trace_len} steps]")
        ingested_count += 1

    print("\n" + "=" * 70)
    print(f"✅ SUCCESS: {ingested_count} records successfully ingested, de-identified, and indexed!")
    print(f"🔑 Node credentials written to data/.seed_credentials.txt")
    print("=" * 70)


if __name__ == "__main__":
    seed_database()
