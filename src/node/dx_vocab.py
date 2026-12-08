import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Concept:
    """Standardized clinical diagnosis or comorbidity concept."""

    id: str
    label: str
    family: str
    synonyms: list[str] = field(default_factory=list)
    lay_terms: list[str] = field(default_factory=list)
    searchable: bool = True


CONCEPTS: list[Concept] = [
    # Endocrinology
    Concept(
        id="type_1_diabetes",
        label="Type 1 Diabetes",
        family="endocrinology",
        synonyms=[
            "type 1 diabetes mellitus",
            "type 1 diabetes",
            "t1dm",
            "t1d",
            "type i diabetes",
            "type i diabetes mellitus",
            "juvenile diabetes",
            "insulin dependent diabetes mellitus",
            "iddm",
        ],
        lay_terms=["childhood onset diabetes", "type 1 sugar"],
    ),
    Concept(
        id="type_2_diabetes",
        label="Type 2 Diabetes",
        family="endocrinology",
        synonyms=[
            "type 2 diabetes mellitus",
            "type 2 diabetes",
            "t2dm",
            "t2d",
            "type ii diabetes",
            "type ii diabetes mellitus",
            "adult onset diabetes",
            "non insulin dependent diabetes mellitus",
            "niddm",
        ],
        lay_terms=["adult diabetes", "type 2 sugar", "high blood sugar"],
    ),
    Concept(
        id="gestational_diabetes",
        label="Gestational Diabetes",
        family="endocrinology",
        synonyms=[
            "gestational diabetes mellitus",
            "gestational diabetes",
            "gdm",
            "pregnancy induced diabetes",
        ],
        lay_terms=["pregnancy diabetes", "sugar during pregnancy"],
    ),
    Concept(
        id="diabetes_insipidus",
        label="Diabetes Insipidus",
        family="endocrinology",
        synonyms=[
            "central diabetes insipidus",
            "nephrogenic diabetes insipidus",
            "diabetes insipidus",
            "di",
        ],
        lay_terms=["water diabetes", "excessive urination disorder"],
    ),
    Concept(
        id="prediabetes",
        label="Prediabetes",
        family="endocrinology",
        synonyms=[
            "impaired fasting glucose",
            "impaired glucose tolerance",
            "borderline diabetes",
            "prediabetes",
            "pre-diabetes",
            "ifg",
            "igt",
        ],
        lay_terms=["borderline sugar", "early diabetes risk"],
    ),
    Concept(
        id="diabetic_ketoacidosis",
        label="Diabetic Ketoacidosis",
        family="endocrinology",
        synonyms=["diabetic ketoacidosis", "dka"],
        lay_terms=["acid build-up from diabetes"],
    ),
    Concept(
        id="diabetic_neuropathy",
        label="Diabetic Neuropathy",
        family="endocrinology",
        synonyms=[
            "diabetic peripheral neuropathy",
            "diabetic neuropathy",
            "diabetic nerve damage",
        ],
        lay_terms=["tingling in feet from diabetes", "diabetic foot numbness"],
    ),
    Concept(
        id="diabetic_retinopathy",
        label="Diabetic Retinopathy",
        family="endocrinology",
        synonyms=["diabetic retinopathy", "diabetic eye disease"],
        lay_terms=["eye damage from diabetes", "diabetic vision loss"],
    ),
    Concept(
        id="hypothyroidism",
        label="Hypothyroidism",
        family="endocrinology",
        synonyms=["hypothyroidism", "underactive thyroid", "hashimoto thyroiditis"],
        lay_terms=["low thyroid", "slow thyroid"],
    ),
    Concept(
        id="hyperthyroidism",
        label="Hyperthyroidism",
        family="endocrinology",
        synonyms=["hyperthyroidism", "overactive thyroid", "graves disease", "thyrotoxicosis"],
        lay_terms=["overactive thyroid"],
    ),
    Concept(
        id="cushing_syndrome",
        label="Cushing Syndrome",
        family="endocrinology",
        synonyms=["cushing syndrome", "cushings syndrome", "cushings disease", "hypercortisolemia"],
        lay_terms=["high cortisol disease"],
    ),
    Concept(
        id="osteoporosis",
        label="Osteoporosis",
        family="endocrinology",
        synonyms=["osteoporosis", "low bone density", "osteopenia"],
        lay_terms=["brittle bones", "fragile bones"],
    ),

    # Cardiology
    Concept(
        id="chronic_stable_angina",
        label="Chronic Stable Angina",
        family="cardiology",
        synonyms=[
            "chronic stable angina",
            "stable angina",
            "angina pectoris",
            "angina",
            "chronic coronary syndrome",
        ],
        lay_terms=["chest pain on exertion", "exertional chest discomfort"],
    ),
    Concept(
        id="unstable_angina",
        label="Unstable Angina",
        family="cardiology",
        synonyms=[
            "unstable angina",
            "crescendo angina",
            "preinfarction angina",
        ],
        lay_terms=["worsening chest pain", "chest pain at rest"],
    ),
    Concept(
        id="myocardial_infarction",
        label="Myocardial Infarction",
        family="cardiology",
        synonyms=[
            "acute myocardial infarction",
            "myocardial infarction",
            "heart attack",
            "stemi",
            "nstemi",
            "ami",
        ],
        lay_terms=["heart attack", "coronary thrombosis"],
    ),
    Concept(
        id="heart_failure",
        label="Heart Failure",
        family="cardiology",
        synonyms=[
            "congestive heart failure",
            "heart failure",
            "chf",
            "hfref",
            "hfpef",
            "cardiac failure",
        ],
        lay_terms=["weak heart", "fluid in lungs", "dropsy"],
    ),
    Concept(
        id="atrioventricular_block",
        label="Atrioventricular Block",
        family="cardiology",
        synonyms=[
            "atrioventricular block",
            "av block",
            "heart block",
            "first degree av block",
            "second degree av block",
            "third degree av block",
            "complete heart block",
            "avb",
        ],
        lay_terms=["electrical heart block", "slow irregular heartbeat"],
    ),
    Concept(
        id="congenital_heart_disease",
        label="Congenital Heart Disease",
        family="cardiology",
        synonyms=[
            "congenital heart disease",
            "congenital heart defect",
            "chd",
            "congenital cardiac anomaly",
        ],
        lay_terms=["heart defect from birth"],
    ),
    Concept(
        id="atrial_fibrillation",
        label="Atrial Fibrillation",
        family="cardiology",
        synonyms=[
            "atrial fibrillation",
            "afib",
            "a-fib",
            "auricular fibrillation",
            "af",
        ],
        lay_terms=["fluttering heartbeat", "irregular pulse", "rapid heartbeat"],
    ),
    Concept(
        id="hypertension",
        label="Hypertension",
        family="cardiology",
        synonyms=[
            "essential hypertension",
            "systemic hypertension",
            "high blood pressure",
            "hypertension",
            "htn",
        ],
        lay_terms=["high blood pressure", "high bp"],
    ),
    Concept(
        id="hyperlipidemia",
        label="Hyperlipidemia",
        family="cardiology",
        synonyms=[
            "hyperlipidemia",
            "hypercholesterolemia",
            "high cholesterol",
            "elevated cholesterol",
            "lipid disorder",
        ],
        lay_terms=["high cholesterol", "high blood fats"],
    ),
    Concept(
        id="coronary_artery_disease",
        label="Coronary Artery Disease",
        family="cardiology",
        synonyms=[
            "coronary artery disease",
            "coronary heart disease",
            "ischemic heart disease",
            "cad",
            "ihd",
        ],
        lay_terms=["clogged heart arteries", "arteriosclerosis"],
    ),
    Concept(
        id="peripheral_artery_disease",
        label="Peripheral Artery Disease",
        family="cardiology",
        synonyms=[
            "peripheral artery disease",
            "peripheral vascular disease",
            "pad",
            "pvd",
        ],
        lay_terms=["poor circulation in legs", "leg pain on walking"],
    ),
    Concept(
        id="aortic_stenosis",
        label="Aortic Stenosis",
        family="cardiology",
        synonyms=["aortic valve stenosis", "aortic stenosis", "as"],
        lay_terms=["narrow heart valve"],
    ),
    Concept(
        id="mitral_regurgitation",
        label="Mitral Regurgitation",
        family="cardiology",
        synonyms=["mitral valve regurgitation", "mitral regurgitation", "mitral insufficiency", "mr"],
        lay_terms=["leaking heart valve"],
    ),
    Concept(
        id="deep_vein_thrombosis",
        label="Deep Vein Thrombosis",
        family="cardiology",
        synonyms=["deep vein thrombosis", "venous thromboembolism", "dvt"],
        lay_terms=["blood clot in leg"],
    ),
    Concept(
        id="pulmonary_embolism",
        label="Pulmonary Embolism",
        family="cardiology",
        synonyms=["pulmonary embolism", "pulmonary thromboembolism", "pe"],
        lay_terms=["blood clot in lungs"],
    ),

    # Nephrology
    Concept(
        id="ckd_stage_1",
        label="CKD Stage 1",
        family="nephrology",
        synonyms=[
            "chronic kidney disease stage 1",
            "stage 1 chronic kidney disease",
            "ckd stage 1",
            "ckd 1",
            "stage 1 ckd",
        ],
        lay_terms=["mild kidney damage normal function"],
    ),
    Concept(
        id="ckd_stage_2",
        label="CKD Stage 2",
        family="nephrology",
        synonyms=[
            "chronic kidney disease stage 2",
            "stage 2 chronic kidney disease",
            "ckd stage 2",
            "ckd 2",
            "stage 2 ckd",
        ],
        lay_terms=["mild kidney damage"],
    ),
    Concept(
        id="ckd_stage_3",
        label="CKD Stage 3",
        family="nephrology",
        synonyms=[
            "chronic kidney disease stage 3",
            "stage 3 chronic kidney disease",
            "ckd stage 3",
            "ckd stage 3a",
            "ckd stage 3b",
            "stage 3 ckd",
            "stage 3a ckd",
            "stage 3b ckd",
            "ckd 3",
        ],
        lay_terms=["moderate kidney disease", "moderate renal impairment"],
    ),
    Concept(
        id="ckd_stage_4",
        label="CKD Stage 4",
        family="nephrology",
        synonyms=[
            "chronic kidney disease stage 4",
            "stage 4 chronic kidney disease",
            "ckd stage 4",
            "ckd 4",
            "stage 4 ckd",
        ],
        lay_terms=["severe kidney damage", "advanced kidney disease"],
    ),
    Concept(
        id="ckd_stage_5",
        label="CKD Stage 5",
        family="nephrology",
        synonyms=[
            "chronic kidney disease stage 5",
            "stage 5 chronic kidney disease",
            "end stage renal disease",
            "end stage kidney disease",
            "ckd stage 5",
            "ckd 5",
            "stage 5 ckd",
            "esrd",
        ],
        lay_terms=["kidney failure", "end stage kidney failure"],
    ),
    Concept(
        id="acute_kidney_injury",
        label="Acute Kidney Injury",
        family="nephrology",
        synonyms=[
            "acute kidney injury",
            "acute renal failure",
            "aki",
            "arf",
        ],
        lay_terms=["sudden kidney failure", "acute renal shutdown"],
    ),
    Concept(
        id="kidney_stone",
        label="Kidney Stone",
        family="nephrology",
        synonyms=[
            "renal calculi",
            "renal calculus",
            "urolithiasis",
            "kidney stones",
            "kidney stone",
        ],
        lay_terms=["stones in kidney", "kidney stone pain", "renal colic"],
    ),
    Concept(
        id="nephrotic_syndrome",
        label="Nephrotic Syndrome",
        family="nephrology",
        synonyms=["nephrotic syndrome", "nephrosis"],
        lay_terms=["protein leaking in urine", "severe swelling from kidney disease"],
    ),
    Concept(
        id="glomerulonephritis",
        label="Glomerulonephritis",
        family="nephrology",
        synonyms=["glomerulonephritis", "nephritic syndrome", "gn"],
        lay_terms=["kidney filter inflammation"],
    ),
    Concept(
        id="diabetic_nephropathy",
        label="Diabetic Nephropathy",
        family="nephrology",
        synonyms=["diabetic nephropathy", "diabetic kidney disease", "dkd"],
        lay_terms=["kidney damage from diabetes"],
    ),
    Concept(
        id="polycystic_kidney_disease",
        label="Polycystic Kidney Disease",
        family="nephrology",
        synonyms=["polycystic kidney disease", "adpkd", "pkd"],
        lay_terms=["kidney cysts", "polycystic kidneys"],
    ),
    Concept(
        id="urinary_tract_infection",
        label="Urinary Tract Infection",
        family="nephrology",
        synonyms=["urinary tract infection", "pyelonephritis", "cystitis", "uti"],
        lay_terms=["bladder infection", "urine infection"],
    ),

    # Neurology
    Concept(
        id="stroke",
        label="Stroke",
        family="neurology",
        synonyms=[
            "cerebrovascular accident",
            "ischemic stroke",
            "hemorrhagic stroke",
            "acute stroke",
            "stroke",
            "cva",
        ],
        lay_terms=["brain stroke", "paralytic attack", "paralysis attack"],
    ),
    Concept(
        id="tia",
        label="Transient Ischemic Attack",
        family="neurology",
        synonyms=[
            "transient ischemic attack",
            "mini-stroke",
            "mini stroke",
            "tia",
        ],
        lay_terms=["warning stroke", "temporary brain numbness"],
    ),
    Concept(
        id="epilepsy",
        label="Epilepsy",
        family="neurology",
        synonyms=[
            "epileptic seizures",
            "epilepsy",
        ],
        lay_terms=["fits", "convulsions"],
    ),
    Concept(
        id="migraine",
        label="Migraine",
        family="neurology",
        synonyms=[
            "migraine headache",
            "migraine with aura",
            "migraine without aura",
            "migraine",
            "hemicrania",
        ],
        lay_terms=["severe one sided headache", "throbbing head pain"],
    ),
    Concept(
        id="parkinson_disease",
        label="Parkinson's Disease",
        family="neurology",
        synonyms=[
            "parkinson's disease",
            "parkinsons disease",
            "parkinson disease",
            "parkinsons",
            "parkinsonism",
            "pd",
        ],
        lay_terms=["shaking palsy", "tremor and stiffness disease"],
    ),
    Concept(
        id="alzheimer_disease",
        label="Alzheimer's Disease",
        family="neurology",
        synonyms=[
            "alzheimer's disease",
            "alzheimers disease",
            "alzheimer disease",
            "alzheimers",
            "dementia of alzheimer type",
            "ad",
        ],
        lay_terms=["memory loss disease", "severe forgetfulness", "senile dementia"],
    ),
    Concept(
        id="vascular_dementia",
        label="Vascular Dementia",
        family="neurology",
        synonyms=["vascular dementia", "multi infarct dementia"],
        lay_terms=["memory decline from strokes"],
    ),
    Concept(
        id="multiple_sclerosis",
        label="Multiple Sclerosis",
        family="neurology",
        synonyms=["multiple sclerosis", "ms"],
        lay_terms=["nerve coating damage disease"],
    ),
    Concept(
        id="peripheral_neuropathy",
        label="Peripheral Neuropathy",
        family="neurology",
        synonyms=["peripheral neuropathy", "polyneuropathy", "nerve damage"],
        lay_terms=["numbness and tingling in hands and feet"],
    ),
    Concept(
        id="bell_palsy",
        label="Bell's Palsy",
        family="neurology",
        synonyms=["bell's palsy", "bells palsy", "facial palsy", "facial nerve paralysis"],
        lay_terms=["one-sided facial drooping", "facial paralysis"],
    ),
    Concept(
        id="tension_headache",
        label="Tension Headache",
        family="neurology",
        synonyms=["tension headache", "tension-type headache"],
        lay_terms=["stress headache", "band-like headache"],
    ),
    Concept(
        id="normal_pressure_hydrocephalus",
        label="Normal Pressure Hydrocephalus",
        family="neurology",
        synonyms=["normal pressure hydrocephalus", "nph"],
        lay_terms=["fluid on brain causing walking difficulty"],
    ),

    # Comorbidities & Orthopedics / Respiratory / General
    Concept(
        id="fracture_of_femur",
        label="Fracture of Femur",
        family="orthopedics",
        synonyms=[
            "fracture of femur",
            "femur fracture",
            "femoral fracture",
            "broken femur",
            "fractured femur",
            "hip fracture",
            "fracture neck of femur",
        ],
        lay_terms=["broken thigh bone", "broken hip bone"],
    ),
    Concept(
        id="asthma",
        label="Asthma",
        family="respiratory",
        synonyms=["bronchial asthma", "asthma"],
        lay_terms=["wheezing", "shortness of breath with wheezing"],
    ),
    Concept(
        id="copd",
        label="COPD",
        family="respiratory",
        synonyms=[
            "chronic obstructive pulmonary disease",
            "chronic bronchitis",
            "emphysema",
            "copd",
        ],
        lay_terms=["smoker's cough", "chronic lung disease"],
    ),
    Concept(
        id="obesity",
        label="Obesity",
        family="metabolic",
        synonyms=["morbid obesity", "severe obesity", "obesity"],
        lay_terms=["excess body weight", "overweight"],
    ),
    Concept(
        id="anemia",
        label="Anemia",
        family="hematology",
        synonyms=["iron deficiency anemia", "low hemoglobin", "anemia"],
        lay_terms=["low blood count", "pale and tired"],
    ),
    Concept(
        id="osteoarthritis",
        label="Osteoarthritis",
        family="rheumatology",
        synonyms=["degenerative joint disease", "osteoarthritis", "oa"],
        lay_terms=["wear and tear joint arthritis"],
    ),
    Concept(
        id="rheumatoid_arthritis",
        label="Rheumatoid Arthritis",
        family="rheumatology",
        synonyms=["rheumatoid arthritis", "ra"],
        lay_terms=["inflammatory joint swelling", "autoimmune arthritis"],
    ),
    Concept(
        id="gout",
        label="Gout",
        family="rheumatology",
        synonyms=["gouty arthritis", "hyperuricemia with gout", "gout"],
        lay_terms=["painful swollen big toe", "uric acid crystal pain"],
    ),
    Concept(
        id="depression",
        label="Depression",
        family="psychiatry",
        synonyms=["major depressive disorder", "clinical depression", "mdd", "depression"],
        lay_terms=["low mood", "sadness and fatigue"],
    ),
    Concept(
        id="tobacco_dependence",
        label="Tobacco Dependence",
        family="behavioral",
        synonyms=["nicotine dependence", "tobacco use", "smoker", "smoking"],
        lay_terms=["cigarette smoking", "tobacco smoking"],
    ),
    Concept(
        id="obstructive_sleep_apnea",
        label="Obstructive Sleep Apnea",
        family="respiratory",
        synonyms=["obstructive sleep apnea", "sleep apnea", "osa"],
        lay_terms=["heavy snoring with stopped breathing"],
    ),
    # 37 Primary Diagnoses (generic one-word concepts marked non-searchable to avoid router false positives)
    Concept(id="ischemia", label="Ischemia", family="cardiology", synonyms=["ischemia", "cardiac ischemia", "myocardial ischemia"], searchable=False),
    Concept(id="infarction", label="Infarction", family="cardiology", synonyms=["infarction"], searchable=False),
    Concept(id="dysfunction", label="Dysfunction", family="cardiology", synonyms=["dysfunction", "cardiac dysfunction", "ventricular dysfunction"], searchable=False),
    Concept(id="arrhythmia", label="Arrhythmia", family="cardiology", synonyms=["arrhythmia", "cardiac arrhythmia"]),
    Concept(id="fibrillation", label="Fibrillation", family="cardiology", synonyms=["fibrillation"], searchable=False),
    Concept(id="valvulopathy", label="Valvulopathy", family="cardiology", synonyms=["valvulopathy", "valvular heart disease"], searchable=False),
    Concept(id="cardiomyopathy", label="Cardiomyopathy", family="cardiology", synonyms=["cardiomyopathy"]),
    Concept(id="malformation", label="Malformation", family="cardiology", synonyms=["malformation", "cardiac malformation"], searchable=False),
    Concept(id="inflammation", label="Inflammation", family="cardiology", synonyms=["inflammation", "cardiac inflammation"], searchable=False),
    Concept(id="nephropathy", label="Nephropathy", family="nephrology", synonyms=["nephropathy", "renal nephropathy"], searchable=False),
    Concept(id="injury", label="Injury", family="nephrology", synonyms=["injury", "renal injury", "kidney injury"], searchable=False),
    Concept(id="nephrolithiasis", label="Nephrolithiasis", family="nephrology", synonyms=["nephrolithiasis", "kidney stone disease"]),
    Concept(id="infection", label="Infection", family="nephrology", synonyms=["infection", "renal infection"], searchable=False),
    Concept(id="cystosis", label="Cystosis", family="nephrology", synonyms=["cystosis", "renal cystosis", "kidney cystosis"], searchable=False),
    Concept(id="proteinuria", label="Proteinuria", family="nephrology", synonyms=["proteinuria", "protein in urine"], searchable=False),
    Concept(id="obstruction", label="Obstruction", family="nephrology", synonyms=["obstruction", "urinary obstruction"], searchable=False),
    Concept(id="seizures", label="Seizures", family="neurology", synonyms=["seizures", "seizure disorder"], searchable=False),
    Concept(id="neurodegeneration", label="Neurodegeneration", family="neurology", synonyms=["neurodegeneration"], searchable=False),
    Concept(id="dementia", label="Dementia", family="neurology", synonyms=["dementia"], searchable=False),
    Concept(id="headache", label="Headache", family="neurology", synonyms=["headache"], searchable=False),
    Concept(id="demyelination", label="Demyelination", family="neurology", synonyms=["demyelination", "demyelinating disorder"], searchable=False),
    Concept(id="neoplasm", label="Neoplasm", family="oncology", synonyms=["neoplasm"], searchable=False),
    Concept(id="neuropathy", label="Neuropathy", family="neurology", synonyms=["neuropathy"], searchable=False),
    Concept(id="carcinoma", label="Carcinoma", family="oncology", synonyms=["carcinoma"], searchable=False),
    Concept(id="adenocarcinoma", label="Adenocarcinoma", family="oncology", synonyms=["adenocarcinoma"], searchable=False),
    Concept(id="neoplasia", label="Neoplasia", family="oncology", synonyms=["neoplasia"], searchable=False),
    Concept(id="germinoma", label="Germinoma", family="oncology", synonyms=["germinoma"], searchable=False),
    Concept(id="lymphoma", label="Lymphoma", family="oncology", synonyms=["lymphoma"]),
    Concept(id="plaques", label="Plaques", family="dermatology", synonyms=["plaques", "psoriatic plaques", "cutaneous plaques"], searchable=False),
    Concept(id="lesions", label="Lesions", family="dermatology", synonyms=["lesions", "skin lesions"], searchable=False),
    Concept(id="erythema", label="Erythema", family="dermatology", synonyms=["erythema"], searchable=False),
    Concept(id="pustules", label="Pustules", family="dermatology", synonyms=["pustules"], searchable=False),
    Concept(id="erythroderma", label="Erythroderma", family="dermatology", synonyms=["erythroderma"], searchable=False),
    Concept(id="onycholysis", label="Onycholysis", family="dermatology", synonyms=["onycholysis"], searchable=False),
    Concept(id="scaling", label="Scaling", family="dermatology", synonyms=["scaling", "skin scaling"], searchable=False),
    Concept(id="hyperkeratosis", label="Hyperkeratosis", family="dermatology", synonyms=["hyperkeratosis"], searchable=False),
    Concept(id="arthritis", label="Arthritis", family="rheumatology", synonyms=["arthritis"], searchable=False),
    # 77 Curated Comorbidities
    Concept(id="diabetes_mellitus", label="Diabetes Mellitus", family="endocrinology", synonyms=["diabetes mellitus", "dm"]),
    Concept(id="chronic_kidney_disease", label="Chronic Kidney Disease", family="nephrology", synonyms=["chronic kidney disease"]),
    Concept(id="anaemia", label="Anaemia", family="hematology", synonyms=["anaemia", "anemia"]),
    Concept(id="thyroid_disorder", label="Thyroid Disorder", family="endocrinology", synonyms=["thyroid disorder", "thyroid disease"]),
    Concept(id="pulmonary_hypertension", label="Pulmonary Hypertension", family="cardiology", synonyms=["pulmonary hypertension", "pah"]),
    Concept(id="developmental_disorders", label="Developmental Disorders", family="neurology", synonyms=["developmental disorders", "developmental delay"]),
    Concept(id="myocarditis", label="Myocarditis", family="cardiology", synonyms=["myocarditis"]),
    Concept(id="pleural_effusion", label="Pleural Effusion", family="pulmonology", synonyms=["pleural effusion"]),
    Concept(id="autoimmune_disorders", label="Autoimmune Disorders", family="immunology", synonyms=["autoimmune disorders", "autoimmune disease"]),
    Concept(id="kidney_disease", label="Kidney Disease", family="nephrology", synonyms=["kidney disease", "renal disease"]),
    Concept(id="sepsis", label="Sepsis", family="infectious", synonyms=["sepsis", "septicemia"]),
    Concept(id="hyperuricemia", label="Hyperuricemia", family="metabolic", synonyms=["hyperuricemia", "high uric acid"]),
    Concept(id="metabolic_syndrome", label="Metabolic Syndrome", family="metabolic", synonyms=["metabolic syndrome"]),
    Concept(id="vesicoureteral_reflux", label="Vesicoureteral Reflux", family="nephrology", synonyms=["vesicoureteral reflux", "vur"]),
    Concept(id="liver_cysts", label="Liver Cysts", family="gastroenterology", synonyms=["liver cysts", "hepatic cysts"]),
    Concept(id="intracranial_aneurysm", label="Intracranial Aneurysm", family="neurology", synonyms=["intracranial aneurysm", "cerebral aneurysm", "brain aneurysm"]),
    Concept(id="thromboembolism", label="Thromboembolism", family="cardiology", synonyms=["thromboembolism", "venous thromboembolism", "vte"]),
    Concept(id="anxiety", label="Anxiety", family="psychiatry", synonyms=["anxiety", "generalized anxiety disorder"]),
    Concept(id="cognitive_impairment", label="Cognitive Impairment", family="neurology", synonyms=["cognitive impairment", "mild cognitive impairment", "mci"]),
    Concept(id="sleep_disorders", label="Sleep Disorders", family="neurology", synonyms=["sleep disorders", "insomnia"]),
    Concept(id="orthostatic_hypotension", label="Orthostatic Hypotension", family="cardiology", synonyms=["orthostatic hypotension", "postural hypotension"]),
    Concept(id="hearing_loss", label="Hearing Loss", family="ent", synonyms=["hearing loss", "hearing impairment"]),
    Concept(id="encephalitis", label="Encephalitis", family="neurology", synonyms=["encephalitis"]),
    Concept(id="memory_impairment", label="Memory Impairment", family="neurology", synonyms=["memory impairment", "memory loss"]),
    Concept(id="motor_dysfunction", label="Motor Dysfunction", family="neurology", synonyms=["motor dysfunction"]),
    Concept(id="urinary_dysfunction", label="Urinary Dysfunction", family="nephrology", synonyms=["urinary dysfunction"]),
    Concept(id="hydrocephalus", label="Hydrocephalus", family="neurology", synonyms=["hydrocephalus"]),
    Concept(id="cerebral_edema", label="Cerebral Edema", family="neurology", synonyms=["cerebral edema", "brain swelling"]),
    Concept(id="vitamin_b12_deficiency", label="Vitamin B12 Deficiency", family="hematology", synonyms=["vitamin b12 deficiency", "b12 deficiency"]),
    Concept(id="actinic_keratosis", label="Actinic Keratosis", family="dermatology", synonyms=["actinic keratosis"]),
    Concept(id="other_skin_cancers", label="Other Skin Cancers", family="dermatology", synonyms=["other skin cancers", "non-melanoma skin cancer"]),
    Concept(id="immunosuppression", label="Immunosuppression", family="immunology", synonyms=["immunosuppression", "immunocompromised"]),
    Concept(id="thyroid_nodules", label="Thyroid Nodules", family="endocrinology", synonyms=["thyroid nodules", "thyroid nodule"]),
    Concept(id="hashimotos_thyroiditis", label="Hashimoto's Thyroiditis", family="endocrinology", synonyms=["hashimoto's thyroiditis", "hashimotos thyroiditis"]),
    Concept(id="benign_prostatic_hyperplasia", label="Benign Prostatic Hyperplasia", family="urology", synonyms=["benign prostatic hyperplasia", "bph"]),
    Concept(id="breast_atypia", label="Breast Atypia", family="oncology", synonyms=["breast atypia", "atypical ductal hyperplasia"]),
    Concept(id="human_papillomavirus_infection", label="Human Papillomavirus Infection", family="infectious", synonyms=["human papillomavirus infection", "hpv infection", "hpv"]),
    Concept(id="hiv_infection", label="HIV Infection", family="infectious", synonyms=["hiv infection", "human immunodeficiency virus", "hiv"]),
    Concept(id="infertility", label="Infertility", family="reproductive", synonyms=["infertility"]),
    Concept(id="hypogonadism", label="Hypogonadism", family="endocrinology", synonyms=["hypogonadism"]),
    Concept(id="cardiovascular_risk_factors", label="Cardiovascular Risk Factors", family="cardiology", synonyms=["cardiovascular risk factors", "cv risk factors"]),
    Concept(id="polycystic_ovary_syndrome", label="Polycystic Ovary Syndrome", family="endocrinology", synonyms=["polycystic ovary syndrome", "pcos"]),
    Concept(id="recurrent_infections", label="Recurrent Infections", family="immunology", synonyms=["recurrent infections"]),
    Concept(id="breast_cancer", label="Breast Cancer", family="oncology", synonyms=["breast cancer", "breast carcinoma"]),
    Concept(id="fungal_infection", label="Fungal Infection", family="dermatology", synonyms=["fungal infection", "mycosis"]),
    Concept(id="intertrigo", label="Intertrigo", family="dermatology", synonyms=["intertrigo"]),
    Concept(id="dehydration", label="Dehydration", family="metabolic", synonyms=["dehydration"]),
    Concept(id="hypothermia", label="Hypothermia", family="general", synonyms=["hypothermia"]),
    Concept(id="electrolyte_imbalance", label="Electrolyte Imbalance", family="nephrology", synonyms=["electrolyte imbalance", "dyselectrolytemia"]),
    Concept(id="onychomycosis", label="Onychomycosis", family="dermatology", synonyms=["onychomycosis", "nail fungus"]),
    Concept(id="plaque_psoriasis", label="Plaque Psoriasis", family="dermatology", synonyms=["plaque psoriasis", "psoriasis vulgaris"]),
    Concept(id="psoriatic_arthritis", label="Psoriatic Arthritis", family="dermatology", synonyms=["psoriatic arthritis"]),
    Concept(id="uveitis", label="Uveitis", family="ophthalmology", synonyms=["uveitis"]),
    Concept(id="inflammatory_bowel_disease", label="Inflammatory Bowel Disease", family="gastroenterology", synonyms=["inflammatory bowel disease", "ibd"]),
    Concept(id="sexual_dysfunction", label="Sexual Dysfunction", family="urology", synonyms=["sexual dysfunction", "erectile dysfunction"]),
    Concept(id="medication_overuse_headache", label="Medication Overuse Headache", family="neurology", synonyms=["medication overuse headache", "rebound headache"]),
    Concept(id="chronic_skin_ulcers", label="Chronic Skin Ulcers", family="dermatology", synonyms=["chronic skin ulcers", "chronic leg ulcer", "stasis ulcer"]),
    # Additional specific conditions
    Concept(id="pericarditis", label="Pericarditis", family="cardiology", synonyms=["pericarditis", "acute pericarditis", "constrictive pericarditis"]),
    Concept(id="hydronephrosis", label="Hydronephrosis", family="nephrology", synonyms=["hydronephrosis", "renal hydronephrosis", "urinary tract dilation"]),
    Concept(id="meningitis", label="Meningitis", family="neurology", synonyms=["meningitis", "bacterial meningitis", "viral meningitis"]),
    Concept(id="brain_tumour", label="Brain Tumour", family="neurology", synonyms=["brain tumour", "brain tumor", "intracranial neoplasm", "cerebral neoplasm", "cns tumor"]),
    Concept(id="papillary_thyroid_cancer", label="Papillary Thyroid Cancer", family="oncology", synonyms=["papillary thyroid cancer", "papillary thyroid carcinoma", "ptc"]),
    Concept(id="prostate_cancer", label="Prostate Cancer", family="oncology", synonyms=["early-stage prostate cancer", "early stage prostate cancer", "prostate cancer", "prostate adenocarcinoma"]),
    Concept(id="cervical_cancer", label="Cervical Cancer", family="oncology", synonyms=["early-stage cervical cancer", "early stage cervical cancer", "cervical cancer", "cervical carcinoma"]),
    Concept(id="testicular_cancer", label="Testicular Cancer", family="oncology", synonyms=["early-stage testicular cancer", "early stage testicular cancer", "testicular cancer", "testis cancer"]),
    Concept(id="endometrial_cancer", label="Endometrial Cancer", family="oncology", synonyms=["early-stage endometrial cancer", "early stage endometrial cancer", "endometrial cancer", "endometrial carcinoma", "uterine cancer"]),
    Concept(id="guttate_psoriasis", label="Guttate Psoriasis", family="dermatology", synonyms=["guttate psoriasis"]),
    Concept(id="inverse_psoriasis", label="Inverse Psoriasis", family="dermatology", synonyms=["inverse psoriasis", "flexural psoriasis"]),
    Concept(id="pustular_psoriasis", label="Pustular Psoriasis", family="dermatology", synonyms=["pustular psoriasis"]),
    Concept(id="erythrodermic_psoriasis", label="Erythrodermic Psoriasis", family="dermatology", synonyms=["erythrodermic psoriasis", "psoriatic erythroderma"]),
    Concept(id="nail_psoriasis", label="Nail Psoriasis", family="dermatology", synonyms=["nail psoriasis", "psoriatic onychodystrophy"]),
    Concept(id="scalp_psoriasis", label="Scalp Psoriasis", family="dermatology", synonyms=["scalp psoriasis", "psoriasis capitis"]),
    Concept(id="palmoplantar_psoriasis", label="Palmoplantar Psoriasis", family="dermatology", synonyms=["palmoplantar psoriasis"]),
    Concept(id="genital_psoriasis", label="Genital Psoriasis", family="dermatology", synonyms=["genital psoriasis"]),
    Concept(id="allergic_rhinitis", label="Allergic Rhinitis", family="respiratory", synonyms=["allergic rhinitis", "hay fever"], lay_terms=["hay fever", "nasal allergy"]),
    # Standard 50 conditions across Cardiology, Dermatology, Nephrology, Neurology, Oncology
    Concept(id="dyslipidemia", label="Dyslipidemia", family="cardiology", synonyms=["dyslipidemia", "dyslipidaemia", "mixed dyslipidemia", "lipid abnormality"], lay_terms=["high blood cholesterol", "cholesterol problem"]),
    Concept(id="psoriasis", label="Psoriasis", family="dermatology", synonyms=["psoriasis", "chronic plaque psoriasis"], lay_terms=["scaly skin patches", "red scaly rash"]),
    Concept(id="atopic_dermatitis", label="Atopic Dermatitis", family="dermatology", synonyms=["atopic dermatitis", "atopic eczema", "eczema", "neurodermatitis"], lay_terms=["eczema", "itchy dry skin", "itchy rash"]),
    Concept(id="acne_vulgaris", label="Acne Vulgaris", family="dermatology", synonyms=["acne vulgaris", "acne", "cystic acne", "papulopustular acne"], lay_terms=["pimples", "breakouts", "zits", "acne"]),
    Concept(id="vitiligo", label="Vitiligo", family="dermatology", synonyms=["vitiligo", "leukoderma", "non-segmental vitiligo"], lay_terms=["white patches", "loss of skin pigment", "skin pigmentation loss"]),
    Concept(id="urticaria", label="Urticaria", family="dermatology", synonyms=["urticaria", "hives", "chronic urticaria", "acute urticaria", "nettle rash"], lay_terms=["hives", "welts", "itchy welts"]),
    Concept(id="dermatophytosis", label="Dermatophytosis", family="dermatology", synonyms=["dermatophytosis", "tinea", "ringworm", "tinea corporis", "tinea cruris", "tinea pedis"], lay_terms=["ringworm", "fungal skin infection", "tinea infection"]),
    Concept(id="scabies", label="Scabies", family="dermatology", synonyms=["scabies", "scabies infestation", "sarcoptic mange"], lay_terms=["scabies rash", "itch mite infection", "intense night itching"]),
    Concept(id="cellulitis", label="Cellulitis", family="dermatology", synonyms=["cellulitis", "skin cellulitis", "bacterial cellulitis", "bacterial skin infection"], lay_terms=["deep skin infection", "red warm swollen skin"]),
    Concept(id="alopecia_areata", label="Alopecia Areata", family="dermatology", synonyms=["alopecia areata", "spot baldness", "patchy hair loss"], lay_terms=["hair loss patches", "patchy baldness", "coin shaped hair loss"]),
    Concept(id="seborrheic_dermatitis", label="Seborrheic Dermatitis", family="dermatology", synonyms=["seborrheic dermatitis", "seborrhea", "seborrheic eczema"], lay_terms=["dandruff", "greasy scales", "cradle cap", "flaky scalp"]),
    Concept(id="hypertensive_nephropathy", label="Hypertensive Nephropathy", family="nephrology", synonyms=["hypertensive nephropathy", "hypertensive nephrosclerosis", "hypertensive renal disease", "hypertensive kidney disease"], lay_terms=["high blood pressure kidney damage", "hypertensive kidney disease"]),
    Concept(id="guillain_barre_syndrome", label="Guillain-Barré Syndrome", family="neurology", synonyms=["guillain-barre syndrome", "guillain barre syndrome", "gbs", "acute inflammatory demyelinating polyneuropathy", "aidp"], lay_terms=["rapid muscle weakness", "ascending paralysis"]),
    Concept(id="lung_cancer", label="Lung Cancer", family="oncology", synonyms=["lung cancer", "lung carcinoma", "non-small cell lung cancer", "nsclc", "small cell lung cancer", "sclc"], lay_terms=["lung tumor", "cancer of the lung"]),
    Concept(id="colorectal_cancer", label="Colorectal Cancer", family="oncology", synonyms=["colorectal cancer", "colon cancer", "rectal cancer", "bowel cancer", "colorectal carcinoma"], lay_terms=["colon cancer", "bowel cancer"]),
    Concept(id="oral_cancer", label="Oral Cancer", family="oncology", synonyms=["oral cancer", "oral cavity cancer", "mouth cancer", "oral squamous cell carcinoma"], lay_terms=["mouth cancer", "tongue cancer", "oral tumor"]),
    Concept(id="gastric_cancer", label="Gastric Cancer", family="oncology", synonyms=["gastric cancer", "stomach cancer", "gastric carcinoma", "gastric adenocarcinoma"], lay_terms=["stomach cancer", "stomach tumor"]),
    Concept(id="leukemia", label="Leukemia", family="oncology", synonyms=["leukemia", "leukaemia", "acute myeloid leukemia", "chronic lymphocytic leukemia", "acute lymphoblastic leukemia", "chronic myeloid leukemia", "aml", "cll", "all", "cml"], lay_terms=["blood cancer", "bone marrow cancer"]),
    Concept(id="ovarian_cancer", label="Ovarian Cancer", family="oncology", synonyms=["ovarian cancer", "ovarian carcinoma", "epithelial ovarian cancer"], lay_terms=["ovary cancer", "ovarian tumor"]),
]

