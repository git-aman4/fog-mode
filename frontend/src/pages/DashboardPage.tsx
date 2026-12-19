import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, RefreshCw, WifiOff } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import type { AlternativeOption } from '../api/types';
import { AlternativesPanel } from '../components/AlternativesPanel';
import { BufferUncertaintyBar } from '../components/BufferUncertaintyBar';
import { PlatformSensitivityCard } from '../components/PlatformSensitivityCard';
import { ReplayControlBar } from '../components/ReplayControlBar';
import { SemaphoreSignal } from '../components/SemaphoreSignal';
import { ErrorBanner, LoadingCard } from '../components/StateFeedback';
import { StatusPill } from '../components/StatusPill';
import { useAssessment, useMeta, useStations } from '../hooks/useQueries';
import { formatIstTime, formatPct, formatSignedMin, formatStatusLabel } from '../utils/format';

export function DashboardPage({
  onToast,
}: {
  onToast: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}) {
  const { id } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const { data: stationsData } = useStations();
  const { data, isLoading, isError, error, refetch } = useAssessment(id);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['assessment', id] });
    qc.invalidateQueries({ queryKey: ['journeys'] });
    qc.invalidateQueries({ queryKey: ['alerts'] });
  };

  const stepMut = useMutation({
    mutationFn: () => api.stepReplay(id!, 1),
    onSuccess: (res) => {
      invalidate();
      if (res.alert_created) {
        onToast(`SNS Alert: ${formatStatusLabel(res.alert_created.event_type)}`, 'success');
      } else if (res.decision.action.startsWith('SUPPRESSED_')) {
        onToast(`Alert held (${formatStatusLabel(res.decision.action)})`, 'info');
      }
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) {
        invalidate();
        onToast('Synced with background EventBridge tick.', 'info');
        return;
      }
      onToast(e instanceof Error ? e.message : 'Step failed', 'error');
    },
  });

  const refreshMut = useMutation({
    mutationFn: () => api.refreshJourney(id!),
    onSuccess: () => {
      invalidate();
      onToast('Board refreshed.', 'info');
    },
  });

  const autoMut = useMutation({
    mutationFn: (enabled: boolean) => api.setAutoplay(id!, enabled),
    onSuccess: (res) => {
      invalidate();
      onToast(
        res.journey.autoplay
          ? 'Auto-Play on (EventBridge ticks 1/min in AWS).'
          : 'Auto-Play paused.',
        'info',
      );
    },
  });

  const weatherMut = useMutation({
    mutationFn: (mode: 'preset' | 'live') => api.setWeatherMode(id!, mode),
    onSuccess: (res) => {
      invalidate();
      onToast(
        res.journey.weather_mode === 'live'
          ? `Live weather active (${res.assessment.weather.source}).`
          : 'Scenario fog preset restored.',
        'info',
      );
    },
    onError: (e) => onToast(e instanceof Error ? e.message : 'Weather toggle failed', 'error'),
  });

  const resetMut = useMutation({
    mutationFn: () => api.resetReplay(id!),
    onSuccess: () => {
      invalidate();
      onToast('Tape reset to 01.', 'info');
    },
  });

  const switchScenarioMut = useMutation({
    mutationFn: (scenarioId: string) => api.loadReplay(scenarioId, false),
    onSuccess: (res) => {
      invalidate();
      navigate(`/journeys/${res.journey.journey_id}`);
    },
  });

  const applyMut = useMutation({
    mutationFn: (opt: AlternativeOption) => api.applyAlternative(id!, opt.option_id),
    onSuccess: (res, opt) => {
      invalidate();
      onToast(`Switched Leg 2 to ${opt.train_no} — status ${res.assessment.status}`, 'success');
    },
    onError: (e) => onToast(e instanceof Error ? e.message : 'Swap failed', 'error'),
  });

  if (isLoading) {
    return (
      <div className="stack-md">
        <LoadingCard lines={4} />
        <LoadingCard lines={3} />
      </div>
    );
  }

  if (isError && !data) {
    return (
      <ErrorBanner
        message={error instanceof Error ? error.message : 'Could not load journey.'}
        onRetry={() => refetch()}
      />
    );
  }

  if (!data) return null;

  const { journey, assessment, alternatives, alert_state: alertState, baseline_comparison: comp } =
    data;
  const leg1 = journey.legs[0];
  const leg2 = journey.legs[1];
  const lastLog = alertState.decision_log[alertState.decision_log.length - 1];
  const scenarioInfo = meta?.scenarios.find((s) => s.scenario_id === journey.scenario_id);
  const hubStation = stationsData?.stations.find((s) => s.code === journey.interchange_station);

  const isFoggy =
    assessment.weather.fog_label === 'FOG' || assessment.weather.fog_label === 'DENSE_FOG';
  const isDense = assessment.weather.fog_label === 'DENSE_FOG';
  const pfShifted = lastLog?.action === 'PLATFORM_SHIFT_AT_RISK';
  const weatherMode = journey.weather_mode ?? 'preset';

  const boardRiskColor =
    assessment.status === 'SAFE'
      ? '#4ade80'
      : assessment.status === 'WATCH'
        ? '#f5b83d'
        : assessment.status === 'HIGH_RISK'
          ? '#fb923c'
          : assessment.status === 'UNKNOWN'
            ? '#a6a192'
            : '#f87171';

  const verdictTone =
    lastLog?.action === 'SAFE' ||
    lastLog?.action === 'RECOVERED' ||
    lastLog?.action === 'ALTERNATIVE_APPLIED'
      ? 'tone-safe'
      : lastLog?.action === 'BLIND_SPOT' ||
          lastLog?.action === 'IN_APP_WATCH' ||
          lastLog?.action?.startsWith('SUPPRESSED_')
        ? 'tone-warn'
        : lastLog?.action === 'CRITICAL' ||
            lastLog?.action === 'MISSED' ||
            lastLog?.action === 'PLATFORM_SHIFT_AT_RISK' ||
            lastLog?.action === 'HIGH_RISK'
          ? 'tone-danger'
          : '';

  const signalDisplayStatus =
    lastLog?.action === 'BLIND_SPOT' ? 'BLIND_SPOT' : assessment.status;

  return (
    <div className="stack-md page-enter">
      {isError && (
        <div className="offline-banner" role="status">
          <WifiOff size={16} aria-hidden="true" />
          <span>
            Connection lost — showing last assessment from{' '}
            {formatIstTime(assessment.evaluated_at_utc)}.
          </span>
        </div>
      )}

      {/* BAND 1 + BAND 2: Signature Overhead Indian Railways LED Board + Tape Controller */}
      <section>
        <div className="departure-board">
          {isFoggy && <div className={`fog-veil ${isDense ? 'dense' : ''}`} aria-hidden="true" />}

          <div className="board-body">
            <div>
              <div className="board-route">
                <span>{journey.origin}</span>
                <span className="board-route-arrow" aria-hidden="true">
                  →
                </span>
                <span>{journey.interchange_station}</span>
                <span className="board-route-arrow" aria-hidden="true">
                  →
                </span>
                <span>{journey.destination}</span>
              </div>

              <div className="board-legs">
                <div className="board-leg-box">
                  <div className="row-between">
                    <span className="board-leg-no">{leg1.train_no}</span>
                    <span className="board-leg-pf">PF {assessment.transfer.pf_arr ?? '?'}</span>
                  </div>
                  <div
                    className="mono"
                    style={{ fontSize: 11.5, color: 'var(--board-muted)', marginTop: 4 }}
                  >
                    {leg1.from_station} → {leg1.to_station} · EXP{' '}
                    <span
                      key={`arr-${journey.replay_tick}-${assessment.uncertainty.mu_delay_min}`}
                      className="board-flap"
                      style={{ color: 'var(--board-chalk)', fontWeight: 600 }}
                    >
                      {formatIstTime(assessment.uncertainty.mu_arr_utc).replace(' IST', '')}{' '}
                      ({formatSignedMin(assessment.uncertainty.mu_delay_min)})
                    </span>
                  </div>
                </div>

                <ArrowRight size={16} color="#6b685a" className="board-leg-arrow" aria-hidden="true" />

                <div className="board-leg-box">
                  <div className="row-between">
                    <span className="board-leg-no">{leg2.train_no}</span>
                    <span
                      key={`pf2-${assessment.transfer.pf_dep}`}
                      className={`board-leg-pf board-flap ${pfShifted ? 'shifted' : ''}`}
                    >
                      PF {assessment.transfer.pf_dep ?? '?'}
                    </span>
                  </div>
                  <div
                    className="mono"
                    style={{ fontSize: 11.5, color: 'var(--board-muted)', marginTop: 4 }}
                  >
                    {leg2.from_station} → {leg2.to_station} · DEP{' '}
                    <span style={{ color: 'var(--board-chalk)', fontWeight: 600 }}>
                      {formatIstTime(leg2.sched_dep_utc).replace(' IST', '')}
                    </span>{' '}
                    · XFER {assessment.transfer.p50_min.toFixed(0)}M
                  </div>
                </div>
              </div>
            </div>

            {/* Right: 3-Aspect Semaphore Lamp + Giant Miss Risk */}
            <div className="board-signal-cluster">
              <SemaphoreSignal status={signalDisplayStatus} size="board" />
              <div className="stack-xs">
                <span
                  className="mono"
                  style={{
                    fontSize: 10,
                    letterSpacing: '0.08em',
                    color: 'var(--board-muted)',
                    textTransform: 'uppercase',
                  }}
                >
                  Miss Risk
                </span>
                <span
                  key={`pmiss-${journey.replay_tick}-${assessment.p_miss}`}
                  className="board-pmiss board-flap"
                  style={{ color: boardRiskColor }}
                >
                  {formatPct(assessment.p_miss)}
                </span>
                <span
                  className="mono"
                  style={{ fontSize: 11, fontWeight: 700, color: boardRiskColor }}
                >
                  {formatStatusLabel(signalDisplayStatus)}
                </span>
              </div>
            </div>
          </div>

          <div className="board-meta-strip">
            <span className="row-wrap" style={{ gap: '8px 16px' }}>
              <span>
                {assessment.weather.fog_label.replace('_', ' ')}
                {assessment.weather.visibility_m !== null ? (
                  <>
                    {' '}
                    <strong>{Math.round(assessment.weather.visibility_m)}M</strong>
                  </>
                ) : null}
              </span>
              <span>
                PING{' '}
                <strong>
                  {assessment.uncertainty.age_min !== null
                    ? `${assessment.uncertainty.age_min.toFixed(0)}M AGO`
                    : 'NONE'}
                </strong>{' '}
                ({formatStatusLabel(assessment.uncertainty.data_quality)})
              </span>
              {assessment.decision_countdown_min !== null && (
                <span>
                  BACKUP IN <strong>{assessment.decision_countdown_min.toFixed(0)}M</strong>
                </span>
              )}
              <span>
                EVAL <strong>{formatIstTime(assessment.evaluated_at_utc)}</strong>
              </span>
            </span>

            <span className="row-wrap" style={{ gap: 12 }}>
              {journey.scenario_id && (
                <button
                  type="button"
                  disabled={weatherMut.isPending}
                  onClick={() => weatherMut.mutate(weatherMode === 'live' ? 'preset' : 'live')}
                  className="board-toggle"
                  aria-label="Toggle live Open-Meteo weather"
                  title="Switch between deterministic scenario fog preset and live Open-Meteo visibility"
                >
                  {weatherMut.isPending
                    ? 'WX...'
                    : weatherMode === 'live'
                      ? `WX: LIVE (${assessment.weather.source === 'open-meteo' ? 'OPEN-METEO' : 'CLEAR'})`
                      : 'WX: PRESET FOG'}
                </button>
              )}
              {!journey.scenario_id && (
                <button
                  type="button"
                  onClick={() => refreshMut.mutate()}
                  disabled={refreshMut.isPending}
                  style={{
                    background: 'none',
                    border: 0,
                    cursor: 'pointer',
                    padding: 0,
                  }}
                  className="board-link"
                >
                  <RefreshCw size={12} aria-hidden="true" />
                  Refresh
                </button>
              )}
              <Link to={`/journeys/${journey.journey_id}/audit`} className="board-link">
                Compare vs Naive
                {comp ? ` (${comp.false_alarms_suppressed} quiet · ${comp.blind_spots_caught} gap)` : ''}
                <ArrowRight size={13} aria-hidden="true" />
              </Link>
            </span>
          </div>
        </div>

        {journey.scenario_id && scenarioInfo && (
          <ReplayControlBar
            scenarioId={journey.scenario_id}
            tick={journey.replay_tick}
            totalTicks={scenarioInfo.total_ticks}
            autoplay={journey.autoplay}
            stepping={stepMut.isPending}
            scenarios={meta?.scenarios ?? []}
            onStep={() => stepMut.mutate()}
            onToggleAutoplay={() => autoMut.mutate(!journey.autoplay)}
            onReset={() => resetMut.mutate()}
            onSwitchScenario={(sid) => switchScenarioMut.mutate(sid)}
          />
        )}
      </section>

      {/* Plain-English Dispatch Verdict */}
      {lastLog && (
        <section className={`verdict-strip ${verdictTone}`} aria-live="polite">
          <div className="stack-xs" style={{ gap: 3 }}>
            <span className="section-kicker">Dispatch Note</span>
            <p style={{ fontSize: 14, color: 'var(--ink)' }}>{lastLog.reason}</p>
          </div>
          <div className="row-wrap">
            <StatusPill status={lastLog.action} />
            {lastLog.send_sns && <span className="inline-badge inverted">SNS SENT</span>}
          </div>
        </section>
      )}

      {/* BAND 3: Engraved Vernier Margin Scale */}
      <section className="sheet stack-sm">
        <BufferUncertaintyBar assessment={assessment} />
        {assessment.leg2_delay_note && <p className="warning-note">{assessment.leg2_delay_note}</p>}
      </section>

      {/* BAND 4: Hairline 2-Column Split — Station Track Map | Backup Timetable */}
      <section className="board-split">
        <div className="board-split-pane">
          <PlatformSensitivityCard
            transfer={assessment.transfer}
            stationCode={journey.interchange_station}
            station={hubStation}
          />
        </div>

        <div className="board-split-pane">
          <AlternativesPanel
            alternatives={alternatives}
            countdownMin={assessment.decision_countdown_min}
            applyingId={applyMut.isPending ? (applyMut.variables?.option_id ?? null) : null}
            onApply={(opt) => applyMut.mutate(opt)}
          />
        </div>
      </section>
    </div>
  );
}
