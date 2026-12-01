import React, { useEffect, useState } from 'react';
import { Bell, CalendarCheck, CalendarClock, CalendarPlus, Check, XCircle } from 'lucide-react';
import { api } from '../api';

const futureDate = (days) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

export default function PatientPortal({ analytics, metadata, onRefresh }) {
  const directory = analytics?.patient_directory || [];
  const [selectedCode, setSelectedCode] = useState('');
  const [myAppointments, setMyAppointments] = useState([]);
  const [myReminders, setMyReminders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [banner, setBanner] = useState(null);
  const [rescheduleTarget, setRescheduleTarget] = useState(null);
  const [newDate, setNewDate] = useState(futureDate(5));

  const [bookForm, setBookForm] = useState({
    patient_name: '',
    gender: 'F',
    age: 34,
    neighbourhood: metadata?.neighbourhoods?.[0] || 'JARDIM CAMBURI',
    department: metadata?.departments?.[0] || 'General Medicine',
    appointment_day: futureDate(6),
    hypertension: 0,
    diabetes: 0,
    sms_received: 1,
    notes: '',
  });

  // Pick a patient who has reminders if available, else first patient
  useEffect(() => {
    if (!selectedCode && directory.length > 0) {
      setSelectedCode(directory[0].patient_code);
    }
  }, [directory, selectedCode]);

  const loadPatientData = async (code) => {
    if (!code) return;
    setLoading(true);
    try {
      const [apptsRes, remRes] = await Promise.all([
        api.getAppointments({ patient_code: code }),
        api.getReminders({ patient_code: code }),
      ]);
      setMyAppointments(apptsRes.items || []);
      setMyReminders(remRes.items || []);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPatientData(selectedCode);
  }, [selectedCode]);

  const handleBook = async (e) => {
    e.preventDefault();
    setBanner(null);
    try {
      const activePatient = directory.find((d) => d.patient_code === selectedCode);
      const created = await api.createAppointment({
        patient_name: bookForm.patient_name.trim() || activePatient?.patient_name || 'Portal Patient',
        patient_code: bookForm.patient_name.trim() ? undefined : selectedCode || undefined,
        gender: bookForm.gender,
        age: Number(bookForm.age),
        neighbourhood: bookForm.neighbourhood,
        department: bookForm.department,
        appointment_day: bookForm.appointment_day,
        hypertension: Number(bookForm.hypertension),
        diabetes: Number(bookForm.diabetes),
        sms_received: Number(bookForm.sms_received),
        consultation_fee: 150,
        notes: bookForm.notes,
        auto_remind: true,
      });
      setSelectedCode(created.patient_code);
      setBookForm({ ...bookForm, patient_name: '', notes: '' });
      setBanner({
        type: 'success',
        text: `Appointment booked for ${created.appointment_day} (${created.patient_code}). Reminder notifications enabled.`,
      });
      await onRefresh();
      await loadPatientData(created.patient_code);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleConfirmVisit = async (appt) => {
    try {
      await api.updateAppointment(appt.id, { status: 'Confirmed' });
      setBanner({ type: 'success', text: `Attendance confirmed for ${appt.appointment_day}.` });
      await onRefresh();
      await loadPatientData(selectedCode);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleCancelVisit = async (appt) => {
    try {
      await api.updateAppointment(appt.id, { status: 'Cancelled' });
      setBanner({ type: 'info', text: `Appointment on ${appt.appointment_day} cancelled.` });
      await onRefresh();
      await loadPatientData(selectedCode);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleRescheduleSubmit = async (e) => {
    e.preventDefault();
    if (!rescheduleTarget) return;
    try {
      await api.rescheduleAppointment(rescheduleTarget.id, {
        appointment_day: newDate,
        notes: `Rescheduled by patient via portal to ${newDate}`,
      });
      setBanner({ type: 'success', text: `Appointment rescheduled to ${newDate}.` });
      setRescheduleTarget(null);
      await onRefresh();
      await loadPatientData(selectedCode);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  const handleAckReminder = async (rem, responseChoice) => {
    try {
      await api.acknowledgeReminder(rem.id, {
        status: 'Acknowledged',
        patient_response: responseChoice,
      });
      setBanner({
        type: 'success',
        text: `Response recorded: "${responseChoice}". Admin dashboard updated.`,
      });
      await onRefresh();
      await loadPatientData(selectedCode);
    } catch (err) {
      setBanner({ type: 'error', text: err.message });
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Patient Self-Service Portal</h1>
          <p className="page-subtitle">
            View upcoming hospital visits, acknowledge appointment reminders, reschedule, or book a new consultation.
          </p>
        </div>

        <div className="actions-row">
          <label style={{ fontSize: 13, fontWeight: 600, color: '#475569' }}>
            Active Patient Profile:
          </label>
          <select
            className="select"
            value={selectedCode}
            onChange={(e) => setSelectedCode(e.target.value)}
          >
            {directory.map((p) => (
              <option key={p.patient_code} value={p.patient_code}>
                {p.patient_name} ({p.patient_code})
              </option>
            ))}
          </select>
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

      <div className="split-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="card">
            <h3 className="card-title">
              <Bell size={16} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              My Appointment Notifications ({myReminders.length})
            </h3>
            <p className="card-desc">
              Confirming a reminder updates your appointment status to Confirmed in real time.
            </p>
            {loading ? (
              <div style={{ color: '#64748b' }}>Loading notifications...</div>
            ) : myReminders.length === 0 ? (
              <div style={{ color: '#64748b', fontSize: 13.5 }}>
                No notifications for {selectedCode}. Select another patient or book a visit to receive alerts.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {myReminders.map((rem) => (
                  <div
                    key={rem.id}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: 10,
                      padding: 12,
                      background: rem.status === 'Unread' ? '#f0fdfa' : '#ffffff',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <strong style={{ fontSize: 13.5 }}>{rem.title}</strong>
                      <span
                        className={`status-pill ${
                          rem.status === 'Acknowledged' ? 'status-Confirmed' : ''
                        }`}
                      >
                        {rem.status}
                      </span>
                    </div>
                    <p style={{ margin: '6px 0 10px', fontSize: 13, color: '#475569' }}>
                      {rem.message}
                    </p>
                    {rem.status !== 'Acknowledged' ? (
                      <div className="actions-row">
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => handleAckReminder(rem, 'Confirmed Attendance')}
                        >
                          <Check size={14} /> Confirm Attendance
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => handleAckReminder(rem, 'Acknowledged')}
                        >
                          Mark Read
                        </button>
                      </div>
                    ) : (
                      <div style={{ fontSize: 12, color: '#059669', fontWeight: 600 }}>
                        Response: {rem.patient_response}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <h3 className="card-title">
              <CalendarCheck size={16} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
              My Scheduled Appointments ({myAppointments.length})
            </h3>
            <div className="table-wrap" style={{ marginTop: 10 }}>
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Department</th>
                    <th>Fee</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {myAppointments.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{a.appointment_day.slice(0, 10)}</div>
                        <div style={{ fontSize: 11.5, color: '#64748b' }}>{a.neighbourhood}</div>
                      </td>
                      <td>{a.department}</td>
                      <td>${Number(a.consultation_fee).toFixed(0)}</td>
                      <td>
                        <span className={`status-pill status-${a.status}`}>{a.status}</span>
                      </td>
                      <td>
                        <div className="actions-row" style={{ gap: 6 }}>
                          {a.status === 'Scheduled' && (
                            <button
                              type="button"
                              className="btn btn-sm btn-primary"
                              onClick={() => handleConfirmVisit(a)}
                            >
                              Confirm
                            </button>
                          )}
                          {(a.status === 'Scheduled' || a.status === 'Confirmed') && (
                            <>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => {
                                  setRescheduleTarget(a);
                                  setNewDate(a.appointment_day.slice(0, 10));
                                }}
                              >
                                <CalendarClock size={13} /> Reschedule
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                style={{ color: '#dc2626' }}
                                onClick={() => handleCancelVisit(a)}
                              >
                                <XCircle size={13} /> Cancel
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <form className="card" onSubmit={handleBook} style={{ alignSelf: 'start' }}>
          <h3 className="card-title">
            <CalendarPlus size={16} style={{ verticalAlign: 'text-bottom', marginRight: 6 }} />
            Book a New Appointment
          </h3>
          <p className="card-desc">
            Leave Patient Name blank to book under <strong>{selectedCode}</strong>, or enter a new name to register a new patient.
          </p>

          <div className="form-grid">
            <div className="form-field">
              <label>New Patient Name (optional)</label>
              <input
                className="input"
                value={bookForm.patient_name}
                onChange={(e) => setBookForm({ ...bookForm, patient_name: e.target.value })}
                placeholder={`Using ${selectedCode} if blank`}
              />
            </div>
            <div className="form-field">
              <label>Department</label>
              <select
                className="select"
                value={bookForm.department}
                onChange={(e) => setBookForm({ ...bookForm, department: e.target.value })}
              >
                {(metadata?.departments || ['General Medicine']).map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label>Preferred Date *</label>
              <input
                type="date"
                required
                className="input"
                value={bookForm.appointment_day}
                onChange={(e) => setBookForm({ ...bookForm, appointment_day: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Neighbourhood</label>
              <select
                className="select"
                value={bookForm.neighbourhood}
                onChange={(e) => setBookForm({ ...bookForm, neighbourhood: e.target.value })}
              >
                {(metadata?.neighbourhoods || ['JARDIM CAMBURI']).map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label>Age</label>
              <input
                type="number"
                min={0}
                max={115}
                className="input"
                value={bookForm.age}
                onChange={(e) => setBookForm({ ...bookForm, age: e.target.value })}
              />
            </div>
            <div className="form-field">
              <label>Gender</label>
              <select
                className="select"
                value={bookForm.gender}
                onChange={(e) => setBookForm({ ...bookForm, gender: e.target.value })}
              >
                <option value="F">Female (F)</option>
                <option value="M">Male (M)</option>
              </select>
            </div>
          </div>

          <div className="checkbox-row" style={{ marginTop: 12 }}>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={Boolean(bookForm.hypertension)}
                onChange={(e) => setBookForm({ ...bookForm, hypertension: e.target.checked ? 1 : 0 })}
              />
              Hypertension
            </label>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={Boolean(bookForm.diabetes)}
                onChange={(e) => setBookForm({ ...bookForm, diabetes: e.target.checked ? 1 : 0 })}
              />
              Diabetes
            </label>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={Boolean(bookForm.sms_received)}
                onChange={(e) => setBookForm({ ...bookForm, sms_received: e.target.checked ? 1 : 0 })}
              />
              Opt-in to SMS Reminders
            </label>
          </div>

          <div className="form-field" style={{ marginTop: 12 }}>
            <label>Reason for Visit</label>
            <textarea
              rows={2}
              className="textarea"
              value={bookForm.notes}
              onChange={(e) => setBookForm({ ...bookForm, notes: e.target.value })}
              placeholder="Optional symptoms or follow-up details..."
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ marginTop: 16, width: '100%', justifyContent: 'center' }}>
            Book Appointment
          </button>
        </form>
      </div>

      {rescheduleTarget && (
        <div className="modal-backdrop">
          <form className="modal-card" style={{ maxWidth: 420 }} onSubmit={handleRescheduleSubmit}>
            <h3 className="card-title">Reschedule Visit ({rescheduleTarget.department})</h3>
            <p className="card-desc">Choose a new appointment date. ML risk will be re-evaluated automatically.</p>
            <div className="form-field">
              <label>New Appointment Date</label>
              <input
                type="date"
                required
                className="input"
                value={newDate}
                onChange={(e) => setNewDate(e.target.value)}
              />
            </div>
            <div className="actions-row" style={{ justifyContent: 'flex-end', marginTop: 16 }}>
              <button type="button" className="btn" onClick={() => setRescheduleTarget(null)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary">
                Save New Date
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