PRIMARY_DIAGNOSES: list[str] = [
    # Standardized 50 Conditions across 5 Clinical Departments
    # Cardiology
    "Coronary Artery Disease",
    "Myocardial Infarction",
    "Heart Failure",
    "Atrial Fibrillation",
    "Hypertension",
    "Dyslipidemia",
    "Cardiomyopathy",
    "Aortic Stenosis",
    "Peripheral Artery Disease",
    "Unstable Angina",
    # Dermatology
    "Psoriasis",
    "Atopic Dermatitis",
    "Acne Vulgaris",
    "Vitiligo",
    "Urticaria",
    "Dermatophytosis",
    "Scabies",
    "Cellulitis",
    "Alopecia Areata",
    "Seborrheic Dermatitis",
    # Nephrology
    "CKD Stage 3",
    "CKD Stage 4",
    "Acute Kidney Injury",
    "Nephrotic Syndrome",
    "Glomerulonephritis",
    "Diabetic Nephropathy",
    "Kidney Stone",
    "Polycystic Kidney Disease",
    "Urinary Tract Infection",
    "Hypertensive Nephropathy",
    # Neurology
    "Stroke",
    "Transient Ischemic Attack",
    "Epilepsy",
    "Migraine",
    "Parkinson's Disease",
    "Alzheimer's Disease",
    "Multiple Sclerosis",
    "Peripheral Neuropathy",
    "Guillain-Barré Syndrome",
    "Bell's Palsy",
    # Oncology
    "Breast Cancer",
    "Lung Cancer",
    "Colorectal Cancer",
    "Prostate Cancer",
    "Cervical Cancer",
    "Oral Cancer",
    "Gastric Cancer",
    "Lymphoma",
    "Leukemia",
    "Ovarian Cancer",
    # Legacy / Broad categories
    "Ischemia",
    "Infarction",
    "Dysfunction",
    "Arrhythmia",
    "Fibrillation",
    "Valvulopathy",
    "Cardiomyopathy",
    "Malformation",
    "Inflammation",
    "Nephropathy",
    "Injury",
    "Nephrolithiasis",
    "Infection",
    "Cystosis",
    "Proteinuria",
    "Obstruction",
    "Seizures",
    "Neurodegeneration",
    "Dementia",
    "Headache",
    "Demyelination",
    "Neoplasm",
    "Neuropathy",
    "Carcinoma",
    "Adenocarcinoma",
    "Neoplasia",
    "Germinoma",
    "Lymphoma",
    "Plaques",
    "Lesions",
    "Erythema",
    "Pustules",
    "Erythroderma",
    "Onycholysis",
    "Scaling",
    "Hyperkeratosis",
    "Arthritis",
]

