import React from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  CalendarClock,
  CalendarDays,
  Cpu,
  LayoutDashboard,
  ShieldCheck,
  UserRound,
} from 'lucide-react';

const SECTIONS = [
  {
    label: 'Operations',
    items: [
      { id: 'overview', label: 'Overview', icon: LayoutDashboard },
      { id: 'scheduler', label: 'Smart Scheduler', icon: CalendarClock },
      { id: 'appointments', label: 'Appointments', icon: CalendarDays },
    ],
  },
  {
    label: 'ML Intelligence',
    items: [
      { id: 'predictor', label: 'Risk & SHAP Lab', icon: Activity },
      { id: 'model', label: 'Model & Calibration', icon: Cpu },
    ],
  },
  {
    label: 'Engagement',
    items: [{ id: 'reminders', label: 'Reminders', icon: Bell }],
  },
];

export function Sidebar({
  activeTab,
  setActiveTab,
  unreadReminders,
  overbookingAlertsCount,
  health,
}) {
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-mark">
          <BarChart3 size={18} />
        </div>
        <div>
          <div className="brand-title">CarePulse AI</div>
          <div className="brand-tag">OPD Revenue &amp; ML</div>
        </div>
      </div>

      <div className="sidebar-nav">
        {SECTIONS.map((sec) => (
          <div key={sec.label}>
            <div className="nav-section-label">{sec.label}</div>
            <div className="nav-list">
              {sec.items.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
                    onClick={() => setActiveTab(item.id)}
                  >
                    <span className="nav-item-left">
                      <Icon size={16} />
                      <span>{item.label}</span>
                    </span>
                    {item.id === 'reminders' && unreadReminders > 0 && (
                      <span className="nav-pill">{unreadReminders}</span>
                    )}
                    {item.id === 'scheduler' && overbookingAlertsCount > 0 && (
                      <span className="nav-pill amber">{overbookingAlertsCount}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <div className="sidebar-footer">
        {health && (
          <div className="model-chip">
            <strong>{health.model_name}</strong>
            <span className="tabular">
              ROC-AUC {Number(health.model_roc_auc).toFixed(4)}
            </span>
          </div>
        )}
      </div>
    </aside>
  );
}

export default function UtilityBar({
  portalMode,
  setPortalMode,
  activeTitle,
  unreadReminders,
  onOpenReminders,
}) {
  return (
    <header className="utility-bar">
      <div className="utility-left">
        {portalMode === 'patient' && (
          <div className="brand-mark" style={{ width: 28, height: 28 }}>
            <BarChart3 size={15} />
          </div>
        )}
        <span className="utility-title">
          {portalMode === 'patient' ? 'CarePulse Patient Portal' : activeTitle}
        </span>
      </div>

      <div className="utility-right">
        {portalMode === 'admin' && unreadReminders > 0 && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={onOpenReminders}
            title="Unread patient reminders"
          >
            <Bell size={14} color="#e11d48" />
            <span className="tabular">{unreadReminders} Pending</span>
          </button>
        )}

        <div className="portal-switch" role="group" aria-label="Portal Mode">
          <button
            type="button"
            className={`portal-switch-btn ${portalMode === 'admin' ? 'active' : ''}`}
            onClick={() => setPortalMode('admin')}
          >
            <ShieldCheck size={14} />
            Admin
          </button>
          <button
            type="button"
            className={`portal-switch-btn ${portalMode === 'patient' ? 'active' : ''}`}
            onClick={() => setPortalMode('patient')}
          >
            <UserRound size={14} />
            Patient
          </button>
        </div>
      </div>
    </header>
  );
}
