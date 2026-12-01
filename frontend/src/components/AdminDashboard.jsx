import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CalendarClock,
  CheckCircle2,
  DollarSign,
  RefreshCw,
  ShieldAlert,
  X,
} from 'lucide-react';
import PlotlyChart from './PlotlyChart';

const money = (v) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(
    Number(v || 0)
  );

export default function AdminDashboard({
  analytics,
  onBulkRemind,
  onResetSeed,
  onDismissAlert,
  onNavigate,
}) {
  const [busyAction, setBusyAction] = useState('');
  const [feedback, setFeedback] = useState(null);

  if (!analytics) {
    return <div className="card">Loading live hospital metrics...</div>;
  }

  const {
    kpis,
    scheduling_alerts: schedulingAlerts = [],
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
      setFeedback({ type: 'success', text: `Sent ${res.reminders_sent} reminder(s) to high-risk visits.` });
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
      setFeedback({ type: 'info', text: `Restored ${res.reseeded_appointments} records from CSV.` });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setBusyAction('');
    }
  };

  const riskColors = { Low: '#059669', Medium: '#d97706', High: '#e11d48' };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Hospital Revenue Overview</h1>
          <div className="page-meta tabular">
            {kpis.active_appointments} active visits · {kpis.doctors_count || 0} OPD doctors · {kpis.waitlist_count || 0} waitlisted
          </div>
        </div>
        <div className="actions-row">
          <button
            type="button"
            className="btn btn-primary"
            disabled={busyAction !== ''}
            onClick={handleBulkRemind}
          >
            <BellRing size={14} />
            {busyAction === 'bulk' ? 'Sending...' : 'Remind High-Risk'}
          </button>
          <button
            type="button"
            className="btn"
            disabled={busyAction !== ''}
            onClick={() => onNavigate('scheduler')}
          >
            <CalendarClock size={14} />
            Optimize Schedule
          </button>
          <button
            type="button"
            className="btn"
            disabled={busyAction !== ''}
            onClick={handleReset}
            title="Restore sample from hospital_records.csv"
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {feedback && (
        <div className={`alert alert-${feedback.type}`}>
          <span>{feedback.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setFeedback(null)}>
            <X size={13} />
          </button>
        </div>
      )}

      <div className="kpi-grid">
        <div className="card kpi-card">
          <div className="kpi-top">
            <span>Scheduled Revenue</span>
            <span className="kpi-icon" style={{ background: '#f0fdfa', color: '#0d9488' }}>
              <DollarSign size={15} />
            </span>
          </div>
          <div className="kpi-value">{money(kpis.total_scheduled_revenue)}</div>
          <div className="kpi-sub tabular">
            <span>{kpis.total_appointments} total appointments</span>
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>Projected Revenue at Risk</span>
            <span className="kpi-icon" style={{ background: '#fff1f2', color: '#e11d48' }}>
              <AlertTriangle size={15} />
            </span>
          </div>
          <div className="kpi-value" style={{ color: '#e11d48' }}>
            {money(kpis.projected_revenue_at_risk)}
          </div>
          <div className="kpi-sub tabular">
            <span>Past loss: {money(kpis.realized_noshow_loss)}</span>
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>High-Risk Active Visits</span>
            <span className="kpi-icon" style={{ background: '#fffbeb', color: '#d97706' }}>
              <ShieldAlert size={15} />
            </span>
          </div>
          <div className="kpi-value">
            {kpis.high_risk_count}
            <span style={{ fontSize: 13, fontWeight: 500, color: '#64748b', marginLeft: 6 }}>
              / {kpis.active_appointments}
            </span>
          </div>
          <div className="kpi-sub tabular">
            <span>Avg risk {(kpis.avg_no_show_probability * 100).toFixed(1)}%</span>
            <span>·</span>
            <span>{kpis.overbooked_appointments_count || 0} overbooked</span>
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>Confirmed Protected</span>
            <span className="kpi-icon" style={{ background: '#ecfdf5', color: '#059669' }}>
              <CheckCircle2 size={15} />
            </span>
          </div>
          <div className="kpi-value" style={{ color: '#059669' }}>
            {money(kpis.confirmed_revenue_protected)}
          </div>
          <div className="kpi-sub tabular">
            <span>{kpis.acknowledged_reminders} ack</span>
            <span>·</span>
            <span>{kpis.unread_reminders} unread</span>
          </div>
        </div>
      </div>

      {schedulingAlerts.length > 0 && (
        <div className="alert-strip">
          <div className="alert-strip-head">
            <strong style={{ fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <BellRing size={14} color="#d97706" />
              Overbooking Alerts ({schedulingAlerts.length})
            </strong>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigate('scheduler')}
            >
              Open Scheduler <ArrowRight size={13} />
            </button>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {schedulingAlerts.slice(0, 3).map((al) => (
              <div key={al.id} className="alert-row">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span
                    className={`risk-badge ${
                      al.alert_type === 'Overbooking Active' ? 'risk-Low' : 'risk-Medium'
                    }`}
                  >
                    {al.alert_type}
                  </span>
                  <strong>{al.title}</strong>
                  <span className="tabular" style={{ color: '#059669', fontWeight: 600 }}>
                    +{money(al.expected_revenue_recovered)}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onDismissAlert?.(al.id)}
                  title="Dismiss"
                >
                  <X size={12} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="charts-grid">
        <div className="card">
          <div className="card-head">
            <h3 className="card-title">Exposure by Risk Tier</h3>
            <span className="card-tag">Active Visits</span>
          </div>
          <PlotlyChart
            style={{ height: 280 }}
            data={[
              {
                x: riskDist.map((d) => d.risk_category),
                y: riskDist.map((d) => d.revenue_at_risk),
                type: 'bar',
                marker: { color: riskDist.map((d) => riskColors[d.risk_category] || '#2563eb') },
                text: riskDist.map((d) => `${money(d.revenue_at_risk)} (${d.count})`),
                textposition: 'outside',
              },
            ]}
            layout={{
              yaxis: { title: 'USD ($)', rangemode: 'tozero' },
              margin: { t: 24, r: 16, b: 36, l: 54 },
            }}
          />
        </div>

        <div className="card">
          <div className="card-head">
            <h3 className="card-title">Lead Time vs. Predicted No-Show</h3>
            <span className="card-tag">XGBoost Output</span>
          </div>
          <PlotlyChart
            style={{ height: 280 }}
            data={[
              {
                x: leadAnalysis.map((d) => d.bucket),
                y: leadAnalysis.map((d) => Number((d.avg_probability * 100).toFixed(1))),
                type: 'bar',
                marker: { color: '#0d9488' },
                text: leadAnalysis.map((d) => `${(d.avg_probability * 100).toFixed(1)}%`),
                textposition: 'outside',
              },
            ]}
            layout={{
              yaxis: { title: 'No-Show %', range: [0, 60] },
              margin: { t: 24, r: 16, b: 44, l: 50 },
            }}
          />
        </div>

        <div className="card">
          <div className="card-head">
            <h3 className="card-title">Department Revenue vs. Risk</h3>
            <span className="card-tag">OPD Breakdown</span>
          </div>
          <PlotlyChart
            style={{ height: 280 }}
            data={[
              {
                x: deptBreakdown.map((d) => d.department),
                y: deptBreakdown.map((d) => d.total_revenue),
                type: 'bar',
                name: 'Scheduled',
                marker: { color: '#2563eb' },
              },
              {
                x: deptBreakdown.map((d) => d.department),
                y: deptBreakdown.map((d) => d.revenue_at_risk),
                type: 'bar',
                name: 'At Risk',
                marker: { color: '#e11d48' },
              },
            ]}
            layout={{
              barmode: 'group',
              yaxis: { title: 'USD ($)' },
              legend: { orientation: 'h', y: 1.15 },
              margin: { t: 32, r: 16, b: 54, l: 54 },
            }}
          />
        </div>

        <div className="card">
          <div className="card-head">
            <h3 className="card-title">Neighbourhood Risk Hotspots</h3>
            <span className="card-tag">Top 10</span>
          </div>
          <PlotlyChart
            style={{ height: 280 }}
            data={[
              {
                y: [...neighHotspots].reverse().map((d) => d.neighbourhood),
                x: [...neighHotspots].reverse().map((d) => d.revenue_at_risk),
                type: 'bar',
                orientation: 'h',
                marker: { color: '#f59e0b' },
                text: [...neighHotspots].reverse().map((d) => money(d.revenue_at_risk)),
                textposition: 'auto',
              },
            ]}
            layout={{
              xaxis: { title: 'Revenue at Risk ($)' },
              margin: { t: 16, r: 16, b: 40, l: 135 },
            }}
          />
        </div>
      </div>
    </div>
  );
}