COMORBIDITIES: list[str] = [
    "Hypertension",
    "Diabetes Mellitus",
    "Dyslipidemia",
    "Obesity",
    "Heart Failure",
    "Chronic Kidney Disease",
    "Anaemia",
    "Coronary Artery Disease",
    "Thyroid Disorder",
    "Atrial Fibrillation",
    "Stroke",
    "Pulmonary Hypertension",
    "Arrhythmia",
    "Cardiomyopathy",
    "Developmental Disorders",
    "Myocarditis",
    "Pleural Effusion",
    "Autoimmune Disorders",
    "Kidney Disease",
    "Sepsis",
    "Urinary Tract Infection",
    "Hyperuricemia",
    "Metabolic Syndrome",
    "Kidney Stones",
    "Vesicoureteral Reflux",
    "Nephrotic Syndrome",
    "Liver Cysts",
    "Intracranial Aneurysm",
    "Diabetic Retinopathy",
    "Peripheral Neuropathy",
    "Thromboembolism",
    "Infection",
    "Depression",
    "Anxiety",
    "Cognitive Impairment",
    "Sleep Disorders",
    "Dementia",
    "Orthostatic Hypotension",
    "Osteoporosis",
    "Hearing Loss",
    "Encephalitis",
    "Seizure Disorder",
    "Memory Impairment",
    "Motor Dysfunction",
    "Urinary Dysfunction",
    "Hydrocephalus",
    "Cerebral Edema",
    "Vitamin B12 Deficiency",
    "Hypothyroidism",
    "Actinic Keratosis",
    "Other Skin Cancers",
    "Immunosuppression",
    "Thyroid Nodules",
    "Hashimoto's Thyroiditis",
    "Benign Prostatic Hyperplasia",
    "Breast Atypia",
    "Human Papillomavirus Infection",
    "HIV Infection",
    "Infertility",
    "Hypogonadism",
    "Cardiovascular Risk Factors",
    "Polycystic Ovary Syndrome",
    "Recurrent Infections",
    "Breast Cancer",
    "Fungal Infection",
    "Intertrigo",
    "Dehydration",
    "Hypothermia",
    "Electrolyte Imbalance",
    "Onychomycosis",
    "Plaque Psoriasis",
    "Psoriatic Arthritis",
    "Uveitis",
    "Inflammatory Bowel Disease",
    "Sexual Dysfunction",
    "Medication Overuse Headache",
    "Chronic Skin Ulcers",
]

