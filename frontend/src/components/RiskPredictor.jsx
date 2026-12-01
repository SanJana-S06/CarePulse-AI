import React, { useState } from 'react';
import { Activity, CalendarPlus, Sparkles } from 'lucide-react';
import PlotlyChart from './PlotlyChart';
import { api } from '../api';

const futureDate = (days) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

export default function RiskPredictor({ metadata, onBooked }) {
  const [form, setForm] = useState({
    patient_name: 'Walk-in Simulation',
    gender: 'F',
    age: 29,
    neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
    department: metadata?.departments?.[0] || 'General Medicine',
    scheduled_day: new Date().toISOString().slice(0, 16),
    appointment_day: futureDate(10),
    scholarship: 0,
    hypertension: 0,
    diabetes: 0,
    alcoholism: 0,
    handicap: 0,
    sms_received: 0,
    consultation_fee: 175,
  });

  const [prediction, setPrediction] = useState(null);
  const [loading, setLoading] = useState(false);
  const [bookingMsg, setBookingMsg] = useState(null);
  const [error, setError] = useState(null);

  const runPrediction = async (e) => {
    e?.preventDefault();
    setLoading(true);
    setError(null);
    setBookingMsg(null);
    try {
      const res = await api.predictNoShow({
        gender: form.gender,
        age: form.age === '' ? null : Number(form.age),
        neighbourhood: form.neighbourhood,
        scheduled_day: form.scheduled_day ? `${form.scheduled_day}:00Z` : null,
        appointment_day: form.appointment_day,
        scholarship: Number(form.scholarship),
        hypertension: Number(form.hypertension),
        diabetes: Number(form.diabetes),
        alcoholism: Number(form.alcoholism),
        handicap: Number(form.handicap),
        sms_received: Number(form.sms_received),
        consultation_fee: Number(form.consultation_fee),
      });
      setPrediction(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const bookPredicted = async () => {
    setLoading(true);
    setError(null);
    try {
      const created = await api.createAppointment({
        patient_name: form.patient_name || 'Simulated Patient',
        gender: form.gender,
        age: form.age === '' ? 37 : Number(form.age),
        neighbourhood: form.neighbourhood || 'UNKNOWN',
        department: form.department,
        scheduled_day: form.scheduled_day ? `${form.scheduled_day}:00Z` : undefined,
        appointment_day: form.appointment_day,
        scholarship: Number(form.scholarship),
        hypertension: Number(form.hypertension),
        diabetes: Number(form.diabetes),
        alcoholism: Number(form.alcoholism),
        handicap: Number(form.handicap),
        sms_received: Number(form.sms_received),
        consultation_fee: Number(form.consultation_fee),
        auto_remind: true,
      });
      setBookingMsg(
        `Saved appointment ${created.patient_code} to SQLite (${created.risk_category} risk, $${created.revenue_at_risk} at risk).`
      );
      await onBooked?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Real-Time ML No-Show &amp; Revenue-at-Risk Predictor</h1>
          <p className="page-subtitle">
            Connects directly to FastAPI <code>POST /api/predict</code> using the saved calibrated scikit-learn pipeline. Supports unseen neighbourhoods.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {bookingMsg && <div className="alert alert-success">{bookingMsg}</div>}

      <div className="split-grid">
        <form className="card" onSubmit={runPrediction}>
          <h3 className="card-title">Patient &amp; Visit Parameters</h3>
          <p className="card-desc">Adjust lead time, demographics, SMS status, or unseen neighbourhood to evaluate real-time risk.</p>

          <div className="form-grid">
            <div className="form-field">
              <label>Patient Label (if booking)</label>
              <input
                className="input"
                value={form.patient_name}
                onChange={(e) => setForm({ ...form, patient_name: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Gender</label>
              <select
                className="select"
                value={form.gender}
                onChange={(e) => setForm({ ...form, gender: e.target.value })}
              >
                <option value="F">Female (F)</option>
                <option value="M">Male (M)</option>
                <option value="UNSEEN">Unseen / Other</option>
              </select>
            </div>
            <div className="form-field">
              <label>Age (0–115)</label>
              <input
                type="number"
                min={0}
                max={115}
                className="input"
                value={form.age}
                onChange={(e) => setForm({ ...form, age: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Neighbourhood (or type unseen)</label>
              <input
                list="pred-neigh"
                className="input"
                value={form.neighbourhood}
                onChange={(e) => setForm({ ...form, neighbourhood: e.target.value })}
              />
              <datalist id="pred-neigh">
                {(metadata?.neighbourhoods || []).map((n) => (
                  <option key={n} value={n} />
                ))}
              </datalist>
            </div>
            <div className="form-field">
              <label>Scheduled Date/Time</label>
              <input
                type="datetime-local"
                className="input"
                value={form.scheduled_day}
                onChange={(e) => setForm({ ...form, scheduled_day: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Appointment Date</label>
              <input
                type="date"
                required
                className="input"
                value={form.appointment_day}
                onChange={(e) => setForm({ ...form, appointment_day: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Consultation Fee ($)</label>
              <input
                type="number"
                min={10}
                step="5"
                className="input"
                value={form.consultation_fee}
                onChange={(e) => setForm({ ...form, consultation_fee: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Department (if booking)</label>
              <select
                className="select"
                value={form.department}
                onChange={(e) => setForm({ ...form, department: e.target.value })}
              >
                {(metadata?.departments || ['General Medicine']).map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="checkbox-row" style={{ marginTop: 14 }}>
            {[
              ['scholarship', 'Scholarship'],
              ['hypertension', 'Hypertension'],
              ['diabetes', 'Diabetes'],
              ['alcoholism', 'Alcoholism'],
              ['sms_received', 'SMS Reminder Sent'],
            ].map(([k, label]) => (
              <label key={k} className="checkbox-label">
                <input
                  type="checkbox"
                  checked={Boolean(form[k])}
                  onChange={(e) => setForm({ ...form, [k]: e.target.checked ? 1 : 0 })}
                />
                {label}
              </label>
            ))}
          </div>

          <div className="actions-row" style={{ marginTop: 18 }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              <Sparkles size={15} />
              {loading ? 'Running Model...' : 'Run Live Prediction'}
            </button>
            <button
              type="button"
              className="btn"
              disabled={loading}
              onClick={bookPredicted}
            >
              <CalendarPlus size={15} />
              Book Appointment into SQLite
            </button>
          </div>
        </form>

        <div className="card">
          <h3 className="card-title">Prediction Output &amp; Financial Exposure</h3>
          <p className="card-desc">Live inference output from {prediction?.model_name || 'trained model'}</p>

          {!prediction ? (
            <div style={{ padding: '48px 16px', textAlign: 'center', color: '#64748b' }}>
              <Activity size={36} style={{ marginBottom: 8, opacity: 0.5 }} />
              <div>Click <strong>Run Live Prediction</strong> to compute real-time no-show probability and revenue-at-risk.</div>
            </div>
          ) : (
            <div>
              <PlotlyChart
                style={{ height: 220 }}
                data={[
                  {
                    type: 'indicator',
                    mode: 'gauge+number',
                    value: Number((prediction.no_show_probability * 100).toFixed(1)),
                    number: { suffix: '%', font: { size: 32 } },
                    title: { text: 'No-Show Probability', font: { size: 14 } },
                    gauge: {
                      axis: { range: [0, 100] },
                      bar: {
                        color:
                          prediction.risk_category === 'High'
                            ? '#dc2626'
                            : prediction.risk_category === 'Medium'
                              ? '#d97706'
                              : '#059669',
                      },
                      steps: [
                        { range: [0, 20], color: '#ecfdf5' },
                        { range: [20, 35], color: '#fffbeb' },
                        { range: [35, 100], color: '#fef2f2' },
                      ],
                    },
                  },
                ]}
                layout={{ margin: { t: 32, r: 24, b: 10, l: 24 } }}
              />

              <div className="kpi-grid" style={{ gridTemplateColumns: '1fr 1fr', marginTop: 8 }}>
                <div style={{ background: '#f8fafc', padding: 12, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#64748b' }}>Risk Category</div>
                  <div style={{ marginTop: 6 }}>
                    <span className={`risk-badge risk-${prediction.risk_category}`} style={{ fontSize: 14 }}>
                      {prediction.risk_category} Risk
                    </span>
                  </div>
                </div>
                <div style={{ background: '#f8fafc', padding: 12, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#64748b' }}>Revenue at Risk</div>
                  <div style={{ fontSize: 22, fontWeight: 700, color: '#dc2626', marginTop: 2 }}>
                    ${Number(prediction.revenue_at_risk).toFixed(2)}
                  </div>
                </div>
              </div>

              <div className="alert alert-info" style={{ marginTop: 12 }}>
                <div>
                  <strong>Recommended Action:</strong> {prediction.recommended_action}
                </div>
              </div>

              <div style={{ fontSize: 12.5, color: '#475569' }}>
                <strong>Engineered Signals:</strong> Lead Time ={' '}
                <strong>{prediction.feature_signals.lead_days} day(s)</strong> · Same-Day ={' '}
                <strong>{prediction.feature_signals.is_same_day ? 'Yes' : 'No'}</strong> · Chronic
                Conditions = <strong>{prediction.feature_signals.chronic_condition_count}</strong> ·
                Neighbourhood = <strong>{prediction.feature_signals.neighbourhood}</strong>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
