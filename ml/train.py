"""Model training, stratified CV hyperparameter tuning (PR-AUC), calibration, threshold analysis, and SHAP reporting."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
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
from sklearn.model_selection import (
    RandomizedSearchCV,
    StratifiedKFold,
    cross_val_predict,
    train_test_split,
)
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.dataset import load_and_clean_dataset
from ml.explain import summarize_global_shap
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


def compute_threshold_metrics(
    y_true: np.ndarray, y_prob: np.ndarray, threshold: float
) -> dict[str, Any]:
    """Compute Precision, Recall, F1, Accuracy, and False Positive Rate at a given threshold."""
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    flagged_rate = float(np.mean(y_pred))
    return {
        "threshold": round(float(threshold), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "false_positive_rate": round(float(fpr), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "flagged_rate": round(flagged_rate, 4),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def compute_threshold_sweep(
    y_true: np.ndarray, y_prob: np.ndarray, optimal_threshold: float
) -> list[dict[str, Any]]:
    """Evaluate model across a standard grid of probability thresholds plus CV-optimal threshold."""
    grid = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
    thresholds = sorted({round(t, 4) for t in grid + [round(float(optimal_threshold), 4)]})
    rows = []
    for t in thresholds:
        entry = compute_threshold_metrics(y_true, y_prob, t)
        entry["is_cv_optimal"] = abs(t - round(float(optimal_threshold), 4)) < 1e-6
        rows.append(entry)
    return rows


def compute_reliability_diagram(
    y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10
) -> dict[str, Any]:
    """Compute quantile-binned calibration reliability curve and Expected Calibration Error (ECE)."""
    prob_true, prob_pred = calibration_curve(y_true, y_prob, n_bins=n_bins, strategy="quantile")
    # Compute exact bin counts using quantile bin edges
    quantiles = np.linspace(0.0, 1.0, n_bins + 1)
    edges = np.quantile(y_prob, quantiles)
    edges[0] = 0.0
    edges[-1] = 1.0 + 1e-9
    bin_counts = []
    ece = 0.0
    n_total = float(len(y_true)) or 1.0
    for i in range(len(prob_pred)):
        lo, hi = edges[i], edges[i + 1]
        if i == len(prob_pred) - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        cnt = int(np.sum(mask))
        bin_counts.append(cnt)
        ece += (cnt / n_total) * abs(float(prob_true[i]) - float(prob_pred[i]))

    return {
        "n_bins": len(prob_pred),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "ece": round(float(ece), 4),
        "bins": [
            {
                "mean_predicted_prob": round(float(mp), 4),
                "observed_noshow_rate": round(float(op), 4),
                "count": cnt,
            }
            for mp, op, cnt in zip(prob_pred, prob_true, bin_counts)
        ],
    }


def evaluate_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute comprehensive imbalanced-classification metrics."""
    tm = compute_threshold_metrics(y_true, y_prob, threshold)
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    prec_curve, rec_curve, _ = precision_recall_curve(y_true, y_prob)

    return {
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "f1_score": tm["f1_score"],
        "precision": tm["precision"],
        "recall": tm["recall"],
        "false_positive_rate": tm["false_positive_rate"],
        "accuracy": tm["accuracy"],
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "optimal_threshold": tm["threshold"],
        "mean_predicted_probability": round(float(np.mean(y_prob)), 4),
        "confusion_matrix": {
            "tn": tm["tn"],
            "fp": tm["fp"],
            "fn": tm["fn"],
            "tp": tm["tp"],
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
    """Construct baseline Logistic Regression, Random Forest, and XGBoost (if installed)."""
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

        candidates["Baseline XGBoost"] = XGBClassifier(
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


def tune_xgboost_with_cv(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    scale_pos_weight: float,
    cv: StratifiedKFold,
) -> tuple[Pipeline, dict[str, Any], float, list[dict[str, Any]]]:
    """
    Tune XGBoost strictly on the training split using Stratified CV optimizing PR-AUC
    (average_precision). Stateful preprocessing fits strictly inside each CV fold.
    """
    from xgboost import XGBClassifier

    # FeatureEngineer is stateless (row-wise date/feature parsing), so transforming X_train
    # once avoids redundant string-to-datetime parsing while keeping ColumnTransformer inside CV folds.
    X_train_fe = FeatureEngineer().transform(X_train)

    inner_pipe = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            (
                "classifier",
                XGBClassifier(
                    scale_pos_weight=scale_pos_weight,
                    eval_metric="aucpr",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    param_distributions = {
        "classifier__n_estimators": [250, 350, 450],
        "classifier__max_depth": [5, 6, 7, 8],
        "classifier__learning_rate": [0.03, 0.05, 0.07],
        "classifier__min_child_weight": [1, 3, 5, 10],
        "classifier__subsample": [0.75, 0.85, 0.95],
        "classifier__colsample_bytree": [0.65, 0.80, 0.90],
        "classifier__reg_alpha": [0.0, 0.1, 0.5],
        "classifier__reg_lambda": [0.5, 1.0, 2.5],
        "classifier__gamma": [0.0, 0.2, 0.5],
    }

    search = RandomizedSearchCV(
        estimator=inner_pipe,
        param_distributions=param_distributions,
        n_iter=12,
        scoring="average_precision",
        cv=cv,
        random_state=42,
        n_jobs=1,
        refit=False,
        verbose=0,
    )
    search.fit(X_train_fe, y_train)

    best_params = {
        k.replace("classifier__", ""): (float(v) if isinstance(v, np.floating) else int(v) if isinstance(v, np.integer) else v)
        for k, v in search.best_params_.items()
    }

    full_tuned_pipe = Pipeline(
        steps=[
            ("features", FeatureEngineer()),
            ("preprocessor", build_preprocessor()),
            (
                "classifier",
                XGBClassifier(
                    scale_pos_weight=scale_pos_weight,
                    eval_metric="aucpr",
                    random_state=42,
                    n_jobs=-1,
                    **best_params,
                ),
            ),
        ]
    )
    full_tuned_pipe.fit(X_train, y_train)

    # Record top 5 CV trials for transparency
    cv_res = search.cv_results_
    order = np.argsort(cv_res["mean_test_score"])[::-1][:5]
    top_trials = [
        {
            "rank": int(rank_i + 1),
            "cv_pr_auc": round(float(cv_res["mean_test_score"][idx]), 4),
            "cv_pr_auc_std": round(float(cv_res["std_test_score"][idx]), 4),
            "params": {
                k.replace("classifier__", ""): (
                    float(v) if isinstance(v, np.floating) else int(v) if isinstance(v, np.integer) else v
                )
                for k, v in cv_res["params"][idx].items()
            },
        }
        for rank_i, idx in enumerate(order)
    ]

    return full_tuned_pipe, best_params, float(search.best_score_), top_trials


def train_and_evaluate(
    data_path: Path = DEFAULT_DATA_PATH,
    artifacts_dir: Path = ARTIFACTS_DIR,
) -> dict[str, Any]:
    """Run full ML training, CV tuning, calibration comparison, threshold sweep, SHAP, and persistence."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    X, y, load_stats = load_and_clean_dataset(data_path)

    # Untouched 20% stratified held-out test set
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
    cv_validation_scores: dict[str, dict[str, float]] = {}
    oof_probs_by_model: dict[str, np.ndarray] = {}

    y_train_np = y_train.to_numpy()
    y_test_np = y_test.to_numpy()

    for model_name, classifier in candidates.items():
        pipeline = Pipeline(
            steps=[
                ("features", FeatureEngineer()),
                ("preprocessor", build_preprocessor()),
                ("classifier", classifier),
            ]
        )

        # Out-of-fold predictions strictly on X_train for validation & threshold tuning
        oof_probs = cross_val_predict(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            method="predict_proba",
            n_jobs=1,
        )[:, 1]
        cv_pr = float(average_precision_score(y_train_np, oof_probs))
        cv_roc = float(roc_auc_score(y_train_np, oof_probs))
        cv_brier = float(brier_score_loss(y_train_np, oof_probs))
        opt_threshold = find_optimal_f1_threshold(y_train_np, oof_probs)
        cv_validation_scores[model_name] = {
            "cv_pr_auc": round(cv_pr, 4),
            "cv_roc_auc": round(cv_roc, 4),
            "cv_brier": round(cv_brier, 4),
        }

        pipeline.fit(X_train, y_train)
        test_probs = pipeline.predict_proba(X_test)[:, 1]

        metrics = evaluate_predictions(y_test_np, test_probs, opt_threshold)
        metrics["cv_pr_auc"] = round(cv_pr, 4)
        metrics["cv_roc_auc"] = round(cv_roc, 4)
        metrics["feature_importances"] = extract_feature_importances(pipeline, top_n=15)
        comparison_results[model_name] = metrics
        fitted_pipelines[model_name] = pipeline
        oof_probs_by_model[model_name] = oof_probs

    tuning_summary: dict[str, Any] = {"performed": False}
    if xgboost_installed:
        tuned_pipe, tuned_params, tuned_cv_pr, top_trials = tune_xgboost_with_cv(
            X_train, y_train, scale_pos_weight, cv
        )
        tuned_oof_probs = cross_val_predict(
            clone(tuned_pipe),
            X_train,
            y_train,
            cv=cv,
            method="predict_proba",
            n_jobs=1,
        )[:, 1]
        tuned_cv_pr_exact = float(average_precision_score(y_train_np, tuned_oof_probs))
        tuned_cv_roc = float(roc_auc_score(y_train_np, tuned_oof_probs))
        tuned_cv_brier = float(brier_score_loss(y_train_np, tuned_oof_probs))
        tuned_opt_thresh = find_optimal_f1_threshold(y_train_np, tuned_oof_probs)

        cv_validation_scores["Tuned XGBoost"] = {
            "cv_pr_auc": round(tuned_cv_pr_exact, 4),
            "cv_roc_auc": round(tuned_cv_roc, 4),
            "cv_brier": round(tuned_cv_brier, 4),
        }

        tuned_test_probs = tuned_pipe.predict_proba(X_test)[:, 1]
        tuned_metrics = evaluate_predictions(y_test_np, tuned_test_probs, tuned_opt_thresh)
        tuned_metrics["cv_pr_auc"] = round(tuned_cv_pr_exact, 4)
        tuned_metrics["cv_roc_auc"] = round(tuned_cv_roc, 4)
        tuned_metrics["feature_importances"] = extract_feature_importances(tuned_pipe, top_n=15)
        comparison_results["Tuned XGBoost"] = tuned_metrics
        fitted_pipelines["Tuned XGBoost"] = tuned_pipe
        oof_probs_by_model["Tuned XGBoost"] = tuned_oof_probs

        baseline_cv_pr = cv_validation_scores["Baseline XGBoost"]["cv_pr_auc"]
        promoted = tuned_cv_pr_exact > baseline_cv_pr
        tuning_summary = {
            "performed": True,
            "cv_folds": 3,
            "n_iter": 12,
            "scoring": "average_precision (PR-AUC)",
            "baseline_cv_pr_auc": round(baseline_cv_pr, 4),
            "tuned_cv_pr_auc": round(tuned_cv_pr_exact, 4),
            "cv_pr_auc_delta": round(tuned_cv_pr_exact - baseline_cv_pr, 4),
            "promoted_over_baseline": promoted,
            "best_params": tuned_params,
            "top_trials": top_trials,
        }

    # Select best model strictly from validation CV PR-AUC (tie-broken by CV ROC-AUC)
    best_model_name = max(
        cv_validation_scores.keys(),
        key=lambda name: (
            cv_validation_scores[name]["cv_pr_auc"],
            cv_validation_scores[name]["cv_roc_auc"],
        ),
    )
    best_uncalibrated_pipeline = fitted_pipelines[best_model_name]

    # Compare sigmoid vs isotonic probability calibration strictly on training OOF probabilities
    best_oof_probs = oof_probs_by_model[best_model_name]
    from sklearn.isotonic import IsotonicRegression

    best_cal_method = "sigmoid"
    best_cal_brier = float("inf")
    cal_method_cv_results: dict[str, dict[str, float]] = {}
    calibrated_oof_by_method: dict[str, np.ndarray] = {}

    for cal_method in ("sigmoid", "isotonic"):
        oof_cal = np.zeros_like(best_oof_probs, dtype=float)
        for tr_idx, va_idx in cv.split(X_train, y_train):
            p_tr, y_tr = best_oof_probs[tr_idx], y_train_np[tr_idx]
            p_va = best_oof_probs[va_idx]
            if cal_method == "sigmoid":
                eps = 1e-6
                logit_tr = np.log(np.clip(p_tr, eps, 1 - eps) / (1 - np.clip(p_tr, eps, 1 - eps)))
                logit_va = np.log(np.clip(p_va, eps, 1 - eps) / (1 - np.clip(p_va, eps, 1 - eps)))
                lr_cal = LogisticRegression(C=1e6, max_iter=500)
                lr_cal.fit(logit_tr.reshape(-1, 1), y_tr)
                oof_cal[va_idx] = lr_cal.predict_proba(logit_va.reshape(-1, 1))[:, 1]
            else:
                iso_cal = IsotonicRegression(out_of_bounds="clip")
                iso_cal.fit(p_tr, y_tr)
                oof_cal[va_idx] = iso_cal.predict(p_va)

        cal_brier = float(brier_score_loss(y_train_np, oof_cal))
        cal_pr = float(average_precision_score(y_train_np, oof_cal))
        cal_method_cv_results[cal_method] = {
            "cv_brier": round(cal_brier, 4),
            "cv_pr_auc": round(cal_pr, 4),
        }
        calibrated_oof_by_method[cal_method] = oof_cal
        if cal_brier < best_cal_brier:
            best_cal_brier = cal_brier
            best_cal_method = cal_method

    calibrated_model = CalibratedClassifierCV(
        estimator=clone(best_uncalibrated_pipeline),
        method=best_cal_method,
        cv=3,
    )
    calibrated_model.fit(X_train, y_train)

    calibrated_oof_probs = calibrated_oof_by_method[best_cal_method]
    calibrated_opt_threshold = find_optimal_f1_threshold(y_train_np, calibrated_oof_probs)

    # Evaluate calibrated model on untouched held-out test set
    calibrated_test_probs = calibrated_model.predict_proba(X_test)[:, 1]
    uncalibrated_test_probs = best_uncalibrated_pipeline.predict_proba(X_test)[:, 1]

    calibrated_test_metrics = evaluate_predictions(
        y_test_np,
        calibrated_test_probs,
        calibrated_opt_threshold,
    )
    calibrated_test_metrics["feature_importances"] = comparison_results[best_model_name][
        "feature_importances"
    ]
    calibrated_test_metrics["calibration_method"] = best_cal_method

    # Threshold sweep & Calibration reliability diagram on held-out test set
    threshold_sweep = compute_threshold_sweep(
        y_test_np, calibrated_test_probs, calibrated_opt_threshold
    )
    calibration_diagram = {
        "uncalibrated": compute_reliability_diagram(y_test_np, uncalibrated_test_probs, n_bins=10),
        "calibrated": compute_reliability_diagram(y_test_np, calibrated_test_probs, n_bins=10),
        "cv_method_comparison": cal_method_cv_results,
        "selected_method": best_cal_method,
    }

    # Global SHAP explainability on a stratified 2,000-row sample of held-out X_test
    shap_summary: list[dict[str, Any]] = []
    if xgboost_installed and "XGBoost" in best_model_name:
        X_shap, _, _, _ = train_test_split(
            X_test,
            y_test,
            train_size=min(2000, len(X_test)),
            stratify=y_test,
            random_state=42,
        )
        shap_probs = calibrated_model.predict_proba(X_shap)[:, 1]
        shap_summary = summarize_global_shap(calibrated_model, X_shap, shap_probs)

    # Save calibrated production pipeline (compressed)
    model_path = artifacts_dir / "best_model.joblib"
    joblib.dump(calibrated_model, model_path, compress=3)

    risk_thresholds = {
        "low_max": 0.20,
        "medium_max": 0.35,
        "optimal_classification_threshold": calibrated_test_metrics["optimal_threshold"],
    }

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
            "strategy": f"class_weight / scale_pos_weight balancing + stratified CV threshold tuning + {best_cal_method} calibration",
            "train_positive_count": pos_train,
            "train_negative_count": neg_train,
            "imbalance_ratio": round(scale_pos_weight, 4),
        },
        "xgboost_installed": xgboost_installed,
        "tuning_summary": tuning_summary,
        "cv_validation_scores": cv_validation_scores,
        "models_compared": comparison_results,
        "selected_model": best_model_name,
        "selection_criterion": "Highest 3-fold Stratified CV PR-AUC on training data (zero test leakage)",
        "calibrated_production_metrics": calibrated_test_metrics,
        "threshold_sweep": threshold_sweep,
        "calibration_diagram": calibration_diagram,
        "shap_global_summary": shap_summary,
        "risk_thresholds": risk_thresholds,
    }

    (artifacts_dir / "evaluation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )

    metadata = {
        "selected_model": best_model_name,
        "neighbourhoods": neighbourhoods,
        "genders": ["F", "M"],
        "risk_thresholds": risk_thresholds,
        "baseline_noshow_rate": round(load_stats.positive_rate, 4),
        "default_consultation_fee": 150.0,
    }
    (artifacts_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    md_report = render_markdown_report(report)
    (artifacts_dir / "evaluation_report.md").write_text(md_report, encoding="utf-8")
    return report


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format a comprehensive Markdown evaluation, tuning, threshold, and SHAP report."""
    stats = report["dataset_stats"]
    cal = report["calibrated_production_metrics"]
    cm = cal["confusion_matrix"]
    tuning = report.get("tuning_summary", {})
    cal_diag = report.get("calibration_diagram", {})

    lines = [
        "# Model Training, Tuning & Evaluation Report",
        "",
        f"- **Generated (UTC)**: `{report['generated_at_utc']}`",
        f"- **Dataset**: `{report['dataset_path']}` (`{stats['clean_rows']:,}` clean rows; `{stats['positive_rate'] * 100:.2f}%` no-show rate)",
        f"- **Selected Production Model**: **{report['selected_model']}** (`{cal.get('calibration_method', 'sigmoid')}` calibrated)",
        f"- **Selection Criterion**: {report['selection_criterion']}",
        "",
    ]

    if tuning.get("performed"):
        lines.extend(
            [
                "## Stratified CV Hyperparameter Tuning (Training Set Only)",
                "",
                f"- **Baseline XGBoost CV PR-AUC**: `{tuning['baseline_cv_pr_auc']:.4f}`",
                f"- **Tuned XGBoost CV PR-AUC**: `{tuning['tuned_cv_pr_auc']:.4f}` (`delta {tuning['cv_pr_auc_delta']:+.4f}`)",
                f"- **Promoted Over Baseline**: `{'Yes' if tuning['promoted_over_baseline'] else 'No (baseline retained)'}`",
                f"- **Best Parameters**: `{json.dumps(tuning['best_params'])}`",
                "",
            ]
        )

    lines.extend(
        [
            "## Model Comparison (Untouched 20% Stratified Test Set)",
            "",
            "| Model | CV PR-AUC | Test ROC-AUC | Test PR-AUC | F1 (Opt) | Precision | Recall | FPR | Brier Score |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for name, m in report["models_compared"].items():
        marker = " *(Selected)*" if name == report["selected_model"] else ""
        lines.append(
            f"| {name}{marker} | {m.get('cv_pr_auc', 0):.4f} | {m['roc_auc']:.4f} | {m['pr_auc']:.4f} | "
            f"{m['f1_score']:.4f} | {m['precision']:.4f} | {m['recall']:.4f} | "
            f"{m['false_positive_rate']:.4f} | {m['brier_score']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Calibrated Production Model Metrics",
            "",
            f"- **ROC-AUC**: `{cal['roc_auc']:.4f}` | **PR-AUC**: `{cal['pr_auc']:.4f}`",
            f"- **Brier Score**: `{cal['brier_score']:.4f}` (Uncalibrated `{cal_diag.get('uncalibrated', {}).get('brier_score', 0):.4f}`) | **ECE**: `{cal_diag.get('calibrated', {}).get('ece', 0):.4f}`",
            f"- **Confusion Matrix (@ {cal['optimal_threshold']:.4f})**: TN=`{cm['tn']}`, FP=`{cm['fp']}`, FN=`{cm['fn']}`, TP=`{cm['tp']}`",
            "",
            "## Multi-Threshold Performance Comparison",
            "",
            "| Threshold | Precision | Recall | F1-Score | False Positive Rate | Flagged % |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for row in report.get("threshold_sweep", []):
        tag = " *(CV-Opt F1)*" if row.get("is_cv_optimal") else ""
        lines.append(
            f"| {row['threshold']:.4f}{tag} | {row['precision']:.4f} | {row['recall']:.4f} | "
            f"{row['f1_score']:.4f} | {row['false_positive_rate']:.4f} | {row['flagged_rate'] * 100:.1f}% |"
        )

    if report.get("shap_global_summary"):
        lines.extend(
            [
                "",
                "## Global SHAP Explainability Summary",
                "",
                "| Feature Group | Mean |SHAP| | Share % | High-Risk Mean SHAP | Low-Risk Mean SHAP |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for item in report["shap_global_summary"]:
            lines.append(
                f"| {item['feature']} | {item['mean_abs_shap']:.4f} | {item['relative_share_pct']:.1f}% | "
                f"{item['mean_shap_high_risk']:+.4f} | {item['mean_shap_low_risk']:+.4f} |"
            )

    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    summary = train_and_evaluate()
    print(f"Selected model: {summary['selected_model']}")
    if summary["tuning_summary"].get("performed"):
        t = summary["tuning_summary"]
        print(
            f"Tuning CV PR-AUC: baseline={t['baseline_cv_pr_auc']:.4f}, "
            f"tuned={t['tuned_cv_pr_auc']:.4f} (delta={t['cv_pr_auc_delta']:+.4f}), "
            f"promoted={t['promoted_over_baseline']}"
        )
    for name, metrics in summary["models_compared"].items():
        print(
            f"  {name}: CV_PR={metrics.get('cv_pr_auc', 0):.4f}, "
            f"Test_ROC={metrics['roc_auc']:.4f}, Test_PR={metrics['pr_auc']:.4f}, "
            f"F1={metrics['f1_score']:.4f}, Brier={metrics['brier_score']:.4f}"
        )
    cal = summary["calibrated_production_metrics"]
    cd = summary["calibration_diagram"]
    print(
        f"Calibrated ({cal.get('calibration_method')}): "
        f"ROC={cal['roc_auc']:.4f}, PR={cal['pr_auc']:.4f}, "
        f"Brier={cal['brier_score']:.4f} (uncal={cd['uncalibrated']['brier_score']:.4f}), "
        f"ECE={cd['calibrated']['ece']:.4f}"
    )
