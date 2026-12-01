"""Real-time ML inference service wrapping the saved scikit-learn pipeline."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.explain import explain_single_prediction
from ml.features import FeatureEngineer  # noqa: F401 - needed for joblib unpickling

ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "best_model.joblib"
METADATA_PATH = ARTIFACTS_DIR / "metadata.json"
EVALUATION_PATH = ARTIFACTS_DIR / "evaluation_report.json"


class NoShowPredictor:
    """Loads the trained calibrated pipeline and executes real-time risk scoring."""

    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        metadata_path: Path = METADATA_PATH,
        evaluation_path: Path = EVALUATION_PATH,
    ) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"Trained model artifact not found at {model_path}. Run `python ml/train.py` first."
            )
        self.model = joblib.load(model_path)
        self.metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        self.evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
        self.low_max = float(self.metadata["risk_thresholds"]["low_max"])
        self.medium_max = float(self.metadata["risk_thresholds"]["medium_max"])
        self.model_name = str(self.evaluation["selected_model"])
        self.model_roc_auc = float(self.evaluation["calibrated_production_metrics"]["roc_auc"])
        self.model_pr_auc = float(self.evaluation["calibrated_production_metrics"]["pr_auc"])

    def classify_risk(self, probability: float) -> str:
        if probability < self.low_max:
            return "Low"
        if probability < self.medium_max:
            return "Medium"
        return "High"

    @staticmethod
    def build_recommended_action(risk_category: str, lead_days: int, sms_received: int) -> str:
        if risk_category == "High":
            if sms_received == 0:
                return "High no-show risk: Trigger immediate SMS + in-app confirmation reminder and consider overbooking buffer."
            return "High no-show risk: Follow up with patient call/portal confirmation 24h prior to visit."
        if risk_category == "Medium":
            if lead_days >= 7:
                return "Moderate risk (long lead window): Schedule automated 48h & 24h reminder notifications."
            return "Moderate risk: Send standard in-app confirmation reminder."
        return "Low risk: Standard appointment workflow; no intensive outreach required."

    @staticmethod
    def compute_lead_days(scheduled_day: str, appointment_day: str) -> int:
        sched = pd.to_datetime(scheduled_day, errors="coerce", utc=True)
        appt = pd.to_datetime(appointment_day, errors="coerce", utc=True)
        if pd.isna(sched) or pd.isna(appt):
            raise ValueError("Invalid date format for scheduled_day or appointment_day.")
        delta = (appt.tz_localize(None).normalize() - sched.tz_localize(None).normalize()).days
        return max(0, int(delta))

    @staticmethod
    def _to_model_row(record: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        scheduled_day = record.get("scheduled_day") or now_iso
        appointment_day = record["appointment_day"]
        return {
            "Gender": record.get("gender", "UNKNOWN"),
            "ScheduledDay": scheduled_day,
            "AppointmentDay": appointment_day,
            "Age": record.get("age"),
            "Neighbourhood": record.get("neighbourhood", "UNKNOWN"),
            "Scholarship": record.get("scholarship", 0),
            "Hipertension": record.get("hypertension", 0),
            "Diabetes": record.get("diabetes", 0),
            "Alcoholism": record.get("alcoholism", 0),
            "Handcap": record.get("handicap", 0),
            "SMS_received": record.get("sms_received", 0),
        }

    def predict_one(self, record: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        scheduled_day = record.get("scheduled_day") or now_iso
        appointment_day = str(record["appointment_day"])

        # Validate dates early
        sched_ts = pd.to_datetime(scheduled_day, errors="coerce", utc=True)
        appt_ts = pd.to_datetime(appointment_day, errors="coerce", utc=True)
        if pd.isna(appt_ts):
            raise ValueError(f"Unparseable appointment_day: {appointment_day}")
        if pd.isna(sched_ts):
            raise ValueError(f"Unparseable scheduled_day: {scheduled_day}")

        row = self._to_model_row({**record, "scheduled_day": scheduled_day})
        df = pd.DataFrame([row])

        prob = float(self.model.predict_proba(df)[:, 1][0])
        prob = round(min(max(prob, 0.0), 1.0), 4)
        risk_category = self.classify_risk(prob)
        fee = float(record.get("consultation_fee", self.metadata.get("default_consultation_fee", 150.0)))
        revenue_at_risk = round(fee * prob, 2)

        lead_days = self.compute_lead_days(scheduled_day, appointment_day)
        sms_received = int(bool(record.get("sms_received", 0)))
        chronic_count = (
            int(bool(record.get("hypertension", 0)))
            + int(bool(record.get("diabetes", 0)))
            + int(bool(record.get("alcoholism", 0)))
            + int(int(record.get("handicap", 0) or 0) > 0)
        )

        feature_signals = {
            "lead_days": lead_days,
            "is_same_day": lead_days == 0,
            "chronic_condition_count": chronic_count,
            "sms_received": sms_received,
            "neighbourhood": str(row["Neighbourhood"]).upper(),
        }

        shap_factors: list[dict[str, Any]] = []
        try:
            shap_factors = explain_single_prediction(self.model, df, feature_signals)
        except Exception:
            shap_factors = []

        return {
            "no_show_probability": prob,
            "risk_category": risk_category,
            "revenue_at_risk": revenue_at_risk,
            "consultation_fee": round(fee, 2),
            "recommended_action": self.build_recommended_action(risk_category, lead_days, sms_received),
            "feature_signals": feature_signals,
            "shap_factors": shap_factors,
            "model_name": self.model_name,
            "model_roc_auc": self.model_roc_auc,
            "model_pr_auc": self.model_pr_auc,
        }

    def predict_batch(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not records:
            return []
        rows = [self._to_model_row(r) for r in records]
        df = pd.DataFrame(rows)
        probs = self.model.predict_proba(df)[:, 1]
        results = []
        for rec, prob_raw in zip(records, probs):
            prob = round(float(min(max(prob_raw, 0.0), 1.0)), 4)
            risk_category = self.classify_risk(prob)
            fee = float(rec.get("consultation_fee", 150.0))
            results.append(
                {
                    "no_show_probability": prob,
                    "risk_category": risk_category,
                    "revenue_at_risk": round(fee * prob, 2),
                }
            )
        return results
