import { ArrowRight, CheckCircle2, Clock } from 'lucide-react';
import type { AlternativeOption } from '../api/types';
import { formatIstTime, formatPct, formatSignedMin, formatStatusLabel } from '../utils/format';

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
    <div className="card stack-md">
      <div className="row-between">
        <div>
          <span className="section-title">Backup Onward Trains</span>
          <p className="muted" style={{ fontSize: 12, marginTop: 2 }}>
            Ranked with the exact same fog uncertainty &amp; platform transfer model.
          </p>
        </div>
        {countdownMin !== null && (
          <span className="badge-chip live">
            <Clock size={12} aria-hidden="true" />
            {countdownMin.toFixed(0)}m to backup cutoff
          </span>
        )}
      </div>

      {alternatives.length === 0 ? (
        <p className="muted" style={{ fontSize: 13 }}>
          No feasible onward trains found inside the 12-hour window for the current arrival estimate.
        </p>
      ) : (
        <div className="alt-grid">
          {alternatives.map((opt) => {
            const isBest = opt.tag === 'BEST_OPTION';
            return (
              <div
                key={opt.option_id}
                className={`alt-card ${isBest ? 'best' : opt.tight ? 'tight' : ''}`}
              >
                <div className="row-between">
                  <div>
                    <span className="mono" style={{ fontWeight: 700, fontSize: 15 }}>
                      {opt.train_no}
                    </span>{' '}
                    <span className="secondary" style={{ fontSize: 13 }}>
                      {opt.train_name}
                    </span>
                  </div>
                  {opt.tag && (
                    <span className={`badge-chip ${isBest ? 'live' : opt.tight ? 'sim' : ''}`}>
                      {formatStatusLabel(opt.tag)}
                    </span>
                  )}
                </div>

                <div className="row-between mono" style={{ fontSize: 13 }}>
                  <span>
                    {formatIstTime(opt.dep_utc)} <ArrowRight size={12} style={{ verticalAlign: -1 }} />{' '}
                    {formatIstTime(opt.arr_utc)}
                  </span>
                  <span className="badge-chip">PF {opt.platform ?? '?'}</span>
                </div>

                <div className="row-between" style={{ fontSize: 12 }}>
                  <span
                    className="mono"
                    style={{
                      fontWeight: 700,
                      color: opt.p_catch >= 0.85 ? 'var(--status-safe)' : 'var(--status-watch)',
                    }}
                  >
                    {formatPct(opt.p_catch)} catch odds
                  </span>
                  <span className="mono muted">
                    buf {formatSignedMin(opt.buffer_p50_min)} ·{' '}
                    {opt.extra_travel_min >= 0 ? `+${opt.extra_travel_min}m` : `${opt.extra_travel_min}m`} arr
                  </span>
                </div>

                {opt.tight && (
                  <p style={{ fontSize: 11, color: '#fde68a' }}>
                    Tight connection — consider BEST OPTION or SAFEST instead.
                  </p>
                )}

                <button
                  type="button"
                  className={`btn btn-sm ${isBest ? 'btn-primary' : ''}`}
                  disabled={applyingId !== null}
                  onClick={() => onApply(opt)}
                >
                  <CheckCircle2 size={14} aria-hidden="true" />
                  {applyingId === opt.option_id ? 'Switching...' : 'Switch to this train'}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
