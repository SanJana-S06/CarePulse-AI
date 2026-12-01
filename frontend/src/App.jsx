import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import UtilityBar, { Sidebar } from './components/Navbar';
import AdminDashboard from './components/AdminDashboard';
import SmartScheduler from './components/SmartScheduler';
import AppointmentsManager from './components/AppointmentsManager';
import RiskPredictor from './components/RiskPredictor';
import ModelPerformance from './components/ModelPerformance';
import RemindersCenter from './components/RemindersCenter';
import PatientPortal from './components/PatientPortal';

const TAB_TITLES = {
  overview: 'Revenue & No-Show Command Center',
  scheduler: 'Smart OPD Scheduling & Overbooking',
  appointments: 'Appointment Operations',
  predictor: 'Live Risk & SHAP Explainability Lab',
  model: 'Model Tuning, Calibration & Thresholds',
  reminders: 'Patient Engagement & Reminders',
};

export default function App() {
  const [portalMode, setPortalMode] = useState('admin');
  const [activeTab, setActiveTab] = useState('overview');
  const [health, setHealth] = useState(null);
  const [metadata, setMetadata] = useState(null);
  const [evaluation, setEvaluation] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [appointments, setAppointments] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [waitlist, setWaitlist] = useState([]);
  const [error, setError] = useState(null);

  const refreshLiveState = useCallback(async () => {
    try {
      const [analyticsRes, apptsRes, remRes, docsRes, wlRes] = await Promise.all([
        api.getAnalytics(),
        api.getAppointments({ limit: 250 }),
        api.getReminders(),
        api.getDoctors(),
        api.getWaitlist('Waiting'),
      ]);
      setAnalytics(analyticsRes);
      setAppointments(apptsRes.items || []);
      setReminders(remRes.items || []);
      setDoctors(docsRes.items || []);
      setWaitlist(wlRes.items || []);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    async function boot() {
      try {
        const [h, m, ev] = await Promise.all([
          api.getHealth(),
          api.getMetadata(),
          api.getModelEvaluation(),
        ]);
        setHealth(h);
        setMetadata(m);
        setEvaluation(ev);
        await refreshLiveState();
      } catch (err) {
        setError(`Backend unreachable (${err.message})`);
      }
    }
    boot();
  }, [refreshLiveState]);

  const handleBulkRemind = async () => {
    const res = await api.sendBulkHighRiskReminders();
    await refreshLiveState();
    return res;
  };

  const handleResetSeed = async () => {
    const res = await api.resetSeed();
    await refreshLiveState();
    return res;
  };

  const handleDismissAlert = async (alertId) => {
    await api.dismissSchedulingAlert(alertId);
    await refreshLiveState();
  };

  const unreadReminders = analytics?.kpis?.unread_reminders || 0;
  const overbookingAlertsCount = analytics?.kpis?.active_overbooking_alerts || 0;

  return (
    <div className="layout-root">
      {portalMode === 'admin' && (
        <Sidebar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          unreadReminders={unreadReminders}
          overbookingAlertsCount={overbookingAlertsCount}
          health={health}
        />
      )}

      <div className="content-shell">
        <UtilityBar
          portalMode={portalMode}
          setPortalMode={setPortalMode}
          activeTitle={TAB_TITLES[activeTab] || 'CarePulse AI'}
          unreadReminders={unreadReminders}
          onOpenReminders={() => setActiveTab('reminders')}
        />

        <main className="main-container">
          {error && (
            <div className="alert alert-error">
              <span>{error}</span>
            </div>
          )}

          {portalMode === 'patient' ? (
            <PatientPortal
              analytics={analytics}
              metadata={metadata}
              onRefresh={refreshLiveState}
            />
          ) : (
            <>
              {activeTab === 'overview' && (
                <AdminDashboard
                  analytics={analytics}
                  onBulkRemind={handleBulkRemind}
                  onResetSeed={handleResetSeed}
                  onDismissAlert={handleDismissAlert}
                  onNavigate={setActiveTab}
                />
              )}
              {activeTab === 'scheduler' && (
                <SmartScheduler
                  metadata={metadata}
                  doctors={doctors}
                  waitlist={waitlist}
                  onRefresh={refreshLiveState}
                />
              )}
              {activeTab === 'appointments' && (
                <AppointmentsManager
                  appointments={appointments}
                  metadata={metadata}
                  onRefresh={refreshLiveState}
                />
              )}
              {activeTab === 'predictor' && (
                <RiskPredictor metadata={metadata} onBooked={refreshLiveState} />
              )}
              {activeTab === 'model' && <ModelPerformance evaluation={evaluation} />}
              {activeTab === 'reminders' && (
                <RemindersCenter reminders={reminders} onRefresh={refreshLiveState} />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
