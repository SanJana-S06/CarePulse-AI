import React, { useState } from 'react';
import {
  AlertTriangle,
  BellRing,
  CheckCircle2,
  DollarSign,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import PlotlyChart from './PlotlyChart';

const money = (v) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Number(v || 0));

export default function AdminDashboard({ analytics, onBulkRemind, onResetSeed, onNavigate }) {
  const [busyAction, setBusyAction] = useState('');
  const [feedback, setFeedback] = useState(null);

  if (!analytics) {
    return <div className="card">Loading live hospital analytics from SQLite...</div>;
  }

  const {
    kpis,
    risk_distribution: riskDist,
    department_breakdown: deptBreakdown,
    neighbourhood_hotspots: neighHotspots,
    lead_time_analysis: leadAnalysis,
  } = analytics;

  const handleBulkRemind = async () => {
    setBusyAction('bulk');
    setFeedback(null);
    try {
      const res = await onBulkRemind();
      setFeedback({
        type: 'success',
        text: `Dispatched ${res.reminders_sent} proactive in-app reminder(s) to unnotified high-risk appointments.`,
      });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setBusyAction('');
    }
  };

  const handleReset = async () => {
    setBusyAction('reset');
    setFeedback(null);
    try {
      const res = await onResetSeed();
      setFeedback({
        type: 'info',
        text: `Database restored cleanly with ${res.reseeded_appointments} records sampled from data/hospital_records.csv.`,
      });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setBusyAction('');
    }
  };

  const riskColors = { Low: '#059669', Medium: '#d97706', High: '#dc2626' };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Hospital Revenue &amp; No-Show Command Center</h1>
          <p className="page-subtitle">
            Every metric below is computed dynamically from live SQLite records scored by the trained ML model.
          </p>
        </div>
        <div className="actions-row">
          <button
            type="button"
            className="btn btn-primary"
            disabled={busyAction !== ''}
            onClick={handleBulkRemind}
          >
            <BellRing size={15} />
            {busyAction === 'bulk' ? 'Sending...' : 'Remind All High-Risk'}
          </button>
          <button
            type="button"
            className="btn"
            disabled={busyAction !== ''}
            onClick={() => onNavigate('appointments')}
          >
            Manage Appointments
          </button>
          <button
            type="button"
            className="btn"
            disabled={busyAction !== ''}
            onClick={handleReset}
          >
            <RefreshCw size={15} />
            {busyAction === 'reset' ? 'Restoring...' : 'Reset CSV Sample'}
          </button>
        </div>
      </div>

      {feedback && (
        <div className={`alert alert-${feedback.type}`}>
          <span>{feedback.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setFeedback(null)}>
            Dismiss
          </button>
        </div>
      )}

      <div className="kpi-grid">
        <div className="card">
          <div className="kpi-label">
            Total Scheduled Revenue
            <DollarSign size={16} color="#0f766e" />
          </div>
          <div className="kpi-value">{money(kpis.total_scheduled_revenue)}</div>
          <div className="kpi-note">
            Across {kpis.total_appointments} total records ({kpis.active_appointments} active)
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">
            Projected Revenue-at-Risk
            <AlertTriangle size={16} color="#dc2626" />
          </div>
          <div className="kpi-value" style={{ color: '#dc2626' }}>
            {money(kpis.projected_revenue_at_risk)}
          </div>
          <div className="kpi-note">
            Expected loss across active visits (realized past loss: {money(kpis.realized_noshow_loss)})
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">
            High-Risk Active Visits
            <ShieldAlert size={16} color="#d97706" />
          </div>
          <div className="kpi-value">
            {kpis.high_risk_count}{' '}
            <span style={{ fontSize: 14, color: '#64748b', fontWeight: 500 }}>
              / {kpis.active_appointments} active
            </span>
          </div>
          <div className="kpi-note">
            Avg active no-show prob: {(kpis.avg_no_show_probability * 100).toFixed(1)}%
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">
            Confirmed Revenue Protected
            <CheckCircle2 size={16} color="#059669" />
          </div>
          <div className="kpi-value" style={{ color: '#059669' }}>
            {money(kpis.confirmed_revenue_protected)}
          </div>
          <div className="kpi-note">
            Reminders: {kpis.acknowledged_reminders} acknowledged / {kpis.unread_reminders} unread
          </div>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3 className="card-title">Active Appointments &amp; Revenue-at-Risk by Risk Tier</h3>
          <p className="card-desc">
            Grouped by calibrated ML no-show probability (&lt;20% Low, 20–35% Medium, ≥35% High)
          </p>
          <PlotlyChart
            data={[
              {
                x: riskDist.map((d) => d.risk_category),
                y: riskDist.map((d) => d.revenue_at_risk),
                type: 'bar',
                name: 'Revenue at Risk ($)',
                marker: { color: riskDist.map((d) => riskColors[d.risk_category] || '#2563eb') },
                text: riskDist.map((d) => `${money(d.revenue_at_risk)} (${d.count} visits)`),
                textposition: 'outside',
              },
            ]}
            layout={{
              yaxis: { title: 'Revenue at Risk ($)', rangemode: 'tozero' },
              xaxis: { title: 'ML Risk Tier' },
              margin: { t: 24, r: 20, b: 44, l: 60 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Booking Lead Time vs. Predicted No-Show Rate</h3>
          <p className="card-desc">
            Demonstrates lead-time impact on no-show probability across current SQLite appointments
          </p>
          <PlotlyChart
            data={[
              {
                x: leadAnalysis.map((d) => d.bucket),
                y: leadAnalysis.map((d) => Number((d.avg_probability * 100).toFixed(2))),
                type: 'bar',
                name: 'Avg Predicted No-Show %',
                marker: { color: '#0f766e' },
                text: leadAnalysis.map((d) => `${(d.avg_probability * 100).toFixed(1)}% (n=${d.count})`),
                textposition: 'outside',
              },
            ]}
            layout={{
              yaxis: { title: 'Avg Predicted No-Show (%)', range: [0, 60] },
              xaxis: { title: 'Lead Window (Appointment - Scheduled)' },
              margin: { t: 24, r: 20, b: 48, l: 58 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Department Revenue vs. Revenue-at-Risk</h3>
          <p className="card-desc">
            Operational exposure by hospital department computed from live appointments
          </p>
          <PlotlyChart
            data={[
              {
                x: deptBreakdown.map((d) => d.department),
                y: deptBreakdown.map((d) => d.total_revenue),
                type: 'bar',
                name: 'Scheduled Revenue ($)',
                marker: { color: '#2563eb' },
              },
              {
                x: deptBreakdown.map((d) => d.department),
                y: deptBreakdown.map((d) => d.revenue_at_risk),
                type: 'bar',
                name: 'Revenue at Risk ($)',
                marker: { color: '#dc2626' },
              },
            ]}
            layout={{
              barmode: 'group',
              yaxis: { title: 'USD ($)' },
              legend: { orientation: 'h', y: 1.12 },
              margin: { t: 36, r: 20, b: 64, l: 60 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Top Neighbourhoods by Revenue-at-Risk</h3>
          <p className="card-desc">
            Highest projected loss locations among active scheduled appointments
          </p>
          <PlotlyChart
            data={[
              {
                y: [...neighHotspots].reverse().map((d) => d.neighbourhood),
                x: [...neighHotspots].reverse().map((d) => d.revenue_at_risk),
                type: 'bar',
                orientation: 'h',
                marker: { color: '#d97706' },
                text: [...neighHotspots]
                  .reverse()
                  .map((d) => `${money(d.revenue_at_risk)} (${(d.avg_probability * 100).toFixed(0)}%)`),
                textposition: 'auto',
              },
            ]}
            layout={{
              xaxis: { title: 'Revenue at Risk ($)' },
              margin: { t: 20, r: 20, b: 44, l: 145 },
            }}
          />
        </div>
      </div>
    </div>
  );
}
