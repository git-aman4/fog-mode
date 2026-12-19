import type { RiskAssessment } from '../api/types';
import { formatSignedMin } from '../utils/format';

/**
 * Engraved Swiss-Railway Vernier margin gauge (P10 · P50 · P90 + Ghost cross-FOB marker).
 * Technical sigma math lives cleanly inside a collapsible <details> disclosure.
 */
export function BufferUncertaintyBar({ assessment }: { assessment: RiskAssessment }) {
  const { buffer_p10_min: p10, buffer_p50_min: p50, buffer_p90_min: p90, status, transfer } =
    assessment;

  if (p10 === null || p50 === null || p90 === null) {
    return (
      <div className="muted" style={{ padding: '16px 0', fontSize: 13.5 }}>
        Margin scale unavailable — {assessment.explanation}
      </div>
    );
  }

  const deltaFob =
    (transfer.sensitivity.cross_fob_min ?? transfer.mu_xfer_min) - transfer.mu_xfer_min;
  const ghostFobP50 = p50 - deltaFob;
  const showGhost = transfer.relation !== 'FAR_CROSS_FOB' && Math.abs(deltaFob) >= 2.0;

  const minVal = Math.min(-30, p10 - 8, showGhost ? ghostFobP50 - 8 : -30);
  const maxVal = Math.max(55, p90 + 8);
  const width = 760;
  const padX = 32;
  const plotW = width - padX * 2;
  const toX = (m: number) => padX + ((m - minVal) / (maxVal - minVal)) * plotW;

  const xZero = toX(0);
  const xP10 = toX(p10);
  const xP50 = toX(p50);
  const xP90 = toX(p90);
  const xGhost = toX(ghostFobP50);

  const clampLabel = (x: number, pad = 54) => Math.max(pad, Math.min(width - pad, x));
  const p50LabelX = clampLabel(xP50);
  const zeroLabelX = clampLabel(xZero, 48);
  const ghostLabelX = clampLabel(xGhost, 62);
  const ghostCollidesZero = showGhost && Math.abs(ghostLabelX - zeroLabelX) < 108;

  const isPatchy =
    assessment.uncertainty.data_quality === 'PATCHY_GAP' ||
    assessment.uncertainty.data_quality === 'DARK';

  const bandColor = isPatchy
    ? '#9a5b00'
    : status === 'SAFE'
      ? '#146c43'
      : status === 'WATCH'
        ? '#9a5b00'
        : status === 'HIGH_RISK'
          ? '#b0410b'
          : '#b8251a';

  const bandFill = isPatchy ? 'url(#fogHatch)' : bandColor;
  const ariaLabel = `Connection buffer range: P10 ${formatSignedMin(p10)}, typical P50 ${formatSignedMin(p50)}, P90 ${formatSignedMin(p90)}. ${showGhost ? `If shifted across FOB, buffer drops to ${formatSignedMin(ghostFobP50)}.` : ''}`;

  const ticks: number[] = [];
  const step = maxVal - minVal > 110 ? 30 : 15;
  for (let t = Math.ceil(minVal / step) * step; t <= maxVal; t += step) {
    ticks.push(t);
  }
  const minorStep = 5;
  const minors: number[] = [];
  for (let t = Math.ceil(minVal / minorStep) * minorStep; t <= maxVal; t += minorStep) {
    if (t % step !== 0) minors.push(t);
  }

  return (
    <div className="stack-sm">
      <div className="row-between">
        <span className="section-kicker">Connection Margin Scale (Minutes Before Break)</span>
        <span className="mono" style={{ fontSize: 12, fontWeight: 600, color: bandColor }}>
          P10 {formatSignedMin(p10)} · P90 {formatSignedMin(p90)}
        </span>
      </div>

      <svg viewBox={`0 0 ${width} 148`} className="svg-box" role="img" aria-label={ariaLabel}>
        <title>{ariaLabel}</title>
        <defs>
          <pattern
            id="missHatch"
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <line x1="0" y1="0" x2="0" y2="8" stroke="#b8251a" strokeOpacity="0.22" strokeWidth="2" />
          </pattern>
          <pattern
            id="fogHatch"
            width="7"
            height="7"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(-45)"
          >
            <rect width="7" height="7" fill="rgba(245, 184, 61, 0.25)" />
            <line x1="0" y1="0" x2="0" y2="7" stroke="#9a5b00" strokeOpacity="0.55" strokeWidth="2" />
          </pattern>
        </defs>

        {/* TOP TRACK: P50 needle readout (strictly separated from bottom 0m BREAK!) */}
        <g
          style={{
            transform: `translateX(${p50LabelX}px)`,
            transition: 'transform 420ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
        >
          <text
            x={0}
            y={20}
            textAnchor="middle"
            fill="#151614"
            fontSize="13.5"
            fontFamily="var(--font-mono)"
            fontWeight={700}
          >
            P50 {formatSignedMin(p50)}
          </text>
        </g>

        {/* Engraved ruler track */}
        <rect
          x={padX}
          y={40}
          width={Math.max(0, xZero - padX)}
          height={34}
          fill="url(#missHatch)"
          stroke="#d7b2af"
          strokeWidth={1}
        />
        <rect
          x={xZero}
          y={40}
          width={Math.max(0, padX + plotW - xZero)}
          height={34}
          fill="#edf2ec"
          stroke="#c3d0c4"
          strokeWidth={1}
        />

        {/* Minor ruler ticks */}
        {minors.map((t) => (
          <line
            key={t}
            x1={toX(t)}
            y1={69}
            x2={toX(t)}
            y2={74}
            stroke="rgba(21,22,20,0.22)"
            strokeWidth={1}
          />
        ))}

        {/* Major ruler ticks */}
        {ticks.map((t) => {
          const tx = toX(t);
          return (
            <g key={t}>
              <line x1={tx} y1={66} x2={tx} y2={79} stroke="#5c574d" strokeWidth={1} />
              <text
                x={tx}
                y={140}
                textAnchor="middle"
                fill="#5c574d"
                fontSize="10.5"
                fontFamily="var(--font-mono)"
              >
                {t > 0 ? `+${t}m` : `${t}m`}
              </text>
            </g>
          );
        })}

        {/* P10 -> P90 caliper uncertainty band */}
        <rect
          x={xP10}
          y={47}
          width={Math.max(6, xP90 - xP10)}
          height={20}
          fill={bandFill}
          fillOpacity={isPatchy ? 1 : 0.34}
          stroke={bandColor}
          strokeWidth={1.8}
          strokeDasharray={isPatchy ? '5 3' : undefined}
          style={{ transition: 'x 420ms cubic-bezier(0.22,1,0.36,1), width 420ms cubic-bezier(0.22,1,0.36,1)' }}
        />

        {/* 0-minute break line (label strictly BOTTOM track) */}
        <line x1={xZero} y1={34} x2={xZero} y2={84} stroke="#b8251a" strokeWidth={2.2} />
        <text
          x={zeroLabelX}
          y={99}
          textAnchor="middle"
          fill="#b8251a"
          fontSize="11.5"
          fontFamily="var(--font-mono)"
          fontWeight={700}
        >
          0m BREAK
        </text>

        {/* Ghost far-FOB shift marker */}
        {showGhost && (
          <g>
            <line
              x1={xGhost}
              y1={36}
              x2={xGhost}
              y2={80}
              stroke="#b0410b"
              strokeWidth={2}
              strokeDasharray="3 3"
            />
            <polygon points={`${xGhost},76 ${xGhost - 4.5},83 ${xGhost + 4.5},83`} fill="#b0410b" />
            <text
              x={ghostLabelX}
              y={ghostCollidesZero ? 116 : 99}
              textAnchor="middle"
              fill="#b0410b"
              fontSize="11.5"
              fontFamily="var(--font-mono)"
              fontWeight={600}
            >
              If FOB: {formatSignedMin(ghostFobP50)}
            </text>
          </g>
        )}

        {/* Solid Vernier needle for P50 */}
        <g
          style={{
            transform: `translateX(${xP50}px)`,
            transition: 'transform 420ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
        >
          <polygon points="0,37 -5.5,27 5.5,27" fill="#151614" />
          <line x1={0} y1={34} x2={0} y2={78} stroke="#151614" strokeWidth={2.8} />
        </g>
      </svg>

      <div className="svg-legend">
        <span>
          <span
            className="legend-dot"
            style={{ background: bandColor, borderRadius: 1, opacity: 0.7 }}
          />
          {isPatchy ? 'Blackout uncertainty spread' : 'P10–P90 likely range'}
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#151614', borderRadius: 1 }} />
          Expected P50 ({formatSignedMin(p50)})
        </span>
        {showGhost && (
          <span>
            <span className="legend-dot" style={{ background: '#b0410b', borderRadius: 1 }} />
            Ghost: cross-FOB shift ({formatSignedMin(ghostFobP50)})
          </span>
        )}
      </div>

      <details className="calc-details">
        <summary>Show calculation details</summary>
        <p>
          {assessment.explanation} · sigma_arr ±{assessment.uncertainty.sigma_arr_min.toFixed(1)}m ·
          sigma_xfer ±{transfer.sigma_xfer_min.toFixed(1)}m · drift slope{' '}
          {assessment.uncertainty.drift_slope_per_min.toFixed(2)} m/m
        </p>
      </details>
    </div>
  );
}
