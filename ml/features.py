"""Feature engineering and preprocessing pipeline for appointment no-show prediction."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC_FEATURES = [
    "Age",
    "Scholarship",
    "Hipertension",
    "Diabetes",
    "Alcoholism",
    "Handcap",
    "SMS_received",
    "lead_days",
    "lead_days_log",
    "is_same_day",
    "scheduled_hour",
    "scheduled_dayofweek",
    "appointment_dayofweek",
    "is_weekend_appt",
    "chronic_condition_count",
]

CATEGORICAL_FEATURES = [
    "Gender",
    "Neighbourhood",
    "age_group",
]


class FeatureEngineer(BaseEstimator, TransformerMixin):
    """
    Transforms raw appointment fields into model-ready features.
    Robust against missing values, out-of-range numbers, and unseen categories.
    """

    def fit(self, X: pd.DataFrame, y: Any = None) -> "FeatureEngineer":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        df = X.copy()

        # Ensure expected columns exist even for partial unseen inputs
        expected_defaults: dict[str, Any] = {
            "Gender": "F",
            "ScheduledDay": pd.NaT,
            "AppointmentDay": pd.NaT,
            "Age": np.nan,
            "Neighbourhood": "UNKNOWN",
            "Scholarship": 0,
            "Hipertension": 0,
            "Diabetes": 0,
            "Alcoholism": 0,
            "Handcap": 0,
            "SMS_received": 0,
        }
        for col, default_val in expected_defaults.items():
            if col not in df.columns:
                df[col] = default_val

        # Clean Gender & Neighbourhood
        df["Gender"] = (
            df["Gender"]
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip()
            .str.upper()
            .replace({"": "UNKNOWN", "NAN": "UNKNOWN", "NONE": "UNKNOWN"})
        )
        df["Neighbourhood"] = (
            df["Neighbourhood"]
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip()
            .str.upper()
            .replace({"": "UNKNOWN", "NAN": "UNKNOWN", "NONE": "UNKNOWN"})
        )

        # Clean Age
        age = pd.to_numeric(df["Age"], errors="coerce")
        age = age.where((age >= 0) & (age <= 115), np.nan)
        df["Age"] = age

        # Clean binary flags (0/1)
        for flag_col in ["Scholarship", "Hipertension", "Diabetes", "Alcoholism", "SMS_received"]:
            vals = pd.to_numeric(df[flag_col], errors="coerce").fillna(0)
            df[flag_col] = (vals > 0).astype(int)

        # Handcap ranges 0..4 in the dataset
        handcap = pd.to_numeric(df["Handcap"], errors="coerce").fillna(0)
        df["Handcap"] = handcap.clip(lower=0, upper=4).astype(int)

        # Parse dates safely
        sched_dt = pd.to_datetime(df["ScheduledDay"], errors="coerce", utc=True).dt.tz_localize(None)
        appt_dt = pd.to_datetime(df["AppointmentDay"], errors="coerce", utc=True).dt.tz_localize(None)

        # Fallback if one date is missing at inference time
        sched_norm = sched_dt.dt.normalize()
        appt_norm = appt_dt.dt.normalize()

        raw_lead = (appt_norm - sched_norm).dt.days
        lead_days = raw_lead.fillna(0).clip(lower=0, upper=365)

        df["lead_days"] = lead_days.astype(float)
        df["lead_days_log"] = np.log1p(df["lead_days"])
        df["is_same_day"] = (df["lead_days"] == 0).astype(int)
        df["scheduled_hour"] = sched_dt.dt.hour.fillna(9).astype(float)
        df["scheduled_dayofweek"] = sched_dt.dt.day_of_week.fillna(0).astype(float)
        df["appointment_dayofweek"] = appt_dt.dt.day_of_week.fillna(0).astype(float)
        df["is_weekend_appt"] = (df["appointment_dayofweek"] >= 5).astype(int)

        df["chronic_condition_count"] = (
            df["Hipertension"]
            + df["Diabetes"]
            + df["Alcoholism"]
            + (df["Handcap"] > 0).astype(int)
        ).astype(float)

        # Age bucket (handles NaN cleanly via 'unknown')
        age_bins = [-0.1, 12, 24, 44, 64, 120]
        age_labels = ["child", "young_adult", "adult", "middle_aged", "senior"]
        age_bucket = pd.cut(df["Age"], bins=age_bins, labels=age_labels)
        df["age_group"] = age_bucket.astype(object).where(age_bucket.notna(), "unknown").astype(str)

        return df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]


def build_preprocessor() -> ColumnTransformer:
    """Build ColumnTransformer handling numeric imputation/scaling and unseen categoricals."""
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False, min_frequency=10),
            ),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, NUMERIC_FEATURES),
            ("cat", categorical_pipeline, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )
