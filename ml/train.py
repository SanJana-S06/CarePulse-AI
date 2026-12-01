"""Model training, imbalance handling, comparison, calibration, and reporting."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline

# Ensure project root is on sys.path when run as `python ml/train.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.dataset import load_and_clean_dataset
from ml.features import FeatureEngineer, build_preprocessor

DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "hospital_records.csv"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"


def find_optimal_f1_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """Find probability threshold maximizing F1-score using precision-recall curve."""
    precisions, recalls, thresholds = precision_recall_curve(y_true, y_prob)
    if len(thresholds) == 0:
        return 0.5
    denom = precisions[:-1] + recalls[:-1]
    f1_scores = np.divide(
        2 * precisions[:-1] * recalls[:-1],
        denom,
        out=np.zeros_like(denom, dtype=float),
        where=denom > 0,
    )
    best_idx = int(np.argmax(f1_scores))
    return float(thresholds[best_idx])


def downsample_curve(x: np.ndarray, y: np.ndarray, max_points: int = 80) -> list[dict[str, float]]:
    """Downsample ROC/PR curve arrays cleanly for frontend Plotly rendering."""
    if len(x) <= max_points:
        indices = np.arange(len(x))
    else:
        indices = np.linspace(0, len(x) - 1, max_points, dtype=int)
    return [{"x": round(float(x[i]), 4), "y": round(float(y[i]), 4)} for i in indices]


def evaluate_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute comprehensive imbalanced-classification metrics."""
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()

    fpr, tpr, _ = roc_curve(y_true, y_prob)
    prec_curve, rec_curve, _ = precision_recall_curve(y_true, y_prob)

    return {
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "optimal_threshold": round(float(threshold), 4),
        "mean_predicted_probability": round(float(np.mean(y_prob)), 4),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "roc_curve": downsample_curve(fpr, tpr),
        "pr_curve": downsample_curve(rec_curve[::-1], prec_curve[::-1]),
    }


def extract_feature_importances(pipeline: Pipeline, top_n: int = 15) -> list[dict[str, Any]]:
    """Extract top feature importances or absolute coefficients from a fitted pipeline."""
    preprocessor = pipeline.named_steps["preprocessor"]
    model = pipeline.named_steps["classifier"]

    feature_names = list(preprocessor.get_feature_names_out())
    cleaned_names = [name.split("__", 1)[-1] for name in feature_names]

    if hasattr(model, "feature_importances_"):
        importances = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        importances = np.abs(np.asarray(model.coef_, dtype=float).ravel())
    else:
        return []

    total = float(np.sum(importances)) or 1.0
    pairs = sorted(
        zip(cleaned_names, importances / total),
        key=lambda item: item[1],
        reverse=True,
    )[:top_n]
    return [
        {"feature": feat, "importance": round(float(score), 4)}
        for feat, score in pairs
    ]


def build_candidate_models(scale_pos_weight: float) -> tuple[dict[str, Any], bool]:
    """Construct Logistic Regression, Random Forest, and XGBoost (if installed)."""
    candidates: dict[str, Any] = {
        "Logistic Regression": LogisticRegression(
            max_iter=1000,
            class_weight="balanced",
            C=1.0,
            random_state=42,
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=16,
            min_samples_leaf=10,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        ),
    }

    xgboost_installed = False
    try:
        from xgboost import XGBClassifier

        candidates["XGBoost"] = XGBClassifier(
            n_estimators=250,
            max_depth=6,
            learning_rate=0.08,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=scale_pos_weight,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        )
        xgboost_installed = True
    except ImportError:
        xgboost_installed = False

    return candidates, xgboost_installed