# Map for ID lookups
CONCEPTS_BY_ID: dict[str, Concept] = {c.id: c for c in CONCEPTS}

# Ambiguous phrases that cannot uniquely resolve to a single concept
AMBIGUOUS_PATTERNS: list[str] = [
    r"^\s*diabetes\s*$",
    r"^\s*sugar\s*$",
    r"^\s*ckd\s*$",
    r"^\s*renal\s+disease\s*$",
    r"^\s*kidney\s+failure\s*$",
    r"^\s*renal\s+failure\s*$",
]

ALLOWLIST_MODIFIERS: set[str] = {
    "essential", "primary", "secondary", "stage", "chronic", "acute",
    "type", "mild", "moderate", "severe", "grade", "class",
    "1", "2", "3", "4", "i", "ii", "iii", "iv", "left", "right", "bilateral",
    "disease", "disorder", "syndrome", "condition", "early", "late"
}


def list_concepts() -> list[Concept]:
    """Return all curated clinical concepts."""
    return list(CONCEPTS)


def get_concept(concept_id: str) -> Optional[Concept]:
    """Retrieve concept by unique concept identifier."""
    return CONCEPTS_BY_ID.get(concept_id)


def list_concept_labels() -> list[str]:
    """Return sorted list of concept display labels."""
    return sorted([c.label for c in CONCEPTS])


