import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { AlternativeOption, BaselineTick, RiskAssessment, Station } from '../api/types';
import { AlternativesPanel } from '../components/AlternativesPanel';
import { BaselineTimelineStrip } from '../components/BaselineTimelineStrip';
import { BufferUncertaintyBar } from '../components/BufferUncertaintyBar';
import { PlatformMapSvg } from '../components/PlatformMapSvg';
import { SemaphoreSignal } from '../components/SemaphoreSignal';
import { StatusPill } from '../components/StatusPill';

const sampleAssessment: RiskAssessment = {
  status: 'WATCH',
  p_miss: 0.26,
  buffer_p10_min: -2.8,
  buffer_p50_min: 2.9,
  buffer_p90_min: 8.6,
  leg2_delay_raw_min: null,
  leg2_delay_credited_min: 0,
  leg2_delay_note: null,
  decision_countdown_min: 70,
  explanation: '48m gap - 37m delay - 8.1m transfer = +2.9m buffer',
  evaluated_at_utc: '2026-12-19T23:06:00Z',
  uncertainty: {
    mu_delay_min: 37,
    mu_arr_utc: '2026-12-19T23:37:00Z',
    sigma_arr_min: 4.0,
    age_min: 0,
    drift_slope_per_min: 0.35,
    drift_proj_min: 0,
    data_quality: 'LIVE_FRESH',
    suspect_spike: false,
    last_valid_obs_utc: '2026-12-19T23:06:00Z',
    last_raw_obs_utc: '2026-12-19T23:06:00Z',
    last_valid_platform: 4,
    any_cancelled: false,
    fog_factor: 2.0,
    fog_label: 'DENSE_FOG',
  },
  transfer: {
    pf_arr: 4,
    pf_dep: 5,
    relation: 'SAME_ISLAND',
    island_gap: 0,
    base_min: 4.5,
    mobility_mult: 1.35,
    fob_addon_min: 2.0,
    elevator_penalty_min: 0,
    extra_cushion_min: 0,
    mu_xfer_min: 8.08,
    sigma_xfer_min: 2.03,
    p50_min: 8.08,
    p90_min: 10.68,
    explanation: 'Same island transfer',
    sensitivity: {
      same_pf_min: 5.38,
      same_pf_sigma: 1.35,
      same_pf_pmiss: 0.05,
      cross_fob_min: 21.55,
      cross_fob_sigma: 4.73,
      cross_fob_pmiss: 0.96,
      shift_warning: 'Shifts to 96% miss risk if moved across FOB.',
    },
  },
  weather: {
    station_code: 'CNB',
    visibility_m: 180,
    weather_code: 48,
    fog_factor: 2.0,
    fog_label: 'DENSE_FOG',
    fob_addon_min: 4.0,
    source: 'scenario-preset',
    observed_at_utc: '2026-12-19T23:06:00Z',
  },
};

const sampleCnb: Station = {
  code: 'CNB',
  name: 'Kanpur Central',
  platforms: 10,
  islands: [[1], [2, 3], [4, 5], [6, 7], [8, 9], [10]],
  has_elevator: true,
  lat: 26.4539,
  lon: 80.3509,
};

describe('Fog Mode UI components', () => {
  it('renders readable StatusPill labels', () => {
    render(<StatusPill status="PLATFORM_SHIFT_AT_RISK" />);
    expect(screen.getByText('PLATFORM SHIFT AT RISK')).toBeInTheDocument();
  });

  it('renders BufferUncertaintyBar with accessible summary and collapsible math', () => {
    render(<BufferUncertaintyBar assessment={sampleAssessment} />);
    const svg = screen.getByRole('img');
    expect(svg.getAttribute('aria-label')).toContain('P50 +2.9m');
    expect(svg.getAttribute('aria-label')).toContain('shifted across FOB');
    expect(screen.getByText('Show calculation details')).toBeInTheDocument();
  });

  it('renders data-driven PlatformMapSvg showing cross-FOB crossing', () => {
    render(
      <PlatformMapSvg station={sampleCnb} pfArr={4} pfDep={10} relation="FAR_CROSS_FOB" />,
    );
    const svg = screen.getByRole('img');
    expect(svg.getAttribute('aria-label')).toContain('Requires crossing foot-overbridge');
    expect(screen.getByText('FAR FOB')).toBeInTheDocument();
    expect(screen.getByText('LIFT ACCESS')).toBeInTheDocument();
  });

  it('renders SemaphoreSignal aspect label', () => {
    render(<SemaphoreSignal status="BLIND_SPOT" size="board" />);
    expect(screen.getByRole('img').getAttribute('aria-label')).toContain('BLIND SPOT');
  });

  it('fires onApply when user clicks Switch on backup train', () => {
    const onApply = vi.fn();
    const opt: AlternativeOption = {
      option_id: '12562S:2026-12-19',
      train_no: '12562S',
      train_name: 'Swatantra Morning Sample',
      from_station: 'CNB',
      to_station: 'BSB',
      service_date: '2026-12-19',
      dep_utc: '2026-12-20T00:40:00Z',
      arr_utc: '2026-12-20T05:35:00Z',
      platform: 2,
      p_catch: 0.99,
      buffer_p50_min: 47,
      buffer_p10_min: 39,
      delay_min: 0,
      extra_travel_min: 50,
      tag: 'BEST_OPTION',
      tight: false,
      reason: 'PF 2',
    };
    render(
      <AlternativesPanel alternatives={[opt]} countdownMin={70} applyingId={null} onApply={onApply} />,
    );
    fireEvent.click(screen.getByRole('button', { name: /Switch/i }));
    expect(onApply).toHaveBeenCalledWith(opt);
  });

  it('calls onSelectTick when clicking a tick in BaselineTimelineStrip', () => {
    const onSelect = vi.fn();
    const ticks: BaselineTick[] = [
      {
        tick: 3,
        ts_utc: '2026-12-19T22:45:00Z',
        delay_min: 52,
        age_min: 0,
        pf_arr: 4,
        pf_dep: 5,
        fogmode_action: 'SUPPRESSED_NOISE',
        fogmode_send_sns: false,
        fogmode_band: 'SAFE',
        fogmode_pmiss: 0.01,
        fogmode_reason: 'Glitch suppressed',
        data_quality: 'SUSPECT_SPIKE',
        naive_action: 'NAIVE_MISSED',
        naive_buffer_min: -19,
        note: 'Glitch spike',
        top_alt_train_no: '12562S',
      },
      {
        tick: 7,
        ts_utc: '2026-12-19T23:26:00Z',
        delay_min: null,
        age_min: 20,
        pf_arr: 4,
        pf_dep: 5,
        fogmode_action: 'BLIND_SPOT',
        fogmode_send_sns: true,
        fogmode_band: 'HIGH_RISK',
        fogmode_pmiss: 0.61,
        fogmode_reason: 'Silent gap',
        data_quality: 'PATCHY_GAP',
        naive_action: 'STALE_SILENT',
        naive_buffer_min: null,
        note: 'Blackout',
        top_alt_train_no: '12562S',
      },
    ];
    render(<BaselineTimelineStrip ticks={ticks} selectedTick={3} onSelectTick={onSelect} />);
    fireEvent.click(screen.getByRole('button', { name: /Tick 7: Fog Mode BLIND_SPOT/i }));
    expect(onSelect).toHaveBeenCalledWith(7);
  });
});
