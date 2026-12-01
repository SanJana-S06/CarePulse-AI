# Model Training & Evaluation Report

- **Generated (UTC)**: `2026-12-01T14:35:13.905040+00:00`
- **Dataset**: `data\hospital_records.csv`
- **Selected Production Model**: **Random Forest** (with 3-fold sigmoid probability calibration)
- **Selection Criterion**: Highest held-out ROC-AUC (tie-broken by PR-AUC)
- **XGBoost Available**: `No (skipped cleanly)`

## Dataset Cleaning Summary

- Raw records: **110,527**
- Duplicates removed: **0**
- Invalid target removed: **0**
- Invalid dates removed: **0**
- Negative lead-time records removed (`ScheduledDay > AppointmentDay`): **5**
- Invalid age records removed (`Age < 0` or `Age > 115`): **1**
- Clean dataset rows: **110,521** (No-show rate: **20.19%**)

## Model Comparison (Held-Out 20% Stratified Test Set)

| Model | ROC-AUC | PR-AUC | F1 (Opt. Thresh) | Precision | Recall | Accuracy | Brier Score |
|---|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | 0.7238 | 0.3505 | 0.4408 | 0.3173 | 0.7222 | 0.6301 | 0.2160 |
| Random Forest *(Selected)* | 0.7352 | 0.3697 | 0.4522 | 0.3210 | 0.7645 | 0.6260 | 0.2074 |

## Calibrated Production Model Metrics

- **ROC-AUC**: `0.7330`
- **PR-AUC**: `0.3666`
- **F1-Score (at threshold 0.2374)**: `0.4468`
- **Precision / Recall**: `0.3262` / `0.7089`
- **Brier Score**: `0.1437` (Mean predicted risk: `0.2031` vs actual `0.2019`)
- **Confusion Matrix**: TN=`11107`, FP=`6535`, FN=`1299`, TP=`3164`

## Top Predictive Features

| Feature | Relative Importance |
|---|---:|
| `lead_days_log` | 0.2802 |
| `lead_days` | 0.2521 |
| `is_same_day` | 0.1742 |
| `Age` | 0.0577 |
| `scheduled_hour` | 0.0301 |
| `SMS_received` | 0.0285 |
| `scheduled_dayofweek` | 0.0153 |
| `appointment_dayofweek` | 0.0145 |
| `age_group_young_adult` | 0.0111 |
| `age_group_middle_aged` | 0.0097 |
