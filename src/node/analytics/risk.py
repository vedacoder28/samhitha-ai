from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import pathlib
from typing import Any, Optional
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
import config
from src.node.analytics.features import FEATURE_NAMES, card_to_features, format_reason
from src.node.db import get_hospital_dir


@dataclass
class RiskResult:
    """Predictive admission risk outcome, probability, and explanatory reasons."""

    method: str  # "model" or "heuristic"
    band: str  # "Low", "Medium", "High"
    prob: Optional[float]
    reasons: list[str] = field(default_factory=list)
    n_train: int = 0
    cv_auc: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert RiskResult instance to dictionary."""
        return {
            "method": self.method,
            "band": self.band,
            "prob": self.prob,
            "reasons": self.reasons,
            "n_train": self.n_train,
            "cv_auc": self.cv_auc,
        }


def get_models_dir(hospital: str) -> pathlib.Path:
    """Return filesystem directory for saved machine learning artifacts."""
    m_dir = get_hospital_dir(hospital) / "models"
    m_dir.mkdir(parents=True, exist_ok=True)
    return m_dir


def train_risk(
    cards: list[dict[str, Any]], hospital: str
) -> dict[str, Any]:
    """Train admission risk model if sample size and class balance criteria are met."""
    labeled_cards = [
        c
        for c in cards
        if c.get("admitted_30d") is not None and c.get("admitted_30d") in (0, 1)
    ]
    y_vals = [int(c["admitted_30d"]) for c in labeled_cards]
    n_total = len(y_vals)
    n_pos = sum(y_vals)
    n_neg = n_total - n_pos

    models_dir = get_models_dir(hospital)
    report_file = models_dir / "risk_report.json"
    model_file = models_dir / "risk.joblib"

    # Strict thresholds: >= 50 labeled cases, >= 10 per class
    if (
        n_total < config.MIN_TRAIN_RISK
        or n_pos < config.MIN_PER_CLASS
        or n_neg < config.MIN_PER_CLASS
    ):
        status_info = {
            "status": "not_enough_data",
            "n": n_total,
            "n_pos": n_pos,
            "n_neg": n_neg,
            "min_required": config.MIN_TRAIN_RISK,
            "min_per_class": config.MIN_PER_CLASS,
        }
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(status_info, f, indent=2)
        return status_info

    X_mat = np.array([card_to_features(c) for c in labeled_cards])
    y_vec = np.array(y_vals)

    # Stratified 5-fold CV ROC-AUC
    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced", max_iter=1000, random_state=42
                ),
            ),
        ]
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    scores = cross_val_score(pipeline, X_mat, y_vec, cv=cv, scoring="roc_auc")
    cv_auc = float(np.mean(scores))

    if cv_auc < config.MIN_AUC:
        status_info = {
            "status": "unreliable",
            "cv_auc": round(cv_auc, 3),
            "n": n_total,
            "message": f"Model ROC-AUC ({cv_auc:.2f}) is below minimum reliability threshold ({config.MIN_AUC}).",
        }
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(status_info, f, indent=2)
        return status_info

    # Fit final pipeline on all data and persist
    pipeline.fit(X_mat, y_vec)
    joblib.dump(pipeline, model_file)

    clf = pipeline.named_steps["clf"]
    scaler = pipeline.named_steps["scaler"]
    coeffs = clf.coef_[0].tolist()

    report = {
        "status": "trained",
        "n": n_total,
        "n_pos": n_pos,
        "cv_auc": round(cv_auc, 3),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "feature_names": FEATURE_NAMES,
        "coefficients": [round(c, 4) for c in coeffs],
        "means": scaler.mean_.tolist(),
        "scales": scaler.scale_.tolist(),
    }
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


def predict_risk(card: dict[str, Any], hospital: str) -> RiskResult:
    """Predict 30-day hospital admission risk using trained logistic regression or transparent heuristic."""
    models_dir = get_models_dir(hospital)
    model_file = models_dir / "risk.joblib"
    report_file = models_dir / "risk_report.json"

    # Attempt model-based prediction
    if model_file.exists() and report_file.exists():
        try:
            with open(report_file, "r", encoding="utf-8") as f:
                report = json.load(f)

            if report.get("status") == "trained":
                pipeline = joblib.load(model_file)
                features = card_to_features(card)
                prob = float(pipeline.predict_proba([features])[0][1])

                # Determine risk band
                if prob < config.RISK_BANDS["Low"][1]:
                    band = "Low"
                elif prob < config.RISK_BANDS["Medium"][1]:
                    band = "Medium"
                else:
                    band = "High"

                # Feature contributions: coeff * standardized_val
                clf = pipeline.named_steps["clf"]
                scaler = pipeline.named_steps["scaler"]
                std_features = scaler.transform([features])[0]
                coeffs = clf.coef_[0]

                contributions = []
                for feat_name, std_val, coef in zip(
                    FEATURE_NAMES, std_features, coeffs
                ):
                    impact = coef * std_val
                    contributions.append((feat_name, impact))

                # Sort top positive risk drivers
                contributions.sort(key=lambda x: x[1], reverse=True)
                reasons = [
                    format_reason(feat, True)
                    for feat, impact in contributions
                    if impact > 0.05
                ][:3]
                if not reasons:
                    reasons = ["standard clinical indicators"]

                return RiskResult(
                    method="model",
                    band=band,
                    prob=round(prob, 2),
                    reasons=reasons,
                    n_train=int(report.get("n", 0)),
                    cv_auc=float(report.get("cv_auc", 0.0)),
                )
        except Exception:
            pass

    # Heuristic fallback (transparent points-based score)
    points = 0
    reasons: list[str] = []

    egfr_val = card.get("egfr")
    if egfr_val is not None and float(egfr_val) < 45.0:
        points += 1
        reasons.append("reduced kidney function (eGFR < 45)")

    glu_val = card.get("glucose")
    if glu_val is not None and float(glu_val) > 180.0:
        points += 1
        reasons.append("high blood sugar (> 180 mg/dL)")

    st_str = str(card.get("status", "")).lower()
    if any(s in st_str for s in ["stable", "unresponsive", "adverse"]):
        points += 1
        reasons.append("sub-optimal therapeutic response")

    comorbs_raw = card.get("comorbidities_csv") or card.get("comorbidities", "")
    comorbs_list = (
        [c.strip() for c in comorbs_raw.split(",") if c.strip()]
        if isinstance(comorbs_raw, str)
        else list(comorbs_raw)
    )
    if len(comorbs_list) >= 3:
        points += 1
        reasons.append(f"multiple chronic comorbidities ({len(comorbs_list)})")

    age_val = card.get("age_mid")
    if age_val is not None and float(age_val) >= 65.0:
        points += 1
        reasons.append("advanced age (≥ 65)")

    if points <= 1:
        band = "Low"
    elif points <= 3:
        band = "Medium"
    else:
        band = "High"

    if not reasons:
        reasons = ["baseline vital signs within monitored ranges"]

    return RiskResult(
        method="heuristic",
        band=band,
        prob=None,  # NEVER report percentage for heuristic
        reasons=reasons[:3],
        n_train=0,
        cv_auc=None,
    )
