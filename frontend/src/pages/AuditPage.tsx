import { ArrowLeft } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { BaselineTimelineStrip } from '../components/BaselineTimelineStrip';
import { EmptyState, ErrorBanner, LoadingCard } from '../components/StateFeedback';
import { StatusPill } from '../components/StatusPill';
import { useAssessment } from '../hooks/useQueries';
import { formatIstTime, formatPct, formatSignedMin, formatStatusLabel } from '../utils/format';

export function AuditPage() {
  const { id } = useParams();
  const { data, isLoading, isError, error } = useAssessment(id);
  const [selectedTick, setSelectedTick] = useState<number | null>(null);

  useEffect(() => {
    const ticks = data?.baseline_comparison?.ticks ?? [];
    if (ticks.length > 0 && selectedTick === null) {
      setSelectedTick(ticks[ticks.length - 1].tick);
    }
  }, [data, selectedTick]);

  if (isLoading) return <LoadingCard lines={5} />;
  if (isError && !data) {
    return <ErrorBanner message={error instanceof Error ? error.message : 'Failed to load audit.'} />;
  }
  if (!data) return null;

  const { journey, alert_state: alertState, baseline_comparison: comp } = data;
  const activeTick = comp?.ticks.find((t) => t.tick === selectedTick) ?? null;

  return (
    <div className="stack-lg">
      <div className="row-between">
        <div className="stack-sm" style={{ gap: 4 }}>
          <Link to={`/journeys/${journey.journey_id}`} className="btn btn-sm btn-ghost" style={{ width: 'fit-content' }}>
            <ArrowLeft size={14} aria-hidden="true" />
            Back to Dashboard
          </Link>
          <h1 className="hero-title" style={{ fontSize: 24 }}>
            Why Alerted? — Fog Mode vs Naive Baseline
          </h1>
          <p className="secondary" style={{ fontSize: 13 }}>
            Every alert decision is deterministic and auditable. Compare Fog Mode against a fixed
            15-min transfer + binary 10-min stale rule over the exact same observation history.
          </p>
        </div>
      </div>

      {!comp ? (
        <EmptyState
          title="No replay baseline for this custom trip"
          description="Launch the Fog Night Demo from the Planner to inspect tick-by-tick side-by-side comparison against the naive baseline."
        />
      ) : (
        <>
          <section className="grid-4">
            <div className="card stack-sm" style={{ gap: 4 }}>
              <span className="stat-label">False Alarms Suppressed</span>
              <span className="stat-value" style={{ color: 'var(--status-safe)' }}>
                {comp.false_alarms_suppressed}
              </span>
              <span className="muted" style={{ fontSize: 11 }}>
                Glitches &amp; flaps kept quiet
              </span>
            </div>
            <div className="card stack-sm" style={{ gap: 4 }}>
              <span className="stat-label">Blind Spots Caught</span>
              <span className="stat-value" style={{ color: 'var(--status-blind)' }}>
                {comp.blind_spots_caught}
              </span>
              <span className="muted" style={{ fontSize: 11 }}>
                Naive went silently stale
              </span>
            </div>
            <div className="card stack-sm" style={{ gap: 4 }}>
              <span className="stat-label">Platform Shifts Caught</span>
              <span className="stat-value" style={{ color: 'var(--status-critical)' }}>
                {comp.platform_shifts_caught}
              </span>
              <span className="muted" style={{ fontSize: 11 }}>
                Bypassed cooldown immediately
              </span>
            </div>
            <div className="card stack-sm" style={{ gap: 4 }}>
              <span className="stat-label">SNS vs Naive Alerts</span>
              <span className="stat-value" style={{ color: 'var(--accent-frost)' }}>
                {comp.fogmode_risk_alerts_sent}
                <span className="muted" style={{ fontSize: 16 }}>
                  {' '}/ {comp.naive_alerts_sent}
                </span>
              </span>
              <span className="muted" style={{ fontSize: 11 }}>
                Actionable SNS vs naive spam
              </span>
            </div>
          </section>

          <section className="card stack-md">
            <div className="row-between">
              <h2 className="section-title">Tick-by-Tick Timeline (Click any tick)</h2>
              {comp.lead_time_before_backup_min !== null && (
                <span className="badge-chip live">
                  First warning {comp.lead_time_before_backup_min.toFixed(0)}m before backup
                </span>
              )}
            </div>

            <BaselineTimelineStrip
              ticks={comp.ticks}
              selectedTick={selectedTick}
              onSelectTick={setSelectedTick}
            />

            {activeTick && (
              <div className="grid-2">
                <div className="card-elevated stack-sm">
                  <div className="row-between">
                    <span className="mono" style={{ fontWeight: 700 }}>
                      Tick {activeTick.tick} · Fog Mode
                    </span>
                    <StatusPill status={activeTick.fogmode_action} />
                  </div>
                  <p className="secondary" style={{ fontSize: 13 }}>
                    {activeTick.fogmode_reason}
                  </p>
                  <div className="row-wrap mono muted" style={{ fontSize: 11 }}>
                    <span>
                      delay: {activeTick.delay_min !== null ? `+${activeTick.delay_min}m` : 'SILENT'}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>age: {activeTick.age_min !== null ? `${activeTick.age_min}m` : '--'}</span>
                    <span aria-hidden="true">·</span>
                    <span>
                      PF {activeTick.pf_arr ?? '?'}→{activeTick.pf_dep ?? '?'}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>P(miss) {formatPct(activeTick.fogmode_pmiss)}</span>
                  </div>
                </div>

                <div className="card-elevated stack-sm">
                  <div className="row-between">
                    <span className="mono" style={{ fontWeight: 700 }}>
                      Naive Fixed-Threshold
                    </span>
                    <StatusPill
                      status={
                        activeTick.naive_action === 'STALE_SILENT'
                          ? 'DARK'
                          : activeTick.naive_action === 'NAIVE_QUIET'
                            ? 'SAFE'
                            : 'CRITICAL'
                      }
                    />
                  </div>
                  <p className="secondary" style={{ fontSize: 13 }}>
                    {activeTick.naive_action === 'STALE_SILENT'
                      ? 'Dropped into binary STALE (>10m) — zero warning sent to passenger.'
                      : activeTick.naive_action === 'NAIVE_ALERT' ||
                          activeTick.naive_action === 'NAIVE_MISSED'
                        ? `Fired alert immediately (naive buffer ${formatSignedMin(activeTick.naive_buffer_min)}, ignores platforms & glitches).`
                        : `Quiet (naive buffer ${formatSignedMin(activeTick.naive_buffer_min)}).`}
                  </p>
                  <span className="muted" style={{ fontSize: 11 }}>
                    Scenario context: {activeTick.note}
                  </span>
                </div>
              </div>
            )}
          </section>
        </>
      )}

      <section className="card stack-md">
        <h2 className="section-title">Persisted Decision Audit Log</h2>
        <div className="audit-table-wrap">
          <table className="audit-table">
            <thead>
              <tr>
                <th className="nowrap">Time (IST)</th>
                <th>Tick</th>
                <th>Action</th>
                <th>SNS</th>
                <th>P(miss)</th>
                <th className="nowrap">Data Quality</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {[...alertState.decision_log].reverse().map((entry, idx) => (
                <tr key={`${entry.ts_utc}-${idx}`}>
                  <td className="mono nowrap">{formatIstTime(entry.ts_utc)}</td>
                  <td className="mono">{entry.tick ?? '-'}</td>
                  <td>
                    <StatusPill status={entry.action} />
                  </td>
                  <td className="mono">{entry.send_sns ? 'SENT' : 'held'}</td>
                  <td className="mono">{formatPct(entry.p_miss)}</td>
                  <td className="mono muted nowrap">{formatStatusLabel(entry.data_quality)}</td>
                  <td className="secondary">{entry.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
