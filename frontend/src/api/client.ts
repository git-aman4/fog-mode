import type {
  AlertRecord,
  AlternativeOption,
  AssessmentResponse,
  BaselineComparison,
  HealthInfo,
  Journey,
  MetaInfo,
  RiskAssessment,
  Station,
  TrainOption,
} from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = 'API_ERROR') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  const text = await res.text();
  const data = text ? (JSON.parse(text) as Record<string, unknown>) : {};
  if (!res.ok) {
    const errObj = data.error as { code?: string; message?: string } | undefined;
    throw new ApiError(
      errObj?.message ?? `Request failed (${res.status})`,
      res.status,
      errObj?.code ?? 'API_ERROR',
    );
  }
  return data as T;
}

export const api = {
  health: () => request<HealthInfo>('/api/health'),
  meta: () => request<MetaInfo>('/api/meta'),
  stations: () => request<{ source: string; stations: Station[] }>('/api/stations'),
  searchTrains: (from: string, to: string, date: string) =>
    request<{ trains: TrainOption[] }>(
      `/api/trains/search?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&date=${encodeURIComponent(date)}`,
    ),
  listJourneys: () => request<{ journeys: Journey[] }>('/api/journeys'),
  createJourney: (payload: {
    label?: string;
    service_date: string;
    origin: string;
    interchange_station: string;
    destination: string;
    leg1_train_no: string;
    leg2_train_no: string;
    passenger_profile: string;
    extra_cushion_min: number;
    notify_email?: string;
  }) =>
    request<{ journey: Journey; assessment: RiskAssessment; alternatives: AlternativeOption[] }>(
      '/api/journeys',
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  deleteJourney: (id: string) =>
    request<{ deleted: boolean; journey_id: string }>(`/api/journeys/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  getAssessment: (id: string) =>
    request<AssessmentResponse>(`/api/journeys/${encodeURIComponent(id)}/assessment`),
  applyAlternative: (journeyId: string, optionId: string) =>
    request<{
      journey: Journey;
      assessment: RiskAssessment;
      alternatives: AlternativeOption[];
      resolved_alerts_count: number;
    }>(`/api/journeys/${encodeURIComponent(journeyId)}/alternatives/${encodeURIComponent(optionId)}/apply`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),
  refreshJourney: (id: string) =>
    request<{ journey: Journey; assessment: RiskAssessment; decision: { action: string; reason: string } }>(
      `/api/journeys/${encodeURIComponent(id)}/refresh`,
      { method: 'POST', body: JSON.stringify({}) },
    ),
  loadReplay: (scenarioId: string, autoplay = false) =>
    request<{
      journey: Journey;
      assessment: RiskAssessment;
      alternatives: AlternativeOption[];
      baseline_comparison: BaselineComparison | null;
      total_ticks: number;
    }>('/api/replay/load', {
      method: 'POST',
      body: JSON.stringify({ scenario_id: scenarioId, autoplay }),
    }),
  stepReplay: (id: string, count = 1) =>
    request<{
      journey: Journey;
      assessment: RiskAssessment;
      decision: { action: string; send_sns: boolean; reason: string };
      alert_created: AlertRecord | null;
      baseline_comparison: BaselineComparison | null;
      has_more_ticks: boolean;
      total_ticks: number;
    }>(`/api/journeys/${encodeURIComponent(id)}/replay/step`, {
      method: 'POST',
      body: JSON.stringify({ count }),
    }),
  setAutoplay: (id: string, enabled: boolean) =>
    request<{ journey: Journey }>(`/api/journeys/${encodeURIComponent(id)}/replay/autoplay`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  setWeatherMode: (id: string, mode: 'preset' | 'live') =>
    request<{ journey: Journey; assessment: RiskAssessment; alternatives: AlternativeOption[] }>(
      `/api/journeys/${encodeURIComponent(id)}/weather-mode`,
      { method: 'POST', body: JSON.stringify({ mode }) },
    ),
  resetReplay: (id: string) =>
    request<{ journey: Journey; assessment: RiskAssessment; baseline_comparison: BaselineComparison | null }>(
      `/api/journeys/${encodeURIComponent(id)}/replay/reset`,
      { method: 'POST', body: JSON.stringify({}) },
    ),
  listAlerts: (unreadOnly = false) =>
    request<{ alerts: AlertRecord[]; unread_count: number }>(
      `/api/alerts?unread_only=${unreadOnly ? 'true' : 'false'}`,
    ),
  ackAlert: (journeyId: string, skTsId: string) =>
    request<{ alert: AlertRecord }>('/api/alerts/ack', {
      method: 'POST',
      body: JSON.stringify({ journey_id: journeyId, sk_ts_id: skTsId }),
    }),
  subscribeEmail: (email: string) =>
    request<{
      status: string;
      email: string;
      topic_configured: boolean;
      message: string;
    }>('/api/alerts/subscribe', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
};
