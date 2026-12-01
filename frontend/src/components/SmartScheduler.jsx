import React, { useCallback, useEffect, useState } from 'react';
import {
  BellRing,
  CalendarCheck2,
  Cpu,
  Plus,
  Sparkles,
  Stethoscope,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { api } from '../api';

const todayISO = () => new Date().toISOString().slice(0, 10);
const plusDaysISO = (d) => {
  const dt = new Date();
  dt.setDate(dt.getDate() + d);
  return dt.toISOString().slice(0, 10);
};

export default function SmartScheduler({ metadata, doctors, waitlist, onRefresh }) {
  const [subTab, setSubTab] = useState('grid'); // grid | optimizer | finder | manage
  const [selectedDate, setSelectedDate] = useState(todayISO);
  const [deptFilter, setDeptFilter] = useState('All');
  const [slotGrid, setSlotGrid] = useState(null);
  const [loadingGrid, setLoadingGrid] = useState(false);

  const [milpResult, setMilpResult] = useState(null);
  const [runningMilp, setRunningMilp] = useState(false);

  const [finderForm, setFinderForm] = useState({
    patient_name: 'OPD Walk-in Patient',
    department: metadata?.departments?.[0] || 'General Medicine',
    target_date: plusDaysISO(1),
    gender: 'F',
    age: 38,
    neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
    consultation_fee: 150,
    hypertension: 0,
    diabetes: 0,
    sms_received: 1,
  });
  const [recommendations, setRecommendations] = useState(null);

  const [bookModal, setBookModal] = useState(null);
  const [bookPatient, setBookPatient] = useState({
    patient_name: '',
    gender: 'F',
    age: 34,
    neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
    hypertension: 0,
    diabetes: 0,
    sms_received: 1,
  });

  const [docForm, setDocForm] = useState({
    name: '',
    department: metadata?.departments?.[0] || 'General Medicine',
    morning_start: '09:00',
    morning_end: '13:30',
    evening_start: '16:00',
    evening_end: '20:00',
    slot_duration_min: 30,
    working_days: 'Mon,Tue,Wed,Thu,Fri,Sat',
    consultation_fee: 150,
    allow_overbooking: 1,
    max_overbook_per_day: 2,
  });

  const [wlForm, setWlForm] = useState({
    patient_name: '',
    department: metadata?.departments?.[0] || 'General Medicine',
    preferred_date: plusDaysISO(1),
    preferred_session: 'Any',
    urgency: 'Priority',
    gender: 'F',
    age: 42,
    neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
    consultation_fee: 165,
    hypertension: 0,
    diabetes: 0,
  });

  const [banner, setBanner] = useState(null);

  const loadSlotGrid = useCallback(async () => {
    setLoadingGrid(true);
    try {
      const res = await api.getSlotGrid(selectedDate, deptFilter);
      setSlotGrid(res);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    } finally {
      setLoadingGrid(false);
    }
  }, [selectedDate, deptFilter]);

  useEffect(() => {
    loadSlotGrid();
  }, [loadSlotGrid]);

  const handleRunMilp = async () => {
    setRunningMilp(true);
    setBanner(null);
    try {
      const res = await api.optimizeWaitlist(5);
      setMilpResult(res);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    } finally {
      setRunningMilp(false);
    }
  };

  const handleApplyMilp = async () => {
    if (!milpResult?.assignments?.length) return;
    setRunningMilp(true);
    setBanner(null);
    try {
      const payload = milpResult.assignments.map((a) => ({
        waitlist_id: a.waitlist_id,
        doctor_id: a.doctor_id,
        slot_date: a.slot_date,
        slot_time: a.slot_time,
      }));
      const res = await api.applyWaitlistOptimization(payload);
      setBanner({
        type: 'success',
        text: `Applied ${res.applied_count} optimized OPD appointment(s). Dashboard KPIs and controlled overbooking notifications updated.`,
      });
      setMilpResult(null);
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    } finally {
      setRunningMilp(false);
    }
  };

  const handleFindSlots = async (e) => {
    e.preventDefault();
    setBanner(null);
    try {
      const res = await api.recommendSlots({
        ...finderForm,
        age: Number(finderForm.age),
        consultation_fee: Number(finderForm.consultation_fee),
      });
      setRecommendations(res);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleBookRecommended = async (rec) => {
    try {
      const created = await api.bookSlot({
        doctor_id: rec.doctor_id,
        slot_date: rec.slot_date,
        slot_time: rec.slot_time,
        patient_name: finderForm.patient_name || 'OPD Patient',
        gender: finderForm.gender,
        age: Number(finderForm.age),
        neighbourhood: finderForm.neighbourhood,
        department: rec.department,
        hypertension: Number(finderForm.hypertension),
        diabetes: Number(finderForm.diabetes),
        sms_received: Number(finderForm.sms_received),
        consultation_fee: Number(finderForm.consultation_fee),
      });
      setBanner({
        type: 'success',
        text: `Booked ${created.patient_code} with ${rec.doctor_name} on ${rec.slot_date} at ${rec.slot_time}${
          created.is_overbooked ? ' (Controlled Overbooking Alert created!)' : ''
        }.`,
      });
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleBookFromGrid = async (e) => {
    e.preventDefault();
    if (!bookModal) return;
    try {
      const created = await api.bookSlot({
        doctor_id: bookModal.doctor.id,
        slot_date: selectedDate,
        slot_time: bookModal.slot.slot_time,
        patient_name: bookPatient.patient_name,
        gender: bookPatient.gender,
        age: Number(bookPatient.age),
        neighbourhood: bookPatient.neighbourhood,
        department: bookModal.doctor.department,
        hypertension: Number(bookPatient.hypertension),
        diabetes: Number(bookPatient.diabetes),
        sms_received: Number(bookPatient.sms_received),
        consultation_fee: Number(bookModal.doctor.consultation_fee),
      });
      setBookModal(null);
      setBookPatient({ ...bookPatient, patient_name: '' });
      setBanner({
        type: 'success',
        text: `Booked ${created.patient_name} into ${bookModal.doctor.name} · ${bookModal.slot.slot_time}${
          created.is_overbooked ? ' (Controlled Overbooking Notification generated)' : ''
        }.`,
      });
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleCreateDoctor = async (e) => {
    e.preventDefault();
    try {
      await api.createDoctor({
        ...docForm,
        slot_duration_min: Number(docForm.slot_duration_min),
        consultation_fee: Number(docForm.consultation_fee),
        allow_overbooking: Number(docForm.allow_overbooking),
        max_overbook_per_day: Number(docForm.max_overbook_per_day),
      });
      setDocForm({ ...docForm, name: '' });
      setBanner({ type: 'success', text: 'Added Indian OPD doctor schedule to SQLite.' });
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleToggleDoctorOverbook = async (doc) => {
    try {
      await api.updateDoctor(doc.id, { allow_overbooking: doc.allow_overbooking ? 0 : 1 });
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleDeleteDoctor = async (docId) => {
    if (!window.confirm('Remove this doctor schedule?')) return;
    try {
      await api.deleteDoctor(docId);
      await onRefresh();
      await loadSlotGrid();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleCreateWaitlist = async (e) => {
    e.preventDefault();
    try {
      await api.createWaitlist({
        ...wlForm,
        age: Number(wlForm.age),
        consultation_fee: Number(wlForm.consultation_fee),
      });
      setWlForm({ ...wlForm, patient_name: '' });
      setBanner({ type: 'success', text: 'Added patient to waitlist with ML risk score.' });
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleDeleteWaitlist = async (id) => {
    try {
      await api.deleteWaitlist(id);
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const slotColor = (status) => {
    if (status === 'Open') return { bg: '#ecfdf5', border: '#a7f3d0', text: '#065f46' };
    if (status === 'Overbook Eligible') return { bg: '#fffbeb', border: '#fcd34d', text: '#92400e' };
    if (status === 'Overbooked') return { bg: '#eff6ff', border: '#93c5fd', text: '#1e40af' };
    return { bg: '#f1f5f9', border: '#cbd5e1', text: '#475569' };
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Smart OPD Scheduling</h1>
          <div className="page-meta">
            Morning 09:00–13:30 · Evening 16:00–20:00 · 30/45-min slots · Controlled overbooking
          </div>
        </div>
        <div className="segmented">
          {[
            ['grid', 'OPD Slot Grid', CalendarCheck2],
            ['optimizer', `MILP Optimizer (${(waitlist || []).length})`, Cpu],
            ['finder', 'Slot Finder', Sparkles],
            ['manage', 'Doctors & Waitlist', Stethoscope],
          ].map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              className={`seg-btn ${subTab === id ? 'active' : ''}`}
              onClick={() => setSubTab(id)}
            >
              <Icon size={14} />
              {label}
            </button>
          ))}
        </div>
      </div>

      {banner && (
        <div className={`alert alert-${banner.type}`}>
          <span>{banner.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setBanner(null)}>
            Dismiss
          </button>
        </div>
      )}

      {subTab === 'grid' && (
        <div>
          <div className="card" style={{ marginBottom: 18 }}>
            <div className="filters-bar" style={{ marginBottom: 8, alignItems: 'center' }}>
              <div className="form-field">
                <label>OPD Date</label>
                <input
                  type="date"
                  className="input"
                  value={selectedDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                />
              </div>
              <div className="form-field">
                <label>Department</label>
                <select
                  className="select"
                  value={deptFilter}
                  onChange={(e) => setDeptFilter(e.target.value)}
                >
                  <option value="All">All Departments</option>
                  {(metadata?.departments || []).map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              {slotGrid && (
                <div style={{ marginLeft: 'auto', display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                  <span className="risk-badge risk-Low">Open: {slotGrid.summary.open_slots}</span>
                  <span className="risk-badge risk-Medium">
                    Overbook Eligible: {slotGrid.summary.overbook_eligible_slots}
                  </span>
                  <span className="status-pill">Full: {slotGrid.summary.full_slots}</span>
                  <span className="status-pill status-Completed">
                    Overbooked: {slotGrid.summary.overbooked_slots}
                  </span>
                </div>
              )}
            </div>
          </div>

          {loadingGrid || !slotGrid ? (
            <div className="card">Loading Indian OPD slot grid...</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {slotGrid.doctors.map(({ doctor, working_today, overbooked_today, max_overbook_per_day, slots }) => (
                <div key={doctor.id} className="card">
                  <div className="page-header" style={{ marginBottom: 12 }}>
                    <div>
                      <h3 className="card-title">
                        {doctor.name} · <span style={{ color: '#0f766e' }}>{doctor.department}</span>
                      </h3>
                      <p className="card-desc" style={{ marginBottom: 0 }}>
                        OPD Hours: {doctor.morning_start}–{doctor.morning_end} &amp; {doctor.evening_start}–
                        {doctor.evening_end} · {doctor.slot_duration_min}-min slots · Fee ${doctor.consultation_fee} · Controlled Overbooking:{' '}
                        <strong>
                          {doctor.allow_overbooking
                            ? `Enabled (${overbooked_today}/${max_overbook_per_day} used today)`
                            : 'Disabled'}
                        </strong>
                      </p>
                    </div>
                    {!working_today && (
                      <span className="risk-badge risk-High">Not Working ({selectedDate})</span>
                    )}
                  </div>

                  {working_today && (
                    <div
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fill, minmax(165px, 1fr))',
                        gap: 8,
                      }}
                    >
                      {slots.map((s) => {
                        const palette = slotColor(s.slot_status);
                        const clickable = s.remaining_capacity > 0;
                        return (
                          <button
                            key={s.slot_time}
                            type="button"
                            disabled={!clickable}
                            onClick={() => clickable && setBookModal({ doctor, slot: s })}
                            style={{
                              textAlign: 'left',
                              padding: '9px 10px',
                              borderRadius: 9,
                              border: `1px solid ${palette.border}`,
                              background: palette.bg,
                              color: palette.text,
                              cursor: clickable ? 'pointer' : 'default',
                            }}
                            title={s.note}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, fontSize: 13 }}>
                              <span>{s.slot_time}</span>
                              <span style={{ fontSize: 11 }}>{s.slot_status}</span>
                            </div>
                            <div style={{ fontSize: 11, opacity: 0.85, marginTop: 2 }}>{s.session}</div>
                            {s.booked_patients.length > 0 && (
                              <div style={{ fontSize: 11, marginTop: 4, fontWeight: 600 }}>
                                {s.booked_patients
                                  .map(
                                    (b) =>
                                      `${b.patient_code} (${Math.round(b.no_show_probability * 100)}%)`
                                  )
                                  .join(' + ')}
                              </div>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {subTab === 'optimizer' && (
        <div className="card">
          <div className="page-header">
            <div>
              <h3 className="card-title">MILP Waitlist &amp; Overbooking Optimizer</h3>
              <p className="card-desc">
                Solves a Mixed-Integer Linear Program (<code>scipy.optimize.milp</code>) across {(waitlist || []).length} waiting patients and the next 5 OPD days, respecting slot capacity, session preferences, and daily overbooking caps.
              </p>
            </div>
            <div className="actions-row">
              <button
                type="button"
                className="btn btn-primary"
                disabled={runningMilp}
                onClick={handleRunMilp}
              >
                <Cpu size={15} />
                {runningMilp ? 'Optimizing...' : 'Run MILP Slot Optimizer'}
              </button>
              {milpResult?.assignments?.length > 0 && (
                <button
                  type="button"
                  className="btn"
                  style={{ background: '#059669', color: '#fff', borderColor: '#059669' }}
                  disabled={runningMilp}
                  onClick={handleApplyMilp}
                >
                  <BellRing size={15} />
                  Apply Optimal Schedule ({milpResult.assignments.length})
                </button>
              )}
            </div>
          </div>

          {!milpResult ? (
            <div style={{ padding: 24, color: '#64748b' }}>
              Click <strong>Run MILP Slot Optimizer</strong> to compute optimal open-slot and controlled-overbooking assignments for your current waitlist.
            </div>
          ) : (
            <div>
              <div className="kpi-grid" style={{ marginBottom: 16 }}>
                <div className="card" style={{ background: '#f8fafc' }}>
                  <div className="kpi-label">Solver Status</div>
                  <div style={{ fontWeight: 700, fontSize: 15, marginTop: 6 }}>{milpResult.solver_status}</div>
                </div>
                <div className="card" style={{ background: '#ecfdf5' }}>
                  <div className="kpi-label">Expected Revenue Recovered</div>
                  <div className="kpi-value" style={{ fontSize: 22, color: '#059669' }}>
                    ${Number(milpResult.total_expected_revenue_recovered).toFixed(2)}
                  </div>
                </div>
                <div className="card" style={{ background: '#fffbeb' }}>
                  <div className="kpi-label">Controlled Overbookings Proposed</div>
                  <div className="kpi-value" style={{ fontSize: 22, color: '#d97706' }}>
                    {milpResult.overbooked_assignments}
                  </div>
                </div>
                <div className="card" style={{ background: '#eff6ff' }}>
                  <div className="kpi-label">Open Slot Assignments</div>
                  <div className="kpi-value" style={{ fontSize: 22, color: '#2563eb' }}>
                    {milpResult.open_assignments}
                  </div>
                </div>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Waitlist Patient</th>
                      <th>Urgency</th>
                      <th>Doctor &amp; Dept</th>
                      <th>Recommended Slot</th>
                      <th>Allocation Type</th>
                      <th>Collision Risk</th>
                      <th>Est. Revenue Recovered</th>
                    </tr>
                  </thead>
                  <tbody>
                    {milpResult.assignments.map((a) => (
                      <tr key={a.waitlist_id}>
                        <td>
                          <div style={{ fontWeight: 600 }}>{a.patient_name}</div>
                          <div style={{ fontSize: 12, color: '#64748b' }}>
                            {a.patient_code} · ML No-Show {(a.patient_no_show_probability * 100).toFixed(1)}%
                          </div>
                        </td>
                        <td>
                          <span className={`risk-badge ${a.urgency === 'Urgent' ? 'risk-High' : a.urgency === 'Priority' ? 'risk-Medium' : 'risk-Low'}`}>
                            {a.urgency}
                          </span>
                        </td>
                        <td>
                          <div>{a.doctor_name}</div>
                          <div style={{ fontSize: 12, color: '#64748b' }}>{a.department}</div>
                        </td>
                        <td>
                          <strong>{a.slot_date}</strong> · {a.slot_time}
                          <div style={{ fontSize: 11.5, color: '#64748b' }}>{a.session}</div>
                        </td>
                        <td>
                          {a.is_overbook ? (
                            <span className="risk-badge risk-Medium">
                              Controlled Overbook (vs {a.existing_high_risk_patient})
                            </span>
                          ) : (
                            <span className="risk-badge risk-Low">Open Slot</span>
                          )}
                        </td>
                        <td>{a.collision_risk_pct}%</td>
                        <td style={{ fontWeight: 700, color: '#059669' }}>
                          ${Number(a.expected_revenue_recovered).toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {subTab === 'finder' && (
        <div className="split-grid">
          <form className="card" onSubmit={handleFindSlots}>
            <h3 className="card-title">Smart Slot Finder (New Booking)</h3>
            <p className="card-desc">Ranks available Indian OPD &amp; controlled-overbook slots by net expected revenue and risk.</p>
            <div className="form-grid">
              <div className="form-field">
                <label>Patient Name</label>
                <input
                  className="input"
                  required
                  value={finderForm.patient_name}
                  onChange={(e) => setFinderForm({ ...finderForm, patient_name: e.target.value })}
                />
              </div>
              <div className="form-field">
                <label>Department</label>
                <select
                  className="select"
                  value={finderForm.department}
                  onChange={(e) => setFinderForm({ ...finderForm, department: e.target.value })}
                >
                  {(metadata?.departments || []).map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label>Preferred Date</label>
                <input
                  type="date"
                  className="input"
                  value={finderForm.target_date}
                  onChange={(e) => setFinderForm({ ...finderForm, target_date: e.target.value })}
                />
              </div>
              <div className="form-field">
                <label>Age</label>
                <input
                  type="number"
                  min={0}
                  max={115}
                  className="input"
                  value={finderForm.age}
                  onChange={(e) => setFinderForm({ ...finderForm, age: e.target.value })}
                />
              </div>
              <div className="form-field">
                <label>Gender</label>
                <select
                  className="select"
                  value={finderForm.gender}
                  onChange={(e) => setFinderForm({ ...finderForm, gender: e.target.value })}
                >
                  <option value="F">F</option>
                  <option value="M">M</option>
                </select>
              </div>
              <div className="form-field">
                <label>Consultation Fee ($)</label>
                <input
                  type="number"
                  min={10}
                  className="input"
                  value={finderForm.consultation_fee}
                  onChange={(e) => setFinderForm({ ...finderForm, consultation_fee: e.target.value })}
                />
              </div>
            </div>
            <button type="submit" className="btn btn-primary" style={{ marginTop: 16 }}>
              <Sparkles size={15} /> Find Best OPD Slots
            </button>
          </form>

          <div className="card">
            <h3 className="card-title">Ranked Slot Recommendations</h3>
            <p className="card-desc">Click Book Slot to schedule into SQLite immediately.</p>
            {!recommendations ? (
              <div style={{ color: '#64748b', padding: 24 }}>
                Submit patient parameters to compute ranked Indian OPD slot recommendations.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {recommendations.recommendations.map((r, i) => (
                  <div
                    key={`${r.doctor_id}-${r.slot_date}-${r.slot_time}`}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: 10,
                      padding: 12,
                      display: 'flex',
                      justifyContent: 'space-between',
                      gap: 10,
                      alignItems: 'center',
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 13.5 }}>
                        #{i + 1} · {r.doctor_name} · {r.slot_date} {r.slot_time} ({r.session})
                      </div>
                      <div style={{ fontSize: 12, color: '#475569', marginTop: 2 }}>
                        {r.recommendation_reason}
                      </div>
                      <div style={{ fontSize: 12, marginTop: 4, display: 'flex', gap: 8 }}>
                        <span className={`risk-badge ${r.is_overbook ? 'risk-Medium' : 'risk-Low'}`}>
                          {r.slot_status}
                        </span>
                        <span>Est. Rev: ${r.expected_revenue_recovered}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => handleBookRecommended(r)}
                    >
                      Book Slot
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === 'manage' && (
        <div className="split-grid">
          <div className="card">
            <h3 className="card-title">
              <Stethoscope size={16} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              OPD Doctors Roster ({(doctors || []).length})
            </h3>
            <p className="card-desc">Configure Indian clinic shifts (30/45-min slots) and controlled overbooking.</p>

            <form onSubmit={handleCreateDoctor} style={{ marginBottom: 16 }}>
              <div className="form-grid">
                <div className="form-field">
                  <label>Doctor Name *</label>
                  <input
                    className="input"
                    required
                    value={docForm.name}
                    onChange={(e) => setDocForm({ ...docForm, name: e.target.value })}
                    placeholder="Dr. Ananya Menon"
                  />
                </div>
                <div className="form-field">
                  <label>Department</label>
                  <select
                    className="select"
                    value={docForm.department}
                    onChange={(e) => setDocForm({ ...docForm, department: e.target.value })}
                  >
                    {(metadata?.departments || []).map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-field">
                  <label>Slot Duration</label>
                  <select
                    className="select"
                    value={docForm.slot_duration_min}
                    onChange={(e) => setDocForm({ ...docForm, slot_duration_min: e.target.value })}
                  >
                    <option value={30}>30 minutes</option>
                    <option value={45}>45 minutes</option>
                  </select>
                </div>
                <div className="form-field">
                  <label>Fee ($)</label>
                  <input
                    type="number"
                    className="input"
                    value={docForm.consultation_fee}
                    onChange={(e) => setDocForm({ ...docForm, consultation_fee: e.target.value })}
                  />
                </div>
              </div>
              <button type="submit" className="btn btn-primary btn-sm" style={{ marginTop: 10 }}>
                <Plus size={14} /> Add Doctor Schedule
              </button>
            </form>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Doctor</th>
                    <th>OPD Shift &amp; Slot</th>
                    <th>Overbooking</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {(doctors || []).map((d) => (
                    <tr key={d.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{d.name}</div>
                        <div style={{ fontSize: 12, color: '#64748b' }}>
                          {d.department} · ${d.consultation_fee}
                        </div>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        <div>
                          {d.morning_start}–{d.morning_end}, {d.evening_start}–{d.evening_end}
                        </div>
                        <div style={{ color: '#64748b' }}>
                          {d.slot_duration_min}m · {d.working_days}
                        </div>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => handleToggleDoctorOverbook(d)}
                        >
                          {d.allow_overbooking ? `On (Max ${d.max_overbook_per_day}/day)` : 'Off'}
                        </button>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ color: '#dc2626' }}
                          onClick={() => handleDeleteDoctor(d.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h3 className="card-title">
              <Users size={16} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              Patient Waitlist Queue ({(waitlist || []).length})
            </h3>
            <p className="card-desc">Add standby patients for the MILP Smart Slot Optimizer.</p>

            <form onSubmit={handleCreateWaitlist} style={{ marginBottom: 16 }}>
              <div className="form-grid">
                <div className="form-field">
                  <label>Patient Name *</label>
                  <input
                    className="input"
                    required
                    value={wlForm.patient_name}
                    onChange={(e) => setWlForm({ ...wlForm, patient_name: e.target.value })}
                    placeholder="e.g. Suresh Verma"
                  />
                </div>
                <div className="form-field">
                  <label>Department</label>
                  <select
                    className="select"
                    value={wlForm.department}
                    onChange={(e) => setWlForm({ ...wlForm, department: e.target.value })}
                  >
                    {(metadata?.departments || []).map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-field">
                  <label>Preferred Date</label>
                  <input
                    type="date"
                    required
                    className="input"
                    value={wlForm.preferred_date}
                    onChange={(e) => setWlForm({ ...wlForm, preferred_date: e.target.value })}
                  />
                </div>
                <div className="form-field">
                  <label>Session / Urgency</label>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <select
                      className="select"
                      style={{ flex: 1 }}
                      value={wlForm.preferred_session}
                      onChange={(e) => setWlForm({ ...wlForm, preferred_session: e.target.value })}
                    >
                      <option value="Any">Any</option>
                      <option value="Morning">Morning</option>
                      <option value="Evening">Evening</option>
                    </select>
                    <select
                      className="select"
                      style={{ flex: 1 }}
                      value={wlForm.urgency}
                      onChange={(e) => setWlForm({ ...wlForm, urgency: e.target.value })}
                    >
                      <option value="Normal">Normal</option>
                      <option value="Priority">Priority</option>
                      <option value="Urgent">Urgent</option>
                    </select>
                  </div>
                </div>
              </div>
              <button type="submit" className="btn btn-primary btn-sm" style={{ marginTop: 10 }}>
                <Plus size={14} /> Add to Waitlist
              </button>
            </form>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Patient</th>
                    <th>Dept / Pref</th>
                    <th>Urgency</th>
                    <th>ML Risk</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {(waitlist || []).map((w) => (
                    <tr key={w.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{w.patient_name}</div>
                        <div style={{ fontSize: 12, color: '#64748b' }}>
                          {w.patient_code} · ${w.consultation_fee}
                        </div>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        <div>{w.department}</div>
                        <div style={{ color: '#64748b' }}>
                          {w.preferred_date} ({w.preferred_session})
                        </div>
                      </td>
                      <td>
                        <span className={`risk-badge ${w.urgency === 'Urgent' ? 'risk-High' : w.urgency === 'Priority' ? 'risk-Medium' : 'risk-Low'}`}>
                          {w.urgency}
                        </span>
                      </td>
                      <td>{(Number(w.predicted_no_show_prob) * 100).toFixed(1)}%</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ color: '#dc2626' }}
                          onClick={() => handleDeleteWaitlist(w.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {bookModal && (
        <div className="modal-backdrop">
          <form className="modal-card" style={{ maxWidth: 480 }} onSubmit={handleBookFromGrid}>
            <div className="page-header" style={{ marginBottom: 12 }}>
              <div>
                <h3 className="card-title">
                  Book {bookModal.doctor.name} · {bookModal.slot.slot_time}
                </h3>
                <p className="card-desc" style={{ marginBottom: 0 }}>
                  {selectedDate} ({bookModal.slot.session}) · Status: <strong>{bookModal.slot.slot_status}</strong>
                </p>
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setBookModal(null)}>
                <X size={14} />
              </button>
            </div>

            {bookModal.slot.slot_status === 'Overbook Eligible' && (
              <div className="alert alert-info">
                <span>{bookModal.slot.note}. Confirming will log a Controlled Overbooking dashboard alert.</span>
              </div>
            )}

            <div className="form-grid">
              <div className="form-field">
                <label>Patient Name *</label>
                <input
                  className="input"
                  required
                  value={bookPatient.patient_name}
                  onChange={(e) => setBookPatient({ ...bookPatient, patient_name: e.target.value })}
                  placeholder="Enter patient name"
                />
              </div>
              <div className="form-field">
                <label>Age</label>
                <input
                  type="number"
                  min={0}
                  max={115}
                  className="input"
                  value={bookPatient.age}
                  onChange={(e) => setBookPatient({ ...bookPatient, age: e.target.value })}
                />
              </div>
              <div className="form-field">
                <label>Gender</label>
                <select
                  className="select"
                  value={bookPatient.gender}
                  onChange={(e) => setBookPatient({ ...bookPatient, gender: e.target.value })}
                >
                  <option value="F">F</option>
                  <option value="M">M</option>
                </select>
              </div>
              <div className="form-field">
                <label>Neighbourhood</label>
                <input
                  className="input"
                  value={bookPatient.neighbourhood}
                  onChange={(e) => setBookPatient({ ...bookPatient, neighbourhood: e.target.value })}
                />
              </div>
            </div>

            <div className="actions-row" style={{ justifyContent: 'flex-end', marginTop: 16 }}>
              <button type="button" className="btn" onClick={() => setBookModal(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary">
                Confirm Slot Booking
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