def train_and_evaluate(
    data_path: Path = DEFAULT_DATA_PATH,
    artifacts_dir: Path = ARTIFACTS_DIR,
) -> dict[str, Any]:
    """Run full ML training, model comparison, calibration, and artifact persistence."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    X, y, load_stats = load_and_clean_dataset(data_path)

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y,
    )

    neg_train = int((y_train == 0).sum())
    pos_train = int((y_train == 1).sum())
    scale_pos_weight = neg_train / max(pos_train, 1)

    candidates, xgboost_installed = build_candidate_models(scale_pos_weight)
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)

    comparison_results: dict[str, dict[str, Any]] = {}
    fitted_pipelines: dict[str, Pipeline] = {}

    for model_name, classifier in candidates.items():
        pipeline = Pipeline(
            steps=[
                ("features", FeatureEngineer()),
                ("preprocessor", build_preprocessor()),
                ("classifier", classifier),
            ]
        )

        # Tune threshold on out-of-fold training predictions (no test set leakage)
        oof_probs = cross_val_predict(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            method="predict_proba",
            n_jobs=1,
        )[:, 1]
        opt_threshold = find_optimal_f1_threshold(y_train.to_numpy(), oof_probs)

        pipeline.fit(X_train, y_train)
        test_probs = pipeline.predict_proba(X_test)[:, 1]

        metrics = evaluate_predictions(y_test.to_numpy(), test_probs, opt_threshold)
        metrics["feature_importances"] = extract_feature_importances(pipeline, top_n=15)
        comparison_results[model_name] = metrics
        fitted_pipelines[model_name] = pipeline

    # Select best model by ROC-AUC, tie-broken by PR-AUC
    best_model_name = max(
        comparison_results.keys(),
        key=lambda name: (comparison_results[name]["roc_auc"], comparison_results[name]["pr_auc"]),
    )
    best_raw_pipeline = fitted_pipelines[best_model_name]

    # Calibrate probabilities on training folds so predicted probabilities reflect true no-show risk
    calibrated_model = CalibratedClassifierCV(
        estimator=Pipeline(
            steps=[
                ("features", FeatureEngineer()),
                ("preprocessor", build_preprocessor()),
                ("classifier", candidates[best_model_name]),
            ]
        ),
        method="sigmoid",
        cv=3,
    )
    calibrated_model.fit(X_train, y_train)

    calibrated_oof_probs = cross_val_predict(
        calibrated_model,
        X_train,
        y_train,
        cv=3,
        method="predict_proba",
        n_jobs=1,
    )[:, 1]
    calibrated_opt_threshold = find_optimal_f1_threshold(y_train.to_numpy(), calibrated_oof_probs)
    calibrated_test_probs = calibrated_model.predict_proba(X_test)[:, 1]
    calibrated_test_metrics = evaluate_predictions(
        y_test.to_numpy(),
        calibrated_test_probs,
        calibrated_opt_threshold,
    )
    calibrated_test_metrics["feature_importances"] = comparison_results[best_model_name][
        "feature_importances"
    ]

    # Save calibrated pipeline as production inference artifact (compressed for clean repo size)
    model_path = artifacts_dir / "best_model.joblib"
    joblib.dump(calibrated_model, model_path, compress=3)

    # Risk tier thresholds grounded in dataset baseline (~20.2% no-show rate)
    risk_thresholds = {
        "low_max": 0.20,
        "medium_max": 0.35,
        "optimal_classification_threshold": calibrated_test_metrics["optimal_threshold"],
    }

    # Clean neighbourhood list for UI dropdowns
    neighbourhoods = sorted(
        X["Neighbourhood"].dropna().astype(str).str.strip().str.upper().unique().tolist()
    )

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(data_path.relative_to(PROJECT_ROOT)),
        "dataset_stats": load_stats.to_dict(),
        "split": {
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "test_positive_rate": round(float(y_test.mean()), 6),
        },
        "imbalance_handling": {
            "strategy": "class_weight balancing + stratified CV threshold tuning + sigmoid probability calibration",
            "train_positive_count": pos_train,
            "train_negative_count": neg_train,
            "imbalance_ratio": round(scale_pos_weight, 4),
        },
        "xgboost_installed": xgboost_installed,
        "models_compared": comparison_results,
        "selected_model": best_model_name,
        "selection_criterion": "Highest held-out ROC-AUC (tie-broken by PR-AUC)",
        "calibrated_production_metrics": calibrated_test_metrics,
        "risk_thresholds": risk_thresholds,
    }

    report_json_path = artifacts_dir / "evaluation_report.json"
    report_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    metadata = {
        "selected_model": best_model_name,
        "neighbourhoods": neighbourhoods,
        "genders": ["F", "M"],
        "risk_thresholds": risk_thresholds,
        "baseline_noshow_rate": round(load_stats.positive_rate, 4),
        "default_consultation_fee": 150.0,
    }
    (artifacts_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    md_report = render_markdown_report(report)
    (artifacts_dir / "evaluation_report.md").write_text(md_report, encoding="utf-8")

    # Keep reference to raw pipeline unused-lint clean
    _ = best_raw_pipeline
    return report


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format a readable Markdown evaluation report."""
    stats = report["dataset_stats"]
    lines = [
        "# Model Training & Evaluation Report",
        "",
        f"- **Generated (UTC)**: `{report['generated_at_utc']}`",
        f"- **Dataset**: `{report['dataset_path']}`",
        f"- **Selected Production Model**: **{report['selected_model']}** (with 3-fold sigmoid probability calibration)",
        f"- **Selection Criterion**: {report['selection_criterion']}",
        f"- **XGBoost Available**: `{'Yes' if report['xgboost_installed'] else 'No (skipped cleanly)'}`",
        "",
        "## Dataset Cleaning Summary",
        "",
        f"- Raw records: **{stats['raw_rows']:,}**",
        f"- Duplicates removed: **{stats['duplicates_removed']:,}**",
        f"- Invalid target removed: **{stats['missing_or_invalid_target_removed']:,}**",
        f"- Invalid dates removed: **{stats['invalid_dates_removed']:,}**",
        f"- Negative lead-time records removed (`ScheduledDay > AppointmentDay`): **{stats['negative_lead_days_removed']:,}**",
        f"- Invalid age records removed (`Age < 0` or `Age > 115`): **{stats['invalid_age_removed']:,}**",
        f"- Clean dataset rows: **{stats['clean_rows']:,}** (No-show rate: **{stats['positive_rate'] * 100:.2f}%**)",
        "",
        "## Model Comparison (Held-Out 20% Stratified Test Set)",
        "",
        "| Model | ROC-AUC | PR-AUC | F1 (Opt. Thresh) | Precision | Recall | Accuracy | Brier Score |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for name, m in report["models_compared"].items():
        marker = " *(Selected)*" if name == report["selected_model"] else ""
        lines.append(
            f"| {name}{marker} | {m['roc_auc']:.4f} | {m['pr_auc']:.4f} | "
            f"{m['f1_score']:.4f} | {m['precision']:.4f} | {m['recall']:.4f} | "
            f"{m['accuracy']:.4f} | {m['brier_score']:.4f} |"
        )

    cal = report["calibrated_production_metrics"]
    cm = cal["confusion_matrix"]
    lines.extend(
        [
            "",
            "## Calibrated Production Model Metrics",
            "",
            f"- **ROC-AUC**: `{cal['roc_auc']:.4f}`",
            f"- **PR-AUC**: `{cal['pr_auc']:.4f}`",
            f"- **F1-Score (at threshold {cal['optimal_threshold']:.4f})**: `{cal['f1_score']:.4f}`",
            f"- **Precision / Recall**: `{cal['precision']:.4f}` / `{cal['recall']:.4f}`",
            f"- **Brier Score**: `{cal['brier_score']:.4f}` (Mean predicted risk: `{cal['mean_predicted_probability']:.4f}` vs actual `{report['split']['test_positive_rate']:.4f}`)",
            f"- **Confusion Matrix**: TN=`{cm['tn']}`, FP=`{cm['fp']}`, FN=`{cm['fn']}`, TP=`{cm['tp']}`",
            "",
            "## Top Predictive Features",
            "",
            "| Feature | Relative Importance |",
            "|---|---:|",
        ]
    )
    for item in cal.get("feature_importances", [])[:10]:
        lines.append(f"| `{item['feature']}` | {item['importance']:.4f} |")

    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    summary = train_and_evaluate()
    print(f"Selected model: {summary['selected_model']}")
    print(f"XGBoost installed: {summary['xgboost_installed']}")
    for name, metrics in summary["models_compared"].items():
        print(
            f"  {name}: ROC-AUC={metrics['roc_auc']:.4f}, "
            f"PR-AUC={metrics['pr_auc']:.4f}, F1={metrics['f1_score']:.4f}, "
            f"Brier={metrics['brier_score']:.4f}"
        )
    cal = summary["calibrated_production_metrics"]
    print(
        f"Calibrated {summary['selected_model']}: ROC-AUC={cal['roc_auc']:.4f}, "
        f"PR-AUC={cal['pr_auc']:.4f}, Brier={cal['brier_score']:.4f}, "
        f"MeanProb={cal['mean_predicted_probability']:.4f}"
    )
