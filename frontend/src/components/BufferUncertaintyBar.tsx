import type { RiskAssessment } from '../api/types';
import { formatSignedMin } from '../utils/format';

export function BufferUncertaintyBar({ assessment }: { assessment: RiskAssessment }) {
  const { buffer_p10_min: p10, buffer_p50_min: p50, buffer_p90_min: p90, status, transfer } =
    assessment;

  if (p10 === null || p50 === null || p90 === null) {
    return (
      <div className="card-elevated muted" style={{ textAlign: 'center', padding: 20 }}>
        Buffer range unavailable — {assessment.explanation}
      </div>
    );
  }

  const deltaFob =
    (transfer.sensitivity.cross_fob_min ?? transfer.mu_xfer_min) - transfer.mu_xfer_min;
  const ghostFobP50 = p50 - deltaFob;
  const showGhost = transfer.relation !== 'FAR_CROSS_FOB' && Math.abs(deltaFob) >= 2.0;

  const minVal = Math.min(-30, p10 - 8, showGhost ? ghostFobP50 - 8 : -30);
  const maxVal = Math.max(55, p90 + 8);
  const width = 680;
  const padX = 34;
  const plotW = width - padX * 2;
  const toX = (m: number) => padX + ((m - minVal) / (maxVal - minVal)) * plotW;

  const xZero = toX(0);
  const xP10 = toX(p10);
  const xP50 = toX(p50);
  const xP90 = toX(p90);
  const xGhost = toX(ghostFobP50);

  // Clamp label X coordinates slightly inside plot margins & stagger Ghost below Zero label if close
  const clampLabel = (x: number, pad = 48) => Math.max(pad, Math.min(width - pad, x));
  const p50LabelX = clampLabel(xP50);
  const zeroLabelX = clampLabel(xZero, 42);
  const ghostLabelX = clampLabel(xGhost, 56);
  const ghostCollidesZero = showGhost && Math.abs(ghostLabelX - zeroLabelX) < 96;

  const bandColor =
    assessment.uncertainty.data_quality === 'PATCHY_GAP' ||
    assessment.uncertainty.data_quality === 'DARK'
      ? '#facc15'
      : status === 'SAFE'
        ? '#34d399'
        : status === 'WATCH'
          ? '#f5b942'
          : status === 'HIGH_RISK'
            ? '#fb923c'
            : '#f87171';

  const ariaLabel = `Connection buffer range: P10 ${formatSignedMin(p10)}, typical P50 ${formatSignedMin(p50)}, P90 ${formatSignedMin(p90)}. ${showGhost ? `If shifted across FOB, buffer drops to ${formatSignedMin(ghostFobP50)}.` : ''}`;

  const ticks: number[] = [];
  const step = maxVal - minVal > 110 ? 30 : 15;
  for (let t = Math.ceil(minVal / step) * step; t <= maxVal; t += step) {
    ticks.push(t);
  }

  return (
    <div className="stack-sm">
      <div className="row-between">
        <span className="section-title">Buffer &amp; Uncertainty Envelope (P10 · P50 · P90)</span>
        <span className="mono muted" style={{ fontSize: 12 }}>
          sigma_arr ±{assessment.uncertainty.sigma_arr_min.toFixed(1)}m · xfer ±
          {transfer.sigma_xfer_min.toFixed(1)}m
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} 148`}
        className="svg-box"
        role="img"
        aria-label={ariaLabel}
      >
        <title>{ariaLabel}</title>

        {/* TOP TRACK: P50 label only (never collides with 0m BREAK!) */}
        <text
          x={p50LabelX}
          y={22}
          textAnchor="middle"
          fill="#eef4fa"
          fontSize="13"
          fontFamily="var(--font-mono)"
          fontWeight={700}
        >
          P50 {formatSignedMin(p50)}
        </text>

        {/* Background missed vs safe zones */}
        <rect
          x={padX}
          y={38}
          width={Math.max(0, xZero - padX)}
          height={36}
          rx={6}
          fill="rgba(248, 113, 113, 0.14)"
        />
        <rect
          x={xZero}
          y={38}
          width={Math.max(0, padX + plotW - xZero)}
          height={36}
          rx={6}
          fill="rgba(52, 211, 153, 0.10)"
        />

        {/* P10 -> P90 uncertainty range */}
        <rect
          x={xP10}
          y={45}
          width={Math.max(6, xP90 - xP10)}
          height={22}
          rx={11}
          fill={bandColor}
          fillOpacity={0.4}
          stroke={bandColor}
          strokeWidth={1.6}
          strokeDasharray={
            assessment.uncertainty.data_quality === 'PATCHY_GAP' ||
            assessment.uncertainty.data_quality === 'DARK'
              ? '5 3'
              : undefined
          }
        />

        {/* 0-minute break line (label on BOTTOM track) */}
        <line
          x1={xZero}
          y1={32}
          x2={xZero}
          y2={84}
          stroke="#f87171"
          strokeWidth={2}
          strokeDasharray="4 3"
        />
        <text
          x={zeroLabelX}
          y={99}
          textAnchor="middle"
          fill="#fca5a5"
          fontSize="12"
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
              y1={35}
              x2={xGhost}
              y2={78}
              stroke="#fb923c"
              strokeWidth={2}
              strokeDasharray="3 3"
            />
            <circle cx={xGhost} cy={56} r={4.5} fill="#fb923c" />
            <text
              x={ghostLabelX}
              y={ghostCollidesZero ? 116 : 99}
              textAnchor="middle"
              fill="#fdba74"
              fontSize="12"
              fontFamily="var(--font-mono)"
              fontWeight={600}
            >
              If FOB: {formatSignedMin(ghostFobP50)}
            </text>
          </g>
        )}

        {/* Solid P50 marker */}
        <line
          x1={xP50}
          y1={28}
          x2={xP50}
          y2={80}
          stroke="#eef4fa"
          strokeWidth={3}
          strokeLinecap="round"
        />
        <circle cx={xP50} cy={56} r={5} fill="#eef4fa" />

        {/* Axis ticks */}
        {ticks.map((t) => {
          const tx = toX(t);
          return (
            <g key={t}>
              <line x1={tx} y1={74} x2={tx} y2={80} stroke="rgba(167,206,240,0.4)" />
              <text
                x={tx}
                y={139}
                textAnchor="middle"
                fill="#8da6bf"
                fontSize="11"
                fontFamily="var(--font-mono)"
              >
                {t > 0 ? `+${t}m` : `${t}m`}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="svg-legend">
        <span>
          <span className="legend-dot" style={{ background: bandColor }} />
          P10–P90 window ({formatSignedMin(p10)} to {formatSignedMin(p90)})
        </span>
        <span>
          <span
            className="legend-dot"
            style={{ background: '#ffffff', border: '1px solid #94a3b8' }}
          />
          Expected P50 ({formatSignedMin(p50)})
        </span>
        {showGhost && (
          <span>
            <span className="legend-dot" style={{ background: '#fb923c' }} />
            Ghost: if shifted across FOB ({formatSignedMin(ghostFobP50)})
          </span>
        )}
      </div>
    </div>
  );
}
