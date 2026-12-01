import React, { useMemo, useState } from 'react';
import { BellRing, CheckCircle2, MailCheck } from 'lucide-react';
import { api } from '../api';

export default function RemindersCenter({ reminders, onRefresh }) {
  const [statusFilter, setStatusFilter] = useState('All');
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const filtered = useMemo(() => {
    return (reminders || []).filter(
      (r) => statusFilter === 'All' || r.status === statusFilter
    );
  }, [reminders, statusFilter]);

  const handleBulk = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.sendBulkHighRiskReminders();
      setFeedback({
        type: 'success',
        text: `Sent ${res.reminders_sent} new proactive reminder(s) to unnotified high-risk appointments.`,
      });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleMarkAck = async (rem) => {
    try {
      await api.acknowledgeReminder(rem.id, {
        status: 'Acknowledged',
        patient_response: 'Confirmed Attendance',
      });
      setFeedback({
        type: 'info',
        text: `Marked reminder #${rem.id} acknowledged (${rem.patient_code} confirmed).`,
      });
      await onRefresh();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Patient Engagement &amp; Reminders Center</h1>
          <p className="page-subtitle">
            In-app and SMS reminders stored in SQLite. Patient confirmations automatically transition visits to Confirmed.
          </p>
        </div>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={handleBulk}>
          <BellRing size={15} />
          {busy ? 'Dispatching...' : 'Send Bulk High-Risk Reminders'}
        </button>
      </div>

      {feedback && (
        <div className={`alert alert-${feedback.type}`}>
          <span>{feedback.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setFeedback(null)}>
            Dismiss
          </button>
        </div>
      )}

      <div className="card">
        <div className="filters-bar">
          <select
            className="select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="All">All Notification States</option>
            <option value="Unread">Unread</option>
            <option value="Read">Read</option>
            <option value="Acknowledged">Acknowledged</option>
          </select>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Patient</th>
                <th>Channel</th>
                <th>Reminder Message</th>
                <th>Visit Date</th>
                <th>Risk at Send</th>
                <th>Status / Response</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: 'center', padding: 28, color: '#64748b' }}>
                    No reminders found for this filter.
                  </td>
                </tr>
              ) : (
                filtered.map((rem) => (
                  <tr key={rem.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{rem.patient_name}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>{rem.patient_code}</div>
                    </td>
                    <td>
                      <span className="status-pill">{rem.channel}</span>
                    </td>
                    <td style={{ maxWidth: 360 }}>
                      <div style={{ fontWeight: 600, fontSize: 13 }}>{rem.title}</div>
                      <div style={{ fontSize: 12, color: '#475569' }}>{rem.message}</div>
                    </td>
                    <td>
                      <div>{String(rem.appointment_day).slice(0, 10)}</div>
                      <div style={{ fontSize: 12, color: '#64748b' }}>{rem.department}</div>
                    </td>
                    <td>
                      <span className={`risk-badge risk-${rem.risk_category_at_send}`}>
                        {rem.risk_category_at_send}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`status-pill ${
                          rem.status === 'Acknowledged' ? 'status-Confirmed' : ''
                        }`}
                      >
                        {rem.status}
                      </span>
                      {rem.patient_response && (
                        <div style={{ fontSize: 11.5, color: '#059669', marginTop: 3 }}>
                          {rem.patient_response}
                        </div>
                      )}
                    </td>
                    <td>
                      {rem.status !== 'Acknowledged' ? (
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => handleMarkAck(rem)}
                        >
                          <CheckCircle2 size={14} />
                          Confirm
                        </button>
                      ) : (
                        <span style={{ fontSize: 12, color: '#64748b', display: 'inline-flex', gap: 4, alignItems: 'center' }}>
                          <MailCheck size={14} color="#059669" /> Done
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