def _clean_text(text: str) -> str:
    """Lowercase, strip non-alphanumeric punctuation while keeping whitespace and hyphens."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s-]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


CLINICAL_FRAMING_WORDS: set[str] = {
    "patient",
    "has",
    "had",
    "presents",
    "presenting",
    "with",
    "diagnosed",
    "dx",
    "hx",
    "history",
    "of",
    "known",
    "case",
    "a",
    "an",
    "the",
    "and",
    "or",
    "for",
    "in",
}


def normalize(text: Optional[str]) -> Optional[Concept]:
    """Normalize input clinical text to a unique Concept via whole-phrase or allowlist-qualified matching."""
    if not text or not str(text).strip():
        return None

    raw_str = str(text).strip()

    # If text contains parenthetical alternate terms e.g. "Stroke (Cerebrovascular Accident)"
    m_paren = re.match(r"^([^(]+)\s*\(([^)]+)\)$", raw_str)
    if m_paren:
        part1 = normalize(m_paren.group(1))
        part2 = normalize(m_paren.group(2))
        if part1 and part2 and part1.id == part2.id:
            return part1
        if part1:
            return part1
        if part2:
            return part2

    clean = _clean_text(raw_str)
    if not clean:
        return None

    # Check for known ambiguous terms without specific qualifiers
    for pattern in AMBIGUOUS_PATTERNS:
        if re.search(pattern, clean):
            return None

    clean_words = set(clean.split())

    # Candidate matches: (priority, match_len, Concept)
    matches: list[tuple[int, int, Concept]] = []

    for concept in CONCEPTS:
        if not getattr(concept, "searchable", True):
            continue

        # Check label, synonyms, and lay terms
        terms = [concept.label.lower()] + [s.lower() for s in concept.synonyms] + [l.lower() for l in concept.lay_terms]
        for term in terms:
            clean_term = _clean_text(term)
            if not clean_term:
                continue

            term_words = set(clean_term.split())

            # Exact whole-phrase match
            if clean == clean_term:
                matches.append((100, len(clean_term), concept))
                continue

            # Word-boundary match with extra words restricted to allowlist
            regex = r"\b" + re.escape(clean_term) + r"\b"
            if re.search(regex, clean):
                extra_words = clean_words - term_words - CLINICAL_FRAMING_WORDS
                # Any extra qualifying word that is NOT in allowlist rejects the match
                # (e.g. "portal", "ocular", "intracranial" are not in allowlist)
                if extra_words and not extra_words.issubset(ALLOWLIST_MODIFIERS):
                    continue
                matches.append((50, len(clean_term), concept))

    if not matches:
        return None

    # Sort by priority desc, then length desc
    matches.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best_priority, best_len, best_concept = matches[0]

    # Check if there is an ambiguous tie between two different concepts with the same priority & length
    tied = [c for prio, length, c in matches if prio == best_priority and length == best_len]
    if len(tied) > 1 and len(set(c.id for c in tied)) > 1:
        return None

    return best_concept

    return best_concept
