import React, { useMemo, useState } from 'react';
import { Bell, Edit3, Plus, Search, Trash2, X } from 'lucide-react';
import { api } from '../api';

const todayPlus = (days) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

const emptyForm = (metadata) => ({
  patient_name: '',
  patient_code: '',
  gender: 'F',
  age: 35,
  neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
  department: metadata?.departments?.[0] || 'General Medicine',
  scheduled_day: new Date().toISOString().slice(0, 16),
  appointment_day: todayPlus(7),
  consultation_fee: 150,
  scholarship: 0,
  hypertension: 0,
  diabetes: 0,
  alcoholism: 0,
  handicap: 0,
  sms_received: 0,
  status: 'Scheduled',
  notes: '',
  auto_remind: true,
});

export default function AppointmentsManager({
  appointments,
  metadata,
  onRefresh,
  onFilterChange,
}) {
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(() => emptyForm(metadata));
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState(null);

  const filtered = useMemo(() => {
    return (appointments || []).filter((item) => {
      if (riskFilter !== 'All' && item.risk_category !== riskFilter) return false;
      if (statusFilter !== 'All' && item.status !== statusFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        const hay = `${item.patient_name} ${item.patient_code} ${item.neighbourhood} ${item.department}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [appointments, riskFilter, statusFilter, search]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm(metadata));
    setModalOpen(true);
  };

  const openEdit = (appt) => {
    setEditingId(appt.id);
    setForm({
      patient_name: appt.patient_name,
      patient_code: appt.patient_code,
      gender: appt.gender,
      age: appt.age,
      neighbourhood: appt.neighbourhood,
      department: appt.department,
      scheduled_day: appt.scheduled_day.slice(0, 16),
      appointment_day: appt.appointment_day.slice(0, 10),
      consultation_fee: appt.consultation_fee,
      scholarship: appt.scholarship,
      hypertension: appt.hypertension,
      diabetes: appt.diabetes,
      alcoholism: appt.alcoholism,
      handicap: appt.handicap,
      sms_received: appt.sms_received,
      status: appt.status,
      notes: appt.notes || '',
      auto_remind: false,
    });
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setBanner(null);
    try {
      const payload = {
        ...form,
        age: Number(form.age),
        consultation_fee: Number(form.consultation_fee),
        handicap: Number(form.handicap),
        scheduled_day: form.scheduled_day ? `${form.scheduled_day}:00Z`.replace(':00Z:00Z', ':00Z') : undefined,
      };
      if (editingId) {
        const updated = await api.updateAppointment(editingId, payload);
        setBanner({
          type: 'success',
          text: `Updated ${updated.patient_name} — Re-scored ML risk: ${(updated.no_show_probability * 100).toFixed(1)}% (${updated.risk_category}).`,
        });
      } else {
        const created = await api.createAppointment(payload);
        setBanner({
          type: 'success',
          text: `Created ${created.patient_name} (${created.patient_code}) — Predicted risk: ${(created.no_show_probability * 100).toFixed(1)}% (${created.risk_category}).`,
        });
      }
      setModalOpen(false);
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleQuickStatus = async (appt, nextStatus) => {
    try {
      await api.updateAppointment(appt.id, { status: nextStatus });
      setBanner({
        type: 'info',
        text: `Updated ${appt.patient_code} status to ${nextStatus}. Revenue metrics recalculated.`,
      });
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleDelete = async (appt) => {
    if (!window.confirm(`Delete appointment #${appt.id} for ${appt.patient_name}?`)) return;
    try {
      await api.deleteAppointment(appt.id);
      setBanner({ type: 'info', text: `Deleted appointment #${appt.id} from SQLite.` });
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleSendReminder = async (appt) => {
    try {
      await api.sendReminder({ appointment_id: appt.id, channel: 'SMS' });
      setBanner({
        type: 'success',
        text: `SMS & In-App reminder sent to ${appt.patient_name} (${appt.patient_code}) and risk re-evaluated.`,
      });
      await onRefresh();
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Appointments</h1>
          <div className="page-meta tabular">{filtered.length} showing · SQLite live CRUD</div>
        </div>
        <button type="button" className="btn btn-primary" onClick={openCreate}>
          <Plus size={15} />
          New Appointment
        </button>
      </div>

      {banner && (
        <div className={`alert alert-${banner.type}`}>
          <span>{banner.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setBanner(null)}>
            Dismiss
          </button>
        </div>
      )}

      <div className="card">
        <div className="filters-bar">
          <div style={{ position: 'relative', flex: '1 1 240px' }}>
            <Search
              size={15}
              style={{ position: 'absolute', left: 10, top: 11, color: '#64748b' }}
            />
            <input
              className="input"
              style={{ width: '100%', paddingLeft: 32 }}
              placeholder="Search patient, code, neighbourhood, department..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            className="select"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              onFilterChange?.();
            }}
          >
            <option value="All">All Risk Tiers</option>
            <option value="High">High Risk</option>
            <option value="Medium">Medium Risk</option>
            <option value="Low">Low Risk</option>
          </select>
          <select
            className="select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="All">All Statuses</option>
            {(metadata?.statuses || ['Scheduled', 'Confirmed', 'Completed', 'No-Show', 'Cancelled']).map(
              (s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              )
            )}
          </select>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Patient</th>
                <th>Doctor / Dept</th>
                <th>OPD Slot</th>
                <th>Fee</th>
                <th>No-Show Prob</th>
                <th>Risk Tier</th>
                <th>Revenue at Risk</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: 'center', color: '#64748b', padding: 28 }}>
                    No appointments match the current filter.
                  </td>
                </tr>
              ) : (
                filtered.map((appt) => (
                  <tr key={appt.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{appt.patient_name}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>
                        {appt.patient_code} · {appt.gender}, {appt.age}y
                      </div>
                    </td>
                    <td>
                      <div>{appt.doctor_name || appt.department}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>
                        {appt.department} · {appt.neighbourhood}
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>
                        {appt.appointment_day.slice(0, 10)} · {appt.slot_time || '09:00'}
                      </div>
                      <div style={{ fontSize: 11.5, color: '#64748b', display: 'flex', gap: 6, alignItems: 'center' }}>
                        <span>SMS: {appt.sms_received ? 'Sent' : 'No'}</span>
                        {Boolean(appt.is_overbooked) && (
                          <span className="risk-badge risk-Medium" style={{ fontSize: 10.5, padding: '1px 6px' }}>
                            Overbooked
                          </span>
                        )}
                      </div>
                    </td>
                    <td>${Number(appt.consultation_fee).toFixed(0)}</td>
                    <td style={{ fontWeight: 700 }}>
                      {(Number(appt.no_show_probability) * 100).toFixed(1)}%
                    </td>
                    <td>
                      <span className={`risk-badge risk-${appt.risk_category}`}>
                        {appt.risk_category}
                      </span>
                    </td>
                    <td style={{ fontWeight: 600 }}>${Number(appt.revenue_at_risk).toFixed(2)}</td>
                    <td>
                      <select
                        className="select"
                        style={{ padding: '4px 8px', fontSize: 12.5 }}
                        value={appt.status}
                        onChange={(e) => handleQuickStatus(appt, e.target.value)}
                      >
                        {(
                          metadata?.statuses || [
                            'Scheduled',
                            'Confirmed',
                            'Completed',
                            'No-Show',
                            'Cancelled',
                          ]
                        ).map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <div className="actions-row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                        <button
                          type="button"
                          className="btn btn-sm"
                          title="Send SMS & In-App Reminder"
                          onClick={() => handleSendReminder(appt)}
                        >
                          <Bell size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          title="Edit Appointment"
                          onClick={() => openEdit(appt)}
                        >
                          <Edit3 size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          title="Delete Appointment"
                          style={{ color: '#dc2626' }}
                          onClick={() => handleDelete(appt)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {modalOpen && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="page-header" style={{ marginBottom: 14 }}>
              <div>
                <h2 className="card-title" style={{ fontSize: 18 }}>
                  {editingId ? `Edit Appointment #${editingId}` : 'Schedule New Appointment'}
                </h2>
                <p className="card-desc" style={{ marginBottom: 0 }}>
                  Saved to SQLite and scored immediately using the trained classification model.
                </p>
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setModalOpen(false)}>
                <X size={15} />
              </button>
            </div>

            <form onSubmit={handleSave}>
              <div className="form-grid">
                <div className="form-field">
                  <label>Patient Name *</label>
                  <input
                    className="input"
                    required
                    value={form.patient_name}
                    onChange={(e) => setForm({ ...form, patient_name: e.target.value })}
                    placeholder="e.g. Ananya Rao"
                  />
                </div>
                {!editingId && (
                  <div className="form-field">
                    <label>Patient Code (optional)</label>
                    <input
                      className="input"
                      value={form.patient_code}
                      onChange={(e) => setForm({ ...form, patient_code: e.target.value })}
                      placeholder="Auto-generated if blank"
                    />
                  </div>
                )}
                <div className="form-field">
                  <label>Gender</label>
                  <select
                    className="select"
                    value={form.gender}
                    onChange={(e) => setForm({ ...form, gender: e.target.value })}
                  >
                    <option value="F">Female (F)</option>
                    <option value="M">Male (M)</option>
                    <option value="OTHER">Other</option>
                  </select>
                </div>
                <div className="form-field">
                  <label>Age *</label>
                  <input
                    type="number"
                    min={0}
                    max={115}
                    required
                    className="input"
                    value={form.age}
                    onChange={(e) => setForm({ ...form, age: e.target.value })}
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
                <div className="form-field">
                  <label>Neighbourhood</label>
                  <input
                    list="neighbourhood-options"
                    className="input"
                    required
                    value={form.neighbourhood}
                    onChange={(e) => setForm({ ...form, neighbourhood: e.target.value })}
                  />
                  <datalist id="neighbourhood-options">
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
                  <label>Appointment Date *</label>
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
                  <label>Handicap Level (0–4)</label>
                  <input
                    type="number"
                    min={0}
                    max={4}
                    className="input"
                    value={form.handicap}
                    onChange={(e) => setForm({ ...form, handicap: e.target.value })}
                  />
                </div>
                {editingId && (
                  <div className="form-field">
                    <label>Status</label>
                    <select
                      className="select"
                      value={form.status}
                      onChange={(e) => setForm({ ...form, status: e.target.value })}
                    >
                      {(metadata?.statuses || ['Scheduled', 'Confirmed', 'Completed', 'No-Show', 'Cancelled']).map(
                        (s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        )
                      )}
                    </select>
                  </div>
                )}
              </div>

              <div className="checkbox-row" style={{ marginTop: 14 }}>
                {[
                  ['scholarship', 'Scholarship (Welfare Aid)'],
                  ['hypertension', 'Hypertension'],
                  ['diabetes', 'Diabetes'],
                  ['alcoholism', 'Alcoholism'],
                  ['sms_received', 'SMS Reminder Sent'],
                ].map(([field, label]) => (
                  <label key={field} className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={Boolean(form[field])}
                      onChange={(e) => setForm({ ...form, [field]: e.target.checked ? 1 : 0 })}
                    />
                    {label}
                  </label>
                ))}
                {!editingId && (
                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={Boolean(form.auto_remind)}
                      onChange={(e) => setForm({ ...form, auto_remind: e.target.checked })}
                    />
                    Auto-create In-App Reminder if High Risk
                  </label>
                )}
              </div>

              <div className="form-field" style={{ marginTop: 12 }}>
                <label>Clinical / Scheduling Notes</label>
                <textarea
                  rows={2}
                  className="textarea"
                  value={form.notes}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                  placeholder="Optional scheduling notes..."
                />
              </div>

              <div className="actions-row" style={{ justifyContent: 'flex-end', marginTop: 18 }}>
                <button type="button" className="btn" onClick={() => setModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Scoring & Saving...' : editingId ? 'Save Changes' : 'Create & Predict Risk'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
