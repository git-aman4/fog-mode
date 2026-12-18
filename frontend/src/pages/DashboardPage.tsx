import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Clock,
  CloudFog,
  GitCompare,
  RefreshCw,
  TrainFront,
  WifiOff,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { AlternativeOption } from '../api/types';
import { AlternativesPanel } from '../components/AlternativesPanel';
import { BufferUncertaintyBar } from '../components/BufferUncertaintyBar';
import { PlatformSensitivityCard } from '../components/PlatformSensitivityCard';
import { ReplayControlBar } from '../components/ReplayControlBar';
import { ErrorBanner, LoadingCard } from '../components/StateFeedback';
import { StatusPill } from '../components/StatusPill';
import { useAssessment, useMeta } from '../hooks/useQueries';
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
        onToast(`SNS Alert sent: ${formatStatusLabel(res.alert_created.event_type)}`, 'success');
      } else if (res.decision.action.startsWith('SUPPRESSED_')) {
        onToast(`Held alert (${formatStatusLabel(res.decision.action)})`, 'info');
      }
    },
    onError: (e) => onToast(e instanceof Error ? e.message : 'Step failed', 'error'),
  });

  const refreshMut = useMutation({
    mutationFn: () => api.refreshJourney(id!),
    onSuccess: () => {
      invalidate();
      onToast('Assessment refreshed.', 'info');
    },
  });

  const autoMut = useMutation({
    mutationFn: (enabled: boolean) => api.setAutoplay(id!, enabled),
    onSuccess: (res) => {
      invalidate();
      onToast(
        res.journey.autoplay
          ? 'Auto-Play enabled (EventBridge steps 1 tick/min in AWS).'
          : 'Auto-Play paused.',
        'info',
      );
    },
  });

  const resetMut = useMutation({
    mutationFn: () => api.resetReplay(id!),
    onSuccess: () => {
      invalidate();
      onToast('Replay reset to Tick 1.', 'info');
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
      onToast(
        `Switched Leg 2 to ${opt.train_no} — status is now ${res.assessment.status}!`,
        'success',
      );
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

  const pmissColor =
    assessment.status === 'SAFE'
      ? 'var(--status-safe)'
      : assessment.status === 'WATCH'
        ? 'var(--status-watch)'
        : assessment.status === 'HIGH_RISK'
          ? 'var(--status-high)'
          : assessment.status === 'UNKNOWN'
            ? 'var(--status-unknown)'
            : 'var(--status-critical)';

  return (
    <div className="stack-lg">
      {isError && (
        <div className="offline-banner" role="status">
          <WifiOff size={16} aria-hidden="true" />
          <span>
            Connection lost — showing last assessment from{' '}
            {formatIstTime(assessment.evaluated_at_utc)}.
          </span>
        </div>
      )}

      {/* Header card */}
      <section className="card stack-md">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 4 }}>
            <div className="row-wrap">
              <span className="route-code">
                {journey.origin} → {journey.interchange_station} → {journey.destination}
              </span>
              <StatusPill status={assessment.status} />
              <StatusPill status={assessment.uncertainty.data_quality} />
            </div>
            <p className="secondary" style={{ fontSize: 13 }}>
              {journey.label} · Last evaluated {formatIstTime(assessment.evaluated_at_utc)}
            </p>
          </div>

          <div style={{ textAlign: 'right' }}>
            <span className="stat-label" style={{ display: 'block' }}>
              Miss Risk
            </span>
            <span className="pmiss-big" style={{ color: pmissColor }}>
              {formatPct(assessment.p_miss)}
            </span>
          </div>
        </div>

        <div className="row-wrap">
          <span className="badge-chip">
            <CloudFog size={12} aria-hidden="true" />
            {assessment.weather.fog_label.replace('_', ' ')}
            {assessment.weather.visibility_m !== null
              ? ` (${Math.round(assessment.weather.visibility_m)}m)`
              : ''}
            {' · '}fog ×{assessment.weather.fog_factor.toFixed(1)}
          </span>
          {assessment.decision_countdown_min !== null && (
            <span className="badge-chip live">
              <Clock size={12} aria-hidden="true" />
              {assessment.decision_countdown_min.toFixed(0)}m to reliable backup
            </span>
          )}
          <Link to={`/journeys/${journey.journey_id}/audit`} className="btn btn-sm">
            <GitCompare size={14} aria-hidden="true" />
            Why Alerted?
            {comp && (
              <span className="mono muted">
                ({comp.false_alarms_suppressed} suppressed · {comp.blind_spots_caught} blind spot)
              </span>
            )}
          </Link>
          {!journey.scenario_id && (
            <button
              type="button"
              className="btn btn-sm"
              disabled={refreshMut.isPending}
              onClick={() => refreshMut.mutate()}
            >
              <RefreshCw size={13} aria-hidden="true" />
              Refresh
            </button>
          )}
        </div>

        {lastLog && (
          <div className="card-elevated row-between" style={{ gap: 10 }}>
            <div className="stack-sm" style={{ gap: 2 }}>
              <span className="stat-label">Latest Gate Decision</span>
              <span className="secondary" style={{ fontSize: 13 }}>
                {lastLog.reason}
              </span>
            </div>
            <div className="row-wrap">
              <StatusPill status={lastLog.action} />
              {lastLog.send_sns && <span className="badge-chip sim">SNS SENT</span>}
            </div>
          </div>
        )}
      </section>

      {/* Replay Bar */}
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

      {/* Hero Buffer Uncertainty SVG */}
      <section className="card stack-md">
        <BufferUncertaintyBar assessment={assessment} />
        <hr className="divider" />
        <p className="mono secondary" style={{ fontSize: 12 }}>
          {assessment.explanation}
        </p>
        {assessment.leg2_delay_note && (
          <p className="warning-note">{assessment.leg2_delay_note}</p>
        )}
      </section>

      {/* Two Leg Cards */}
      <section className="grid-2">
        <div className="card stack-sm">
          <div className="row-between">
            <span className="section-title">
              <TrainFront size={13} style={{ verticalAlign: -2, marginRight: 6 }} />
              Leg 1 · Incoming
            </span>
            <span className="badge-chip">PF {assessment.transfer.pf_arr ?? '?'}</span>
          </div>
          <div>
            <span className="mono" style={{ fontWeight: 700, fontSize: 16 }}>
              {leg1.train_no}
            </span>{' '}
            <span className="secondary">{leg1.train_name}</span>
          </div>
          <div className="row-between mono" style={{ fontSize: 13 }}>
            <span>
              {leg1.from_station} {formatIstTime(leg1.sched_dep_utc)}
            </span>
            <ArrowRight size={13} aria-hidden="true" />
            <span>
              {leg1.to_station} {formatIstTime(leg1.sched_arr_utc)}
            </span>
          </div>
          <div className="row-between" style={{ fontSize: 12 }}>
            <span className="muted">Expected arrival</span>
            <span className="mono" style={{ fontWeight: 600 }}>
              {formatIstTime(assessment.uncertainty.mu_arr_utc)} (
              {formatSignedMin(assessment.uncertainty.mu_delay_min)})
            </span>
          </div>
          <div className="row-between" style={{ fontSize: 12 }}>
            <span className="muted">Last valid ping age</span>
            <span className="mono">
              {assessment.uncertainty.age_min !== null
                ? `${assessment.uncertainty.age_min.toFixed(0)}m ago`
                : 'No ping yet'}
            </span>
          </div>
        </div>

        <div className="card stack-sm">
          <div className="row-between">
            <span className="section-title">
              <TrainFront size={13} style={{ verticalAlign: -2, marginRight: 6 }} />
              Leg 2 · Onward Home
            </span>
            <span className="badge-chip">PF {assessment.transfer.pf_dep ?? '?'}</span>
          </div>
          <div>
            <span className="mono" style={{ fontWeight: 700, fontSize: 16 }}>
              {leg2.train_no}
            </span>{' '}
            <span className="secondary">{leg2.train_name}</span>
          </div>
          <div className="row-between mono" style={{ fontSize: 13 }}>
            <span>
              {leg2.from_station} {formatIstTime(leg2.sched_dep_utc)}
            </span>
            <ArrowRight size={13} aria-hidden="true" />
            <span>
              {leg2.to_station} {formatIstTime(leg2.sched_arr_utc)}
            </span>
          </div>
          <div className="row-between" style={{ fontSize: 12 }}>
            <span className="muted">Typical transfer</span>
            <span className="mono">
              {assessment.transfer.p50_min.toFixed(1)}m (P90 {assessment.transfer.p90_min.toFixed(1)}m)
            </span>
          </div>
          <div className="row-between" style={{ fontSize: 12 }}>
            <span className="muted">Mobility profile</span>
            <span className="mono">×{assessment.transfer.mobility_mult.toFixed(2)}</span>
          </div>
        </div>
      </section>

      <PlatformSensitivityCard
        transfer={assessment.transfer}
        stationCode={journey.interchange_station}
      />

      <AlternativesPanel
        alternatives={alternatives}
        countdownMin={assessment.decision_countdown_min}
        applyingId={applyMut.isPending ? (applyMut.variables?.option_id ?? null) : null}
        onApply={(opt) => applyMut.mutate(opt)}
      />
    </div>
  );
}
