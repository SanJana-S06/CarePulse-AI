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
    patient_name: 'OPD Walk-in Simulation',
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
        `Saved ${created.patient_code} (${created.risk_category} risk · $${created.revenue_at_risk} at risk).`
      );
      await onBooked?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const shapFactors = prediction?.shap_factors || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Real-Time Risk &amp; SHAP Explainability</h1>
          <div className="page-meta">Live FastAPI inference + exact per-patient TreeSHAP drivers</div>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {bookingMsg && <div className="alert alert-success">{bookingMsg}</div>}

      <div className="split-grid">
        <form className="card" onSubmit={runPrediction}>
          <div className="card-head">
            <h3 className="card-title">Patient &amp; Visit Profile</h3>
          </div>

          <div className="form-grid">
            <div className="form-field">
              <label>Patient Name</label>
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
                <option value="UNSEEN">Other / Unseen</option>
              </select>
            </div>
            <div className="form-field">
              <label>Age</label>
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
              <label>Neighbourhood</label>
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
              <label>Department</label>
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

          <div className="checkbox-row">
            {[
              ['scholarship', 'Scholarship'],
              ['hypertension', 'Hypertension'],
              ['diabetes', 'Diabetes'],
              ['alcoholism', 'Alcoholism'],
              ['sms_received', 'SMS Sent'],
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

          <div className="actions-row" style={{ marginTop: 16 }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              <Sparkles size={14} />
              {loading ? 'Scoring...' : 'Predict & Explain'}
            </button>
            <button type="button" className="btn" disabled={loading} onClick={bookPredicted}>
              <CalendarPlus size={14} />
              Save to SQLite
            </button>
          </div>
        </form>

        <div className="card">
          <div className="card-head">
            <h3 className="card-title">Score &amp; SHAP Feature Drivers</h3>
            {prediction && <span className="card-tag">{prediction.model_name}</span>}
          </div>

          {!prediction ? (
            <div style={{ padding: '44px 16px', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
              <Activity size={32} style={{ marginBottom: 8, opacity: 0.45 }} />
              <div>Run a prediction to view calibrated probability, revenue exposure, and TreeSHAP drivers.</div>
            </div>
          ) : (
            <div>
              <PlotlyChart
                style={{ height: 195 }}
                data={[
                  {
                    type: 'indicator',
                    mode: 'gauge+number',
                    value: Number((prediction.no_show_probability * 100).toFixed(1)),
                    number: { suffix: '%', font: { size: 30 } },
                    title: { text: 'Calibrated No-Show Risk', font: { size: 13 } },
                    gauge: {
                      axis: { range: [0, 100] },
                      bar: {
                        color:
                          prediction.risk_category === 'High'
                            ? '#e11d48'
                            : prediction.risk_category === 'Medium'
                              ? '#d97706'
                              : '#059669',
                      },
                      steps: [
                        { range: [0, 20], color: '#ecfdf5' },
                        { range: [20, 35], color: '#fffbeb' },
                        { range: [35, 100], color: '#fff1f2' },
                      ],
                    },
                  },
                ]}
                layout={{ margin: { t: 28, r: 20, b: 6, l: 20 } }}
              />

              <div className="kpi-grid" style={{ gridTemplateColumns: '1fr 1fr', marginBottom: 12 }}>
                <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                  <div style={{ fontSize: 11.5, color: '#64748b' }}>Risk Tier</div>
                  <div style={{ marginTop: 4 }}>
                    <span className={`risk-badge risk-${prediction.risk_category}`}>
                      {prediction.risk_category} Risk
                    </span>
                  </div>
                </div>
                <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                  <div style={{ fontSize: 11.5, color: '#64748b' }}>Revenue at Risk</div>
                  <div className="tabular" style={{ fontSize: 20, fontWeight: 700, color: '#e11d48' }}>
                    ${Number(prediction.revenue_at_risk).toFixed(2)}
                  </div>
                </div>
              </div>

              {shapFactors.length > 0 && (
                <div>
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#334155', marginBottom: 4 }}>
                    SHAP Feature Contributions (Log-Odds)
                  </div>
                  <PlotlyChart
                    style={{ height: 220 }}
                    data={[
                      {
                        y: [...shapFactors].reverse().map((f) =>
                          f.display_value ? `${f.feature} (${f.display_value})` : f.feature
                        ),
                        x: [...shapFactors].reverse().map((f) => f.shap_value),
                        type: 'bar',
                        orientation: 'h',
                        marker: {
                          color: [...shapFactors]
                            .reverse()
                            .map((f) => (f.shap_value >= 0 ? '#e11d48' : '#0d9488')),
                        },
                      },
                    ]}
                    layout={{
                      xaxis: { title: 'SHAP Impact (+ Increases Risk / - Reduces Risk)', zeroline: true },
                      margin: { t: 8, r: 14, b: 38, l: 195 },
                    }}
                  />
                </div>
              )}

              <div className="alert alert-info" style={{ marginTop: 10, marginBottom: 0 }}>
                <span>{prediction.recommended_action}</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
