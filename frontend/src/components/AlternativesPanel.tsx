import { ArrowRight, Clock } from 'lucide-react';
import type { AlternativeOption } from '../api/types';
import { formatIstTime, formatPct, formatSignedMin } from '../utils/format';

export function AlternativesPanel({
  alternatives,
  countdownMin,
  applyingId,
  onApply,
}: {
  alternatives: AlternativeOption[];
  countdownMin: number | null;
  applyingId: string | null;
  onApply: (option: AlternativeOption) => void;
}) {
  return (
    <div className="stack-md">
      <div className="row-between">
        <div>
          <span className="section-kicker">Onward Backup Timetable</span>
          <p className="muted" style={{ fontSize: 12.5, marginTop: 2 }}>
            Ranked with the same fog uncertainty &amp; platform crossing model.
          </p>
        </div>
        {countdownMin !== null && (
          <span className="inline-badge">
            <Clock size={11} style={{ verticalAlign: -1, marginRight: 4 }} aria-hidden="true" />
            {countdownMin.toFixed(0)}m to cutoff
          </span>
        )}
      </div>

      {alternatives.length === 0 ? (
        <p className="muted" style={{ fontSize: 13 }}>
          No feasible onward trains found inside the 12-hour window for the current arrival
          estimate.
        </p>
      ) : (
        <div style={{ borderTop: '1px solid var(--rule)' }}>
          {alternatives.map((opt) => {
            const isBest = opt.tag === 'BEST_OPTION';
            const tagLabel =
              opt.tag === 'BEST_OPTION'
                ? 'Best'
                : opt.tag === 'FASTEST'
                  ? 'Fastest'
                  : opt.tag === 'SAFEST'
                    ? 'Safest'
                    : null;
            const fillColor =
              opt.p_catch >= 0.85 ? 'var(--signal-safe)' : 'var(--signal-warn)';
            return (
              <div
                key={opt.option_id}
                className={`backup-row ${opt.tight ? 'tight' : ''}`}
              >
                <div className="backup-pf-plate" aria-label={`Platform ${opt.platform ?? 'unknown'}`}>
                  <span>PF</span>
                  <span>{opt.platform ?? '?'}</span>
                </div>

                <div className="stack-xs" style={{ gap: 4 }}>
                  <div className="row-wrap" style={{ gap: 6 }}>
                    <span className="mono" style={{ fontWeight: 700, fontSize: 14 }}>
                      {opt.train_no}
                    </span>
                    <span className="secondary" style={{ fontSize: 13 }}>
                      {opt.train_name}
                    </span>
                    {tagLabel && (
                      <span className={`inline-badge ${isBest ? 'inverted' : ''}`}>
                        {tagLabel}
                      </span>
                    )}
                  </div>

                  <div className="row-wrap mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                    <span>
                      {formatIstTime(opt.dep_utc).replace(' IST', '')} →{' '}
                      {formatIstTime(opt.arr_utc)}
                    </span>
                    <span className="muted">·</span>
                    <span className="muted">buf {formatSignedMin(opt.buffer_p50_min)}</span>
                    <span className="muted">·</span>
                    <span className="muted">
                      {opt.extra_travel_min >= 0
                        ? `+${opt.extra_travel_min}m`
                        : `${opt.extra_travel_min}m`}{' '}
                      arr
                    </span>
                  </div>

                  <div className="row-wrap" style={{ gap: 8 }}>
                    <div className="odds-track" aria-hidden="true">
                      <div
                        className="odds-fill"
                        style={{
                          width: `${Math.round(opt.p_catch * 100)}%`,
                          background: fillColor,
                        }}
                      />
                    </div>
                    <span className="mono" style={{ fontSize: 11, fontWeight: 700, color: fillColor }}>
                      {formatPct(opt.p_catch)} catch
                    </span>
                    {opt.tight && (
                      <span className="mono" style={{ fontSize: 10.5, color: 'var(--signal-warn)' }}>
                        (TIGHT)
                      </span>
                    )}
                  </div>
                </div>

                <button
                  type="button"
                  className={`btn btn-sm ${isBest ? 'btn-primary' : ''}`}
                  disabled={applyingId !== null}
                  onClick={() => onApply(opt)}
                >
                  {applyingId === opt.option_id ? 'Saving...' : 'Switch'}
                  <ArrowRight size={12} aria-hidden="true" />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
