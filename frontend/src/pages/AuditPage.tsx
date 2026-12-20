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
    return (
      <ErrorBanner message={error instanceof Error ? error.message : 'Failed to load audit.'} />
    );
  }
  if (!data) return null;

  const { journey, alert_state: alertState, baseline_comparison: comp } = data;
  const activeTick = comp?.ticks.find((t) => t.tick === selectedTick) ?? null;

  return (
    <div className="stack-lg page-enter">
      <div className="stack-xs">
        <Link
          to={`/journeys/${journey.journey_id}`}
          className="mono muted"
          style={{ fontSize: 11.5, display: 'inline-flex', alignItems: 'center', gap: 5 }}
        >
          <ArrowLeft size={13} aria-hidden="true" />
          BACK TO LIVE BOARD ({journey.origin} → {journey.interchange_station} →{' '}
          {journey.destination})
        </Link>
        <h1 className="page-title">Alert log: Fog Mode vs Naive</h1>
        <p className="secondary" style={{ fontSize: 14, maxWidth: 680 }}>
          Every tick is evaluated on prefix-only observation history (zero look-ahead bias) against
          a fixed 15-min transfer and binary 10-min stale cutoff.
        </p>
      </div>

      {!comp ? (
        <EmptyState
          title="No baseline tape for this custom trip"
          description="Load the Fog Night replay from the Timetable page to compare Fog Mode tick-by-tick against the naive fixed-threshold rule."
        />
      ) : (
        <>
          <section className="kpi-strip" aria-label="Comparison summary">
            <div className="kpi-cell">
              <div className="kpi-num" style={{ color: 'var(--signal-safe)' }}>
                {comp.false_alarms_suppressed}
              </div>
              <div className="kpi-label">False alarms silenced</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-num" style={{ color: 'var(--signal-warn)' }}>
                {comp.blind_spots_caught}
              </div>
              <div className="kpi-label">Blind spots caught</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-num" style={{ color: 'var(--signal-danger)' }}>
                {comp.platform_shifts_caught}
              </div>
              <div className="kpi-label">Platform shifts caught</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-num">
                {comp.fogmode_risk_alerts_sent}
                <span className="muted" style={{ fontSize: 22 }}>
                  {' '}
                  / {comp.naive_alerts_sent}
                </span>
              </div>
              <div className="kpi-label">Alerts sent vs naive</div>
            </div>
          </section>

          <section className="sheet stack-md">
            <div className="row-between">
              <span className="section-kicker">Signal-Box Timeline Tape (Click Any Tick)</span>
              {comp.lead_time_before_backup_min !== null && (
                <span className="inline-badge">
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
              <div className="board-split">
                <div className="board-split-pane stack-xs">
                  <div className="row-between">
                    <span className="mono" style={{ fontWeight: 700, fontSize: 13 }}>
                      T{activeTick.tick} · FOG MODE
                    </span>
                    <StatusPill status={activeTick.fogmode_action} />
                  </div>
                  <p className="secondary" style={{ fontSize: 13 }}>
                    {activeTick.fogmode_reason}
                  </p>
                  <div className="row-wrap mono muted" style={{ fontSize: 11, gap: '4px 12px' }}>
                    <span>
                      delay: {activeTick.delay_min !== null ? `+${activeTick.delay_min}m` : 'SILENT'}
                    </span>
                    <span>age: {activeTick.age_min !== null ? `${activeTick.age_min}m` : '--'}</span>
                    <span>
                      PF {activeTick.pf_arr ?? '?'}→{activeTick.pf_dep ?? '?'}
                    </span>
                    <span>P(miss) {formatPct(activeTick.fogmode_pmiss)}</span>
                  </div>
                </div>

                <div className="board-split-pane stack-xs">
                  <div className="row-between">
                    <span className="mono" style={{ fontWeight: 700, fontSize: 13 }}>
                      NAIVE FIXED-THRESHOLD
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
                  <span className="muted" style={{ fontSize: 11.5 }}>
                    Context: {activeTick.note}
                  </span>
                </div>
              </div>
            )}
          </section>
        </>
      )}

      <section className="sheet stack-sm">
        <span className="section-kicker">Persisted Dispatch Logbook</span>
        <div className="ledger-wrap">
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="nowrap">Time (IST)</th>
                <th>Step</th>
                <th>Decision</th>
                <th>SNS</th>
                <th>Risk</th>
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
                    <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
                      {formatStatusLabel(entry.data_quality)}
                    </div>
                  </td>
                  <td className="nowrap">
                    {entry.send_sns ? (
                      <span className="inline-badge inverted">Sent</span>
                    ) : (
                      <span className="muted" style={{ fontSize: 12 }}>
                        Held
                      </span>
                    )}
                  </td>
                  <td className="mono">{formatPct(entry.p_miss)}</td>
                  <td className="secondary" style={{ fontSize: 13 }}>
                    {entry.reason}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
