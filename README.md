# AI-Powered Hospital Revenue Optimization & Patient Engagement Platform

A full-stack **B.E. Machine Learning** mini project built with **React**, **FastAPI**, **Python**, **Scikit-learn**, **Pandas**, **SQLite**, and **Plotly**. It predicts patient appointment no-shows using real hospital records (`data/hospital_records.csv`), quantifies revenue-at-risk per visit and department, provides full appointment CRUD management, and delivers an interactive Patient Portal with functional in-app reminders.

## Architecture Overview

- **`ml/`**: Dataset validation, zero-leakage feature engineering (`FeatureEngineer`), class-imbalance handling (`class_weight` + stratified CV threshold tuning + 3-fold sigmoid probability calibration), model comparison (`Logistic Regression`, `Random Forest`, and `XGBoost`), and evaluation report generation.
- **`backend/`**: FastAPI REST API, SQLite persistence (`appointments`, `reminders`, `doctors`, `waitlist`, `scheduling_alerts`), real-time ML inference (`NoShowPredictor`), Indian OPD Smart Scheduling & MILP optimizer (`scipy.optimize.milp`), and dynamic KPI/analytics aggregation.
- **`frontend/`**: Vite + React + Plotly single-page application featuring a **Hospital Admin Dashboard** (Overview & Revenue with Controlled Overbooking notifications, Smart OPD Scheduling, Appointments CRUD, Live Risk Predictor, Model Performance, Reminders Center) and a **Patient Portal** (visit management, rescheduling, booking, and reminder confirmations).

## Dataset & ML Pipeline Details

- **Source File**: `data/hospital_records.csv` (110,527 raw medical appointment records; loader supports both plain CSV and zip-compressed CSV automatically).
- **Data Cleaning**: Removes 5 records with `ScheduledDay > AppointmentDay` and 1 record with `Age < 0` (`110,521` clean rows; `20.19%` no-show rate).
- **Zero Leakage**: Drops `PatientId` and `AppointmentID` before feature engineering and tunes classification thresholds strictly via 3-fold CV on the training split.
- **Unseen Input Handling**: `ColumnTransformer` uses median/mode imputation and `OneHotEncoder(handle_unknown="ignore")` so unseen neighbourhoods, genders, or missing fields never fail at inference time.
- **Model Artifacts**: Saved to `ml/artifacts/best_model.joblib`, `ml/artifacts/evaluation_report.json`, `ml/artifacts/evaluation_report.md`, and `ml/artifacts/metadata.json`.

## Local Setup & Run Instructions

### 1. Install Python Dependencies
```bash
pip install -r requirements.txt
```
*(Optional: `pip install xgboost` if you also want XGBoost included in the model comparison run.)*

### 2. Train & Evaluate the ML Model
```bash
python ml/train.py
```
This compares Logistic Regression, Random Forest, and XGBoost (if installed), generates `ml/artifacts/evaluation_report.md` and `ml/artifacts/evaluation_report.json`, and saves `ml/artifacts/best_model.joblib`.

### 3. Start the FastAPI Backend
```bash
uvicorn backend.main:app --reload --port 8000
```
On first startup, the backend initializes `backend/hospital_platform.db` (SQLite) and seeds 120 real records sampled from `data/hospital_records.csv` scored live through the trained ML model.

### 4. Start the React + Plotly Frontend
In a separate terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** in your browser.

### 5. Run Automated Tests
```bash
pytest -v
```
