# Model Training, Tuning & Evaluation Report

- **Generated (UTC)**: `2026-12-01T17:19:21.193660+00:00`
- **Dataset**: `data\hospital_records.csv` (`110,521` clean rows; `20.19%` no-show rate)
- **Selected Production Model**: **Tuned XGBoost** (`isotonic` calibrated)
- **Selection Criterion**: Highest 3-fold Stratified CV PR-AUC on training data (zero test leakage)

## Stratified CV Hyperparameter Tuning (Training Set Only)

- **Baseline XGBoost CV PR-AUC**: `0.3854`
- **Tuned XGBoost CV PR-AUC**: `0.3926` (`delta +0.0072`)
- **Promoted Over Baseline**: `Yes`
- **Best Parameters**: `{"subsample": 0.75, "reg_lambda": 0.5, "reg_alpha": 0.5, "n_estimators": 450, "min_child_weight": 1, "max_depth": 7, "learning_rate": 0.05, "gamma": 0.2, "colsample_bytree": 0.8}`

## Model Comparison (Untouched 20% Stratified Test Set)

| Model | CV PR-AUC | Test ROC-AUC | Test PR-AUC | F1 (Opt) | Precision | Recall | FPR | Brier Score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | 0.3585 | 0.7238 | 0.3505 | 0.4408 | 0.3173 | 0.7222 | 0.3932 | 0.2160 |
| Random Forest | 0.3752 | 0.7352 | 0.3697 | 0.4522 | 0.3210 | 0.7645 | 0.4090 | 0.2074 |
| Baseline XGBoost | 0.3854 | 0.7440 | 0.3845 | 0.4554 | 0.3211 | 0.7827 | 0.4187 | 0.2044 |
| Tuned XGBoost *(Selected)* | 0.3926 | 0.7464 | 0.3970 | 0.4533 | 0.3181 | 0.7883 | 0.4274 | 0.1992 |

## Calibrated Production Model Metrics

- **ROC-AUC**: `0.7469` | **PR-AUC**: `0.3992`
- **Brier Score**: `0.1411` (Uncalibrated `0.1992`) | **ECE**: `0.0062`
- **Confusion Matrix (@ 0.2256)**: TN=`10676`, FP=`6966`, FN=`1073`, TP=`3390`

## Multi-Threshold Performance Comparison

| Threshold | Precision | Recall | F1-Score | False Positive Rate | Flagged % |
|---:|---:|---:|---:|---:|---:|
| 0.1000 | 0.2783 | 0.9476 | 0.4302 | 0.6218 | 68.8% |
| 0.1500 | 0.2881 | 0.9258 | 0.4395 | 0.5787 | 64.9% |
| 0.2000 | 0.3045 | 0.8575 | 0.4494 | 0.4954 | 56.9% |
| 0.2256 *(CV-Opt F1)* | 0.3273 | 0.7596 | 0.4575 | 0.3949 | 46.9% |
| 0.2500 | 0.3475 | 0.6498 | 0.4528 | 0.3086 | 37.8% |
| 0.3000 | 0.3867 | 0.4705 | 0.4245 | 0.1888 | 24.6% |
| 0.3500 | 0.4292 | 0.3023 | 0.3547 | 0.1017 | 14.2% |
| 0.4000 | 0.4876 | 0.1801 | 0.2631 | 0.0479 | 7.5% |
| 0.4500 | 0.5355 | 0.0979 | 0.1656 | 0.0215 | 3.7% |
| 0.5000 | 0.5811 | 0.0482 | 0.0890 | 0.0088 | 1.7% |

## Global SHAP Explainability Summary

| Feature Group | Mean |SHAP| | Share % | High-Risk Mean SHAP | Low-Risk Mean SHAP |
|---|---:|---:|---:|---:|
| Lead Time (Days & Same-Day) | 0.9377 | 53.5% | +0.4577 | -1.2159 |
| Patient Age & Group | 0.2841 | 16.2% | +0.0055 | -0.2114 |
| Neighbourhood | 0.1808 | 10.3% | -0.0145 | -0.1268 |
| Scheduled Hour of Day | 0.0859 | 4.9% | -0.0140 | -0.0652 |
| SMS Reminder Sent | 0.0841 | 4.8% | -0.0027 | +0.0336 |
| Day of Week (Book / Visit) | 0.0684 | 3.9% | -0.0254 | -0.0532 |
| Gender | 0.0399 | 2.3% | -0.0087 | -0.0158 |
| Chronic Conditions | 0.0383 | 2.2% | -0.0090 | -0.0235 |
| Scholarship (Welfare Aid) | 0.0326 | 1.9% | +0.0031 | -0.0052 |
