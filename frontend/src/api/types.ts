export interface Station {
  code: string;
  name: string;
  platforms: number;
  islands: number[][];
  has_elevator: boolean;
  lat: number;
  lon: number;
}

export interface TrainOption {
  train_no: string;
  train_name: string;
  from_station: string;
  to_station: string;
  service_date: string;
  sched_dep_utc: string;
  sched_arr_utc: string;
  platform: number | null;
  arrival_platform: number | null;
  duration_min: number;
  source: string;
}

export interface LegSnapshot {
  train_no: string;
  train_name: string;
  from_station: string;
  to_station: string;
  service_date: string;
  sched_dep_utc: string;
  sched_arr_utc: string;
  scheduled_platform: number | null;
}

export interface Journey {
  journey_id: string;
  label: string;
  origin: string;
  interchange_station: string;
  destination: string;
  service_date: string;
  passenger_profile: string;
  extra_cushion_min: number;
  legs: LegSnapshot[];
  status: string;
  p_miss: number;
  data_quality: string;
  scenario_id: string | null;
  data_mode?: 'live' | 'sample';
  weather_mode?: 'preset' | 'live';
  replay_tick: number;
  autoplay: boolean;
  notify_email: string | null;
  created_at_utc: string;
  updated_at_utc: string;
  next_eval_at_utc: string;
}

export interface WeatherReading {
  station_code: string;
  visibility_m: number | null;
  weather_code: number | null;
  fog_factor: number;
  fog_label: string;
  fob_addon_min: number;
  source: string;
  observed_at_utc: string;
}

export interface UncertaintyResult {
  mu_delay_min: number;
  mu_arr_utc: string;
  sigma_arr_min: number;
  age_min: number | null;
  drift_slope_per_min: number;
  drift_proj_min: number;
  data_quality: string;
  suspect_spike: boolean;
  last_valid_obs_utc: string | null;
  last_raw_obs_utc: string | null;
  last_valid_platform: number | null;
  any_cancelled: boolean;
  fog_factor: number;
  fog_label: string;
}

export interface TransferSensitivity {
  same_pf_min: number;
  same_pf_sigma: number;
  same_pf_pmiss: number | null;
  cross_fob_min: number;
  cross_fob_sigma: number;
  cross_fob_pmiss: number | null;
  shift_warning: string | null;
}

export interface TransferResult {
  pf_arr: number | null;
  pf_dep: number | null;
  relation: string;
  island_gap: number | null;
  base_min: number;
  mobility_mult: number;
  fob_addon_min: number;
  elevator_penalty_min: number;
  extra_cushion_min: number;
  mu_xfer_min: number;
  sigma_xfer_min: number;
  p50_min: number;
  p90_min: number;
  explanation: string;
  sensitivity: TransferSensitivity;
}

export interface RiskAssessment {
  status: string;
  p_miss: number;
  buffer_p10_min: number | null;
  buffer_p50_min: number | null;
  buffer_p90_min: number | null;
  leg2_delay_raw_min: number | null;
  leg2_delay_credited_min: number;
  leg2_delay_note: string | null;
  decision_countdown_min: number | null;
  explanation: string;
  uncertainty: UncertaintyResult;
  transfer: TransferResult;
  weather: WeatherReading;
  evaluated_at_utc: string;
}

export interface AlternativeOption {
  option_id: string;
  train_no: string;
  train_name: string;
  from_station: string;
  to_station: string;
  service_date: string;
  dep_utc: string;
  arr_utc: string;
  platform: number | null;
  p_catch: number;
  buffer_p50_min: number;
  buffer_p10_min: number;
  delay_min: number;
  extra_travel_min: number;
  tag: 'BEST_OPTION' | 'SAFEST' | 'FASTEST' | null;
  tight: boolean;
  reason: string;
}

export interface DecisionLogEntry {
  ts_utc: string;
  tick: number | null;
  action: string;
  send_sns: boolean;
  band: string;
  p_miss: number;
  data_quality: string;
  reason: string;
  naive_action: string | null;
}

export interface AlertState {
  journey_id: string;
  connection_index: number;
  last_band: string;
  pending_lower_count: number;
  last_alert_sent_at_utc: string | null;
  last_alert_band: string | null;
  last_pf_arr: number | null;
  last_pf_dep: number | null;
  blind_spot_sent: boolean;
  ever_alerted: boolean;
  decision_log: DecisionLogEntry[];
}

export interface AlertRecord {
  journey_id: string;
  sk_ts_id: string;
  alert_id: string;
  event_type: string;
  severity: string;
  station: string;
  p_miss: number;
  buffer_p50_min: number | null;
  buffer_p10_min: number | null;
  data_quality: string;
  message: string;
  sns_message_id: string;
  acknowledged_at_utc: string | null;
  resolved_at_utc: string | null;
  is_simulated: boolean;
  created_at_utc: string;
}

export interface BaselineTick {
  tick: number;
  ts_utc: string;
  delay_min: number | null;
  age_min: number | null;
  pf_arr: number | null;
  pf_dep: number | null;
  fogmode_action: string;
  fogmode_send_sns: boolean;
  fogmode_band: string;
  fogmode_pmiss: number;
  fogmode_reason: string;
  data_quality: string;
  naive_action: string;
  naive_buffer_min: number | null;
  note: string;
  top_alt_train_no: string | null;
}

export interface BaselineComparison {
  naive_alerts_sent: number;
  fogmode_alerts_sent: number;
  fogmode_risk_alerts_sent: number;
  false_alarms_suppressed: number;
  blind_spots_caught: number;
  platform_shifts_caught: number;
  lead_time_before_backup_min: number | null;
  ticks: BaselineTick[];
}

export interface ScenarioSummary {
  scenario_id: string;
  title: string;
  description: string;
  origin: string;
  interchange_station: string;
  destination: string;
  leg1_train_no: string;
  leg2_train_no: string;
  passenger_profile: string;
  extra_cushion_min: number;
  fog_visibility_m: number;
  total_ticks: number;
}

export interface MetaInfo {
  provider: string;
  is_simulated: boolean;
  live_enabled?: boolean;
  live_provider?: string | null;
  live_attribution?: string | null;
  timetable_source: string;
  weather_source: string;
  weather_attribution: string;
  thresholds: Record<string, number>;
  mobility_profiles: { id: string; label: string; multiplier: number }[];
  extra_cushions: number[];
  disclaimer: string;
  scenarios: ScenarioSummary[];
}

export interface HealthInfo {
  ok: boolean;
  version: string;
  storage_mode: string;
  region: string;
  now_utc: string;
  provider: string;
}

export interface AssessmentResponse {
  journey: Journey;
  assessment: RiskAssessment;
  alternatives: AlternativeOption[];
  alert_state: AlertState;
  baseline_comparison: BaselineComparison | null;
  alerts: AlertRecord[];
}
