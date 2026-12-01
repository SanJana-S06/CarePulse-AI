"""Dataset loader and validator for the hospital medical appointments CSV."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

REQUIRED_COLUMNS = [
    "Gender",
    "ScheduledDay",
    "AppointmentDay",
    "Age",
    "Neighbourhood",
    "Scholarship",
    "Hipertension",
    "Diabetes",
    "Alcoholism",
    "Handcap",
    "SMS_received",
    "No-show",
]

IDENTIFIER_COLUMNS = ["PatientId", "AppointmentID"]
TARGET_COLUMN = "No-show"


@dataclass
class DatasetLoadStats:
    raw_rows: int
    duplicates_removed: int
    missing_or_invalid_target_removed: int
    invalid_dates_removed: int
    negative_lead_days_removed: int
    invalid_age_removed: int
    clean_rows: int
    positive_count: int
    negative_count: int
    positive_rate: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_rows": self.raw_rows,
            "duplicates_removed": self.duplicates_removed,
            "missing_or_invalid_target_removed": self.missing_or_invalid_target_removed,
            "invalid_dates_removed": self.invalid_dates_removed,
            "negative_lead_days_removed": self.negative_lead_days_removed,
            "invalid_age_removed": self.invalid_age_removed,
            "clean_rows": self.clean_rows,
            "positive_count": self.positive_count,
            "negative_count": self.negative_count,
            "positive_rate": round(self.positive_rate, 6),
        }


def read_raw_hospital_csv(csv_path: Path | str) -> pd.DataFrame:
    """Read hospital_records.csv whether it is plain CSV or zip-compressed CSV."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            csv_members = [name for name in zf.namelist() if name.lower().endswith(".csv")]
            if not csv_members:
                raise ValueError(f"Zip archive {path} contains no CSV file.")
            with zf.open(csv_members[0]) as fh:
                return pd.read_csv(fh)

    return pd.read_csv(path)


def load_and_clean_dataset(csv_path: Path | str) -> tuple[pd.DataFrame, pd.Series, DatasetLoadStats]:
    """
    Load the medical appointments dataset, remove invalid records,
    and strip patient/appointment identifiers to prevent leakage.
    """
    df = read_raw_hospital_csv(csv_path)
    raw_rows = len(df)

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Dataset missing required columns: {missing_cols}")

    # Remove duplicate appointment records if AppointmentID exists
    before_dup = len(df)
    if "AppointmentID" in df.columns:
        df = df.drop_duplicates(subset=["AppointmentID"]).copy()
    else:
        df = df.drop_duplicates().copy()
    duplicates_removed = before_dup - len(df)

    # Validate target variable
    before_target = len(df)
    df[TARGET_COLUMN] = df[TARGET_COLUMN].astype(str).str.strip()
    df = df[df[TARGET_COLUMN].isin(["Yes", "No"])].copy()
    missing_or_invalid_target_removed = before_target - len(df)

    # Parse and validate dates
    before_dates = len(df)
    sched_dt = pd.to_datetime(df["ScheduledDay"], errors="coerce", utc=True).dt.tz_localize(None)
    appt_dt = pd.to_datetime(df["AppointmentDay"], errors="coerce", utc=True).dt.tz_localize(None)
    valid_dates = sched_dt.notna() & appt_dt.notna()
    df = df.loc[valid_dates].copy()
    sched_dt = sched_dt.loc[valid_dates]
    appt_dt = appt_dt.loc[valid_dates]
    invalid_dates_removed = before_dates - len(df)

    # Filter negative lead time (Scheduled date strictly after Appointment date)
    before_lead = len(df)
    lead_days = (appt_dt.dt.normalize() - sched_dt.dt.normalize()).dt.days
    valid_lead = lead_days >= 0
    df = df.loc[valid_lead].copy()
    negative_lead_days_removed = before_lead - len(df)

    # Filter invalid Age values (< 0 or > 115)
    before_age = len(df)
    df["Age"] = pd.to_numeric(df["Age"], errors="coerce")
    valid_age = df["Age"].notna() & (df["Age"] >= 0) & (df["Age"] <= 115)
    df = df.loc[valid_age].copy()
    invalid_age_removed = before_age - len(df)

    # Extract target and drop identifiers to ensure zero leakage
    y = (df[TARGET_COLUMN] == "Yes").astype(int).reset_index(drop=True)
    drop_cols = [col for col in IDENTIFIER_COLUMNS + [TARGET_COLUMN] if col in df.columns]
    X = df.drop(columns=drop_cols).reset_index(drop=True)

    pos_count = int((y == 1).sum())
    neg_count = int((y == 0).sum())
    clean_rows = len(X)

    stats = DatasetLoadStats(
        raw_rows=raw_rows,
        duplicates_removed=duplicates_removed,
        missing_or_invalid_target_removed=missing_or_invalid_target_removed,
        invalid_dates_removed=invalid_dates_removed,
        negative_lead_days_removed=negative_lead_days_removed,
        invalid_age_removed=invalid_age_removed,
        clean_rows=clean_rows,
        positive_count=pos_count,
        negative_count=neg_count,
        positive_rate=pos_count / clean_rows if clean_rows else 0.0,
    )
    return X, y, stats
