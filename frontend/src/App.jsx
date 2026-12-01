import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import Navbar from './components/Navbar';
import AdminDashboard from './components/AdminDashboard';
import AppointmentsManager from './components/AppointmentsManager';
import RiskPredictor from './components/RiskPredictor';
import ModelPerformance from './components/ModelPerformance';
import RemindersCenter from './components/RemindersCenter';
import PatientPortal from './components/PatientPortal';

export default function App() {
  const [portalMode, setPortalMode] = useState('admin');
  const [activeTab, setActiveTab] = useState('overview');
  const [health, setHealth] = useState(null);
  const [metadata, setMetadata] = useState(null);
  const [evaluation, setEvaluation] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [appointments, setAppointments] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [error, setError] = useState(null);

  const refreshLiveState = useCallback(async () => {
    try {
      const [analyticsRes, apptsRes, remRes] = await Promise.all([
        api.getAnalytics(),
        api.getAppointments({ limit: 250 }),
        api.getReminders(),
      ]);
      setAnalytics(analyticsRes);
      setAppointments(apptsRes.items || []);
      setReminders(remRes.items || []);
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
        setError(
          `Backend unreachable (${err.message}). Make sure FastAPI is running on port 8000.`
        );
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

  const unreadReminders = analytics?.kpis?.unread_reminders || 0;

  return (
    <div className="app-shell">
      <Navbar
        portalMode={portalMode}
        setPortalMode={setPortalMode}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        unreadReminders={unreadReminders}
        health={health}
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
                onNavigate={setActiveTab}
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
  );
}
