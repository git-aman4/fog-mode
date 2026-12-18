import { Accessibility, AlertTriangle, ArrowRightLeft } from 'lucide-react';
import type { TransferResult } from '../api/types';
import { formatPct, formatStatusLabel } from '../utils/format';

export function PlatformSensitivityCard({
  transfer,
  stationCode,
}: {
  transfer: TransferResult;
  stationCode: string;
}) {
  const { sensitivity } = transfer;

  return (
    <div className="card stack-sm">
      <div className="row-between">
        <span className="section-title">
          <ArrowRightLeft size={13} style={{ verticalAlign: -2, marginRight: 6 }} />
          Platform Transfer Model · {stationCode}
        </span>
        <span className="badge-chip">{formatStatusLabel(transfer.relation)}</span>
      </div>

      <p className="secondary" style={{ fontSize: 13 }}>
        {transfer.explanation}
      </p>

      <div className="grid-2" style={{ gap: 10 }}>
        <div className="card-elevated stack-sm" style={{ gap: 4 }}>
          <span className="stat-label">If same platform</span>
          <span className="mono" style={{ fontSize: 18, fontWeight: 700, color: 'var(--status-safe)' }}>
            {sensitivity.same_pf_min.toFixed(1)}m
          </span>
          <span className="mono muted" style={{ fontSize: 11 }}>
            Miss risk: {formatPct(sensitivity.same_pf_pmiss)}
          </span>
        </div>

        <div className="card-elevated stack-sm" style={{ gap: 4 }}>
          <span className="stat-label">If shifted far cross-FOB</span>
          <span className="mono" style={{ fontSize: 18, fontWeight: 700, color: 'var(--status-high)' }}>
            {sensitivity.cross_fob_min.toFixed(1)}m
          </span>
          <span className="mono muted" style={{ fontSize: 11 }}>
            Miss risk: {formatPct(sensitivity.cross_fob_pmiss)}
          </span>
        </div>
      </div>

      {transfer.elevator_penalty_min > 0 && (
        <div className="row-wrap muted" style={{ fontSize: 12 }}>
          <Accessibility size={14} color="var(--status-watch)" />
          <span>+{transfer.elevator_penalty_min}m added: station lacks elevator access.</span>
        </div>
      )}

      {sensitivity.shift_warning && (
        <div className="warning-note row-wrap">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>{sensitivity.shift_warning}</span>
        </div>
      )}
    </div>
  );
}
