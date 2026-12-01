const API_BASE = '/api';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getHealth: () => request('/health'),
  getMetadata: () => request('/metadata'),
  getModelEvaluation: () => request('/model/evaluation'),
  getAnalytics: () => request('/dashboard/analytics'),

  predictNoShow: (payload) =>
    request('/predict', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getAppointments: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'All') {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/appointments${suffix}`);
  },

  createAppointment: (payload) =>
    request('/appointments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateAppointment: (id, payload) =>
    request(`/appointments/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  rescheduleAppointment: (id, payload) =>
    request(`/appointments/${id}/reschedule`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteAppointment: (id) =>
    request(`/appointments/${id}`, {
      method: 'DELETE',
    }),

  getReminders: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'All') {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/reminders${suffix}`);
  },

  sendReminder: (payload) =>
    request('/reminders', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  sendBulkHighRiskReminders: () =>
    request('/reminders/bulk-high-risk', {
      method: 'POST',
    }),

  acknowledgeReminder: (id, payload) =>
    request(`/reminders/${id}/acknowledge`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Smart Scheduling, Doctors & Waitlist
  getDoctors: (activeOnly = false) =>
    request(`/doctors?active_only=${activeOnly ? 'true' : 'false'}`),

  createDoctor: (payload) =>
    request('/doctors', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateDoctor: (id, payload) =>
    request(`/doctors/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  deleteDoctor: (id) =>
    request(`/doctors/${id}`, {
      method: 'DELETE',
    }),

  getWaitlist: (status = 'Waiting') =>
    request(`/waitlist?status=${encodeURIComponent(status)}`),

  createWaitlist: (payload) =>
    request('/waitlist', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteWaitlist: (id) =>
    request(`/waitlist/${id}`, {
      method: 'DELETE',
    }),

  getSlotGrid: (date, department = 'All') => {
    const qs = new URLSearchParams({ date });
    if (department && department !== 'All') qs.set('department', department);
    return request(`/scheduling/slots?${qs.toString()}`);
  },

  recommendSlots: (payload) =>
    request('/scheduling/recommend', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  bookSlot: (payload) =>
    request('/scheduling/book', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  optimizeWaitlist: (horizonDays = 5) =>
    request(`/scheduling/optimize-waitlist?horizon_days=${horizonDays}`, {
      method: 'POST',
    }),

  applyWaitlistOptimization: (assignments) =>
    request('/scheduling/optimize-waitlist/apply', {
      method: 'POST',
      body: JSON.stringify({ assignments }),
    }),

  getSchedulingAlerts: () => request('/scheduling/alerts'),

  dismissSchedulingAlert: (id) =>
    request(`/scheduling/alerts/${id}/dismiss`, {
      method: 'PATCH',
    }),

  resetSeed: () =>
    request('/admin/reset-seed', {
      method: 'POST',
    }),
};
