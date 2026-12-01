"""Tests for dataset cleaning, feature engineering, and model inference robustness."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from backend.predictor import NoShowPredictor
from ml.dataset import IDENTIFIER_COLUMNS, load_and_clean_dataset
from ml.features import FeatureEngineer

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "hospital_records.csv"
EVAL_PATH = PROJECT_ROOT / "ml" / "artifacts" / "evaluation_report.json"


def test_dataset_loader_cleans_invalid_records_and_drops_identifiers() -> None:
    X, y, stats = load_and_clean_dataset(DATA_PATH)
    assert stats.raw_rows == 110527
    assert stats.negative_lead_days_removed == 5
    assert stats.invalid_age_removed == 1
    assert stats.clean_rows == len(X) == len(y)
    for ident in IDENTIFIER_COLUMNS:
        assert ident not in X.columns
    assert "No-show" not in X.columns
    assert set(y.unique()).issubset({0, 1})


def test_feature_engineer_handles_missing_and_unseen_inputs() -> None:
    fe = FeatureEngineer()
    raw = pd.DataFrame(
        [
            {
                "Gender": None,
                "ScheduledDay": "2026-12-01T10:00:00Z",
                "AppointmentDay": "2026-12-10T00:00:00Z",
                "Age": None,
                "Neighbourhood": "UNSEEN_DISTRICT_XYZ",
                "Scholarship": 0,
                "Hipertension": 1,
                "Diabetes": 1,
                "Alcoholism": 0,
                "Handcap": 9,
                "SMS_received": 0,
            }
        ]
    )
    out = fe.transform(raw)
    assert len(out) == 1
    assert out.loc[0, "lead_days"] == 9.0
    assert out.loc[0, "chronic_condition_count"] == 3.0
    assert out.loc[0, "Handcap"] == 4
    assert out.loc[0, "age_group"] == "unknown"


def test_saved_model_predicts_on_unseen_and_partial_inputs() -> None:
    predictor = NoShowPredictor()
    res = predictor.predict_one(
        {
            "gender": "OTHER",
            "age": None,
            "neighbourhood": "COMPLETELY_UNSEEN_NEIGHBOURHOOD",
            "scheduled_day": "2026-12-01T09:00:00Z",
            "appointment_day": "2026-12-15",
            "consultation_fee": 200.0,
        }
    )
    assert 0.0 <= res["no_show_probability"] <= 1.0
    assert res["risk_category"] in {"Low", "Medium", "High"}
    assert res["revenue_at_risk"] == round(200.0 * res["no_show_probability"], 2)
    assert len(res["shap_factors"]) > 0
    assert "shap_value" in res["shap_factors"][0]


def test_evaluation_report_has_genuine_metrics() -> None:
    report = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    assert "Logistic Regression" in report["models_compared"]
    assert "Random Forest" in report["models_compared"]
    assert "Baseline XGBoost" in report["models_compared"]
    assert "Tuned XGBoost" in report["models_compared"]
    assert report["xgboost_installed"] is True
    assert report["selected_model"] in report["models_compared"]
    cal = report["calibrated_production_metrics"]
    assert 0.5 < cal["roc_auc"] < 1.0
    assert 0.1 < cal["pr_auc"] < 1.0
    assert len(report["threshold_sweep"]) >= 9
    assert len(report["calibration_diagram"]["calibrated"]["bins"]) >= 5
    assert len(report["shap_global_summary"]) >= 5
