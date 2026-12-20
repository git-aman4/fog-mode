import { Accessibility, AlertTriangle } from 'lucide-react';
import type { Station, TransferResult } from '../api/types';
import { formatPct, formatStatusLabel } from '../utils/format';
import { PlatformMapSvg } from './PlatformMapSvg';

export function PlatformSensitivityCard({
  transfer,
  stationCode,
  station,
}: {
  transfer: TransferResult;
  stationCode: string;
  station?: Station;
}) {
  const { sensitivity } = transfer;

  return (
    <div className="stack-md">
      <div className="row-between">
        <span className="section-kicker">Platform Transfer · {stationCode}</span>
        <span className="inline-badge">{formatStatusLabel(transfer.relation)}</span>
      </div>

      {station && (
        <PlatformMapSvg
          station={station}
          pfArr={transfer.pf_arr}
          pfDep={transfer.pf_dep}
          relation={transfer.relation}
        />
      )}

      <p className="secondary" style={{ fontSize: 13 }}>
        {transfer.explanation}
      </p>

      <div
        className="grid-2"
        style={{
          gap: 0,
          borderTop: '1px solid var(--rule)',
          borderBottom: '1px solid var(--rule)',
        }}
      >
        <div style={{ padding: '12px 12px 12px 0' }}>
          <div className="muted" style={{ fontSize: 12, fontWeight: 600 }}>Same platform</div>
          <div
            className="display"
            style={{ fontSize: 21, fontWeight: 800, color: 'var(--signal-safe)', lineHeight: 1.2, marginTop: 2 }}
          >
            {sensitivity.same_pf_min.toFixed(1)} min
          </div>
          <div className="muted" style={{ fontSize: 12 }}>
            {formatPct(sensitivity.same_pf_pmiss)} miss risk
          </div>
        </div>

        <div
          style={{
            padding: '12px 0 12px 16px',
            borderLeft: '1px solid var(--rule)',
          }}
        >
          <div className="muted" style={{ fontSize: 12, fontWeight: 600 }}>Far cross-FOB</div>
          <div
            className="display"
            style={{ fontSize: 21, fontWeight: 800, color: 'var(--signal-danger)', lineHeight: 1.2, marginTop: 2 }}
          >
            {sensitivity.cross_fob_min.toFixed(1)} min
          </div>
          <div className="muted" style={{ fontSize: 12 }}>
            {formatPct(sensitivity.cross_fob_pmiss)} miss risk
          </div>
        </div>
      </div>

      {transfer.elevator_penalty_min > 0 && (
        <div className="row-wrap secondary" style={{ fontSize: 12 }}>
          <Accessibility size={14} color="var(--signal-warn)" aria-hidden="true" />
          <span>+{transfer.elevator_penalty_min}m step-free penalty (no elevator).</span>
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
