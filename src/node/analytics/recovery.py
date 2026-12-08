from datetime import datetime, timezone
import json
import pathlib
from typing import Any, Optional
import joblib
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
import config
from src.node.analytics.features import FEATURE_NAMES, card_to_features
from src.node.db import get_hospital_dir, query_cards
from src.node.schemas import ScrubbedQuery
from src.node.similarity import relevance_gate


def get_models_dir(hospital: str) -> pathlib.Path:
    """Return filesystem directory for saved machine learning artifacts."""
    m_dir = get_hospital_dir(hospital) / "models"
    m_dir.mkdir(parents=True, exist_ok=True)
    return m_dir


def train_recovery(
    cards: list[dict[str, Any]], hospital: str
) -> dict[str, Any]:
    """Train recovery duration regression model if sample size meets requirements."""
    labeled_cards = [
        c
        for c in cards
        if c.get("days_to_recovery") is not None and float(c["days_to_recovery"]) > 0
    ]
    n_total = len(labeled_cards)

    models_dir = get_models_dir(hospital)
    report_file = models_dir / "recovery_report.json"
    model_file = models_dir / "recovery.joblib"

    if n_total < config.MIN_TRAIN_RECOVERY:
        status_info = {
            "status": "not_enough_data",
            "n": n_total,
            "min_required": config.MIN_TRAIN_RECOVERY,
        }
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(status_info, f, indent=2)
        return status_info

    X_mat = np.array([card_to_features(c) for c in labeled_cards])
    y_vec = np.array([float(c["days_to_recovery"]) for c in labeled_cards])

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("reg", Ridge(random_state=42)),
        ]
    )

    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    scores = cross_val_score(
        pipeline, X_mat, y_vec, cv=cv, scoring="neg_mean_absolute_error"
    )
    cv_mae = float(np.mean(-scores))

    pipeline.fit(X_mat, y_vec)
    joblib.dump(pipeline, model_file)

    reg = pipeline.named_steps["reg"]
    r_coeffs = dict(zip(FEATURE_NAMES, [round(float(c), 4) for c in reg.coef_]))

    report = {
        "status": "trained",
        "n": n_total,
        "cv_mae": round(cv_mae, 1),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "coefficients": r_coeffs,
    }
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


def predict_recovery(card: dict[str, Any], hospital: str) -> dict[str, Any]:
    """Predict expected days to recovery using Ridge regression or historical cohort median."""
    models_dir = get_models_dir(hospital)
    model_file = models_dir / "recovery.joblib"
    report_file = models_dir / "recovery_report.json"

    # Model prediction
    if model_file.exists() and report_file.exists():
        try:
            with open(report_file, "r", encoding="utf-8") as f:
                report = json.load(f)

            if report.get("status") == "trained":
                pipeline = joblib.load(model_file)
                features = card_to_features(card)
                pred_val = float(pipeline.predict([features])[0])
                cv_mae = float(report.get("cv_mae", 3.0))

                val = max(1.0, round(pred_val, 1))
                return {
                    "method": "model",
                    "value": val,
                    "mae": cv_mae,
                    "display": f"≈ {round(val)} days ± {round(cv_mae)}",
                    "n_train": report.get("n", 0),
                }
        except Exception:
            pass

    # Historical cohort fallback
    try:
        cards = query_cards(hospital)
        comorbs_raw = card.get("comorbidities_csv") or card.get("comorbidities", "")
        comorbs = (
            [c.strip() for c in comorbs_raw.split(",") if c.strip()]
            if isinstance(comorbs_raw, str)
            else list(comorbs_raw)
        )
        q = ScrubbedQuery(
            diagnosis=card.get("primary_diagnosis", "General"),
            comorbidities=comorbs,
            age_mid=card.get("age_mid"),
            requester=hospital,
        )

        similar_days = [
            float(c["days_to_recovery"])
            for c in cards
            if c.get("days_to_recovery") is not None
            and relevance_gate(q, c)
            and float(c["days_to_recovery"]) > 0
        ]

        if len(similar_days) >= 3:
            med = float(np.median(similar_days))
            return {
                "method": "historical",
                "value": round(med, 1),
                "n": len(similar_days),
                "display": f"Median {round(med)} days in {len(similar_days)} similar cases",
            }
    except Exception:
        pass

    return {
        "method": "historical",
        "value": None,
        "n": 0,
        "display": "Not enough data",
    }
