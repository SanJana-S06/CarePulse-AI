import React from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  CalendarDays,
  Cpu,
  LayoutDashboard,
  ShieldCheck,
  UserRound,
} from 'lucide-react';

const ADMIN_TABS = [
  { id: 'overview', label: 'Overview & Revenue', icon: LayoutDashboard },
  { id: 'appointments', label: 'Appointments CRUD', icon: CalendarDays },
  { id: 'predictor', label: 'Live Risk Predictor', icon: Activity },
  { id: 'model', label: 'Model Performance', icon: Cpu },
  { id: 'reminders', label: 'Reminders Center', icon: Bell },
];

export default function Navbar({
  portalMode,
  setPortalMode,
  activeTab,
  setActiveTab,
  unreadReminders,
  health,
}) {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-icon">
              <BarChart3 size={20} />
            </div>
            <div>
              <div className="brand-title">CarePulse AI</div>
              <div className="brand-sub">
                Hospital Revenue Optimization &amp; Patient Engagement Platform
              </div>
            </div>
          </div>

          <div className="topbar-controls">
            {health && (
              <span className="model-pill">
                ML Active: {health.model_name} (ROC-AUC {Number(health.model_roc_auc).toFixed(4)})
              </span>
            )}
            <div className="mode-switch" role="group" aria-label="Portal Mode">
              <button
                type="button"
                className={`mode-btn ${portalMode === 'admin' ? 'active' : ''}`}
                onClick={() => setPortalMode('admin')}
              >
                <ShieldCheck size={15} />
                Hospital Admin
              </button>
              <button
                type="button"
                className={`mode-btn ${portalMode === 'patient' ? 'active' : ''}`}
                onClick={() => setPortalMode('patient')}
              >
                <UserRound size={15} />
                Patient Portal
              </button>
            </div>
          </div>
        </div>
      </header>

      {portalMode === 'admin' && (
        <nav className="subnav">
          <div className="subnav-inner">
            {ADMIN_TABS.map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  type="button"
                  className={`tab-btn ${activeTab === tab.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(tab.id)}
                >
                  <Icon size={16} />
                  {tab.label}
                  {tab.id === 'reminders' && unreadReminders > 0 && (
                    <span className="badge-count">{unreadReminders}</span>
                  )}
                </button>
              );
            })}
          </div>
        </nav>
      )}
    </>
  );
}
