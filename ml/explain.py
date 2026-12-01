"""Exact TreeSHAP explainability for calibrated/uncalibrated XGBoost pipelines."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


DOMAIN_GROUPS: list[tuple[str, tuple[str, ...]]] = [
    ("Lead Time (Days & Same-Day)", ("lead_days", "lead_days_log", "is_same_day")),
    ("Patient Age & Group", ("Age", "age_group_")),
    ("Neighbourhood", ("Neighbourhood_",)),
    ("SMS Reminder Sent", ("SMS_received",)),
    ("Scheduled Hour of Day", ("scheduled_hour",)),
    ("Day of Week (Book / Visit)", ("scheduled_dayofweek", "appointment_dayofweek", "is_weekend_appt")),
    ("Chronic Conditions", ("chronic_condition_count", "Hipertension", "Diabetes", "Alcoholism", "Handcap")),
    ("Scholarship (Welfare Aid)", ("Scholarship",)),
    ("Gender", ("Gender_",)),
]


def _map_feature_to_domain(cleaned_name: str) -> str:
    for group_label, prefixes in DOMAIN_GROUPS:
        for prefix in prefixes:
            if cleaned_name == prefix or cleaned_name.startswith(prefix):
                return group_label
    return cleaned_name


def _extract_pipelines(model: Any) -> list[Any]:
    """Return underlying fitted Pipeline(s) from either a Pipeline or CalibratedClassifierCV."""
    if hasattr(model, "calibrated_classifiers_"):
        return [cc.estimator for cc in model.calibrated_classifiers_]
    return [model]


def compute_grouped_shap(
    model: Any, X_raw: pd.DataFrame
) -> tuple[list[str], np.ndarray, np.ndarray]:
    """
    Compute exact TreeSHAP contributions (log-odds space) aggregated into interpretable
    clinical/scheduling domain groups, averaged across CV fold estimators when calibrated.
    Returns (domain_names, grouped_shap_matrix [n_samples, n_groups], base_values [n_samples]).
    """
    import xgboost as xgb

    pipelines = _extract_pipelines(model)
    domain_names = [label for label, _ in DOMAIN_GROUPS]
    domain_idx = {name: i for i, name in enumerate(domain_names)}

    n_samples = len(X_raw)
    grouped_accum = np.zeros((n_samples, len(domain_names)), dtype=float)
    base_accum = np.zeros(n_samples, dtype=float)

    for pipe in pipelines:
        features_step = pipe.named_steps["features"]
        pre_step = pipe.named_steps["preprocessor"]
        clf = pipe.named_steps["classifier"]
        if not hasattr(clf, "get_booster"):
            raise ValueError("TreeSHAP requires an XGBoost classifier inside the pipeline.")

        X_fe = features_step.transform(X_raw)
        X_tr = pre_step.transform(X_fe)
        raw_names = list(pre_step.get_feature_names_out())
        cleaned_names = [n.split("__", 1)[-1] for n in raw_names]

        contribs = clf.get_booster().predict(xgb.DMatrix(X_tr), pred_contribs=True)
        # Last column is bias term
        feat_contribs = contribs[:, :-1]
        base_accum += contribs[:, -1]

        for col_i, cname in enumerate(cleaned_names):
            grp = _map_feature_to_domain(cname)
            if grp in domain_idx:
                grouped_accum[:, domain_idx[grp]] += feat_contribs[:, col_i]

    n_pipes = float(len(pipelines))
    return domain_names, grouped_accum / n_pipes, base_accum / n_pipes


def summarize_global_shap(
    model: Any,
    X_sample: pd.DataFrame,
    y_prob_sample: np.ndarray,
) -> list[dict[str, Any]]:
    """Summarize global SHAP feature importance and risk direction across a sample."""
    domain_names, shap_mat, _ = compute_grouped_shap(model, X_sample)
    mean_abs = np.mean(np.abs(shap_mat), axis=0)
    total_abs = float(np.sum(mean_abs)) or 1.0

    high_mask = y_prob_sample >= np.median(y_prob_sample)
    low_mask = ~high_mask

    summary = []
    for i, name in enumerate(domain_names):
        col_shap = shap_mat[:, i]
        high_mean = float(np.mean(col_shap[high_mask])) if np.any(high_mask) else 0.0
        low_mean = float(np.mean(col_shap[low_mask])) if np.any(low_mask) else 0.0
        summary.append(
            {
                "feature": name,
                "mean_abs_shap": round(float(mean_abs[i]), 4),
                "relative_share_pct": round(float(mean_abs[i] / total_abs * 100.0), 2),
                "mean_shap_high_risk": round(high_mean, 4),
                "mean_shap_low_risk": round(low_mean, 4),
            }
        )

    summary.sort(key=lambda item: item["mean_abs_shap"], reverse=True)
    return summary


def explain_single_prediction(
    model: Any,
    X_one: pd.DataFrame,
    feature_signals: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute sorted per-patient TreeSHAP factor explanations."""
    domain_names, shap_mat, _ = compute_grouped_shap(model, X_one)
    vals = shap_mat[0]

    signal_labels = {
        "Lead Time (Days & Same-Day)": f"{feature_signals.get('lead_days', 0)}d lead",
        "Patient Age & Group": f"Age {X_one['Age'].iloc[0] if pd.notna(X_one['Age'].iloc[0]) else 'N/A'}",
        "Neighbourhood": str(feature_signals.get("neighbourhood", "UNKNOWN")),
        "SMS Reminder Sent": "Yes" if int(feature_signals.get("sms_received", 0)) else "No",
        "Chronic Conditions": f"{feature_signals.get('chronic_condition_count', 0)} condition(s)",
        "Scholarship (Welfare Aid)": "Yes" if int(X_one["Scholarship"].iloc[0] or 0) else "No",
        "Gender": str(X_one["Gender"].iloc[0] or "UNKNOWN"),
    }

    factors = []
    for name, sval in zip(domain_names, vals):
        sval_f = float(sval)
        factors.append(
            {
                "feature": name,
                "shap_value": round(sval_f, 4),
                "abs_shap": round(abs(sval_f), 4),
                "direction": "increases_risk" if sval_f >= 0 else "decreases_risk",
                "display_value": signal_labels.get(name, ""),
            }
        )

    factors.sort(key=lambda item: item["abs_shap"], reverse=True)
    return factors
