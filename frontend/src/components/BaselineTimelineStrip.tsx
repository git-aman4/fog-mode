import type { BaselineTick } from '../api/types';

function fogColor(action: string): string {
  if (action === 'BLIND_SPOT') return '#facc15';
  if (action === 'PLATFORM_SHIFT_AT_RISK' || action === 'CRITICAL' || action === 'MISSED')
    return '#f87171';
  if (action === 'HIGH_RISK') return '#fb923c';
  if (action === 'IN_APP_WATCH') return '#f5b942';
  if (action === 'RECOVERED') return '#34d399';
  if (action.startsWith('SUPPRESSED_')) return '#94a3b8';
  return '#34d399';
}

function naiveColor(action: string): string {
  if (action === 'NAIVE_ALERT' || action === 'NAIVE_MISSED') return '#f87171';
  if (action === 'STALE_SILENT') return '#64748b';
  return '#334155';
}

export function BaselineTimelineStrip({
  ticks,
  selectedTick,
  onSelectTick,
}: {
  ticks: BaselineTick[];
  selectedTick: number | null;
  onSelectTick: (tick: number) => void;
}) {
  if (ticks.length === 0) return null;
  const width = 680;
  const leftPad = 92;
  const rightPad = 24;
  const colW = (width - leftPad - rightPad) / Math.max(ticks.length, 1);

  return (
    <div className="stack-sm">
      <svg viewBox={`0 0 ${width} 126`} className="svg-box" role="img" aria-label="Fog Mode vs Naive timeline comparison">
        <title>Fog Mode vs Naive baseline alert timeline across replay ticks</title>

        <text x={8} y={42} fill="#eef4fa" fontSize="12" fontWeight={700}>
          Fog Mode
        </text>
        <text x={8} y={88} fill="#7f97b0" fontSize="12" fontWeight={600}>
          Naive Rule
        </text>

        <line x1={leftPad} y1={38} x2={width - rightPad} y2={38} stroke="rgba(167,206,240,0.18)" />
        <line
          x1={leftPad}
          y1={84}
          x2={width - rightPad}
          y2={84}
          stroke="rgba(167,206,240,0.18)"
          strokeDasharray="4 4"
        />

        {ticks.map((t, idx) => {
          const cx = leftPad + colW * idx + colW / 2;
          const isSel = selectedTick === t.tick;
          const fCol = fogColor(t.fogmode_action);
          const nCol = naiveColor(t.naive_action);
          const isSuppressed = t.fogmode_action.startsWith('SUPPRESSED_');
          const isStale = t.naive_action === 'STALE_SILENT';
          const isNaiveAlarm = t.naive_action === 'NAIVE_ALERT' || t.naive_action === 'NAIVE_MISSED';

          return (
            <g
              key={t.tick}
              role="button"
              tabIndex={0}
              aria-label={`Tick ${t.tick}: Fog Mode ${t.fogmode_action}, Naive ${t.naive_action}`}
              style={{ cursor: 'pointer' }}
              onClick={() => onSelectTick(t.tick)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectTick(t.tick);
                }
              }}
            >
              {isSel && (
                <rect
                  x={cx - 18}
                  y={10}
                  width={36}
                  height={98}
                  rx={8}
                  fill="rgba(108, 200, 245, 0.14)"
                  stroke="rgba(108, 200, 245, 0.55)"
                />
              )}

              {/* Fog Mode marker */}
              {t.fogmode_action === 'BLIND_SPOT' ? (
                <polygon points={`${cx},26 ${cx - 10},46 ${cx + 10},46`} fill={fCol} />
              ) : isSuppressed ? (
                <circle cx={cx} cy={38} r={8} fill="#0b1118" stroke={fCol} strokeWidth={2.5} />
              ) : (
                <circle cx={cx} cy={38} r={t.fogmode_send_sns ? 10 : 7} fill={fCol} />
              )}

              {/* Naive marker */}
              {isStale ? (
                <rect
                  x={cx - 8}
                  y={76}
                  width={16}
                  height={16}
                  rx={3}
                  fill="#0b1118"
                  stroke={nCol}
                  strokeDasharray="3 2"
                />
              ) : isNaiveAlarm ? (
                <g>
                  <circle cx={cx} cy={84} r={9} fill={nCol} />
                  <text
                    x={cx}
                    y={88}
                    textAnchor="middle"
                    fill="#0b1118"
                    fontSize="12"
                    fontWeight={800}
                  >
                    !
                  </text>
                </g>
              ) : (
                <circle cx={cx} cy={84} r={5} fill={nCol} />
              )}

              <text
                x={cx}
                y={119}
                textAnchor="middle"
                fill={isSel ? '#6cc8f5' : '#7f97b0'}
                fontSize="10"
                fontFamily="var(--font-mono)"
                fontWeight={isSel ? 700 : 400}
              >
                T{t.tick}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="svg-legend">
        <span>
          <span className="legend-dot" style={{ background: '#f87171' }} />
          SNS / Naive Alarm
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#f5b942' }} />
          WATCH (in-app)
        </span>
        <span>
          <svg width="11" height="10" viewBox="0 0 11 10" style={{ marginRight: 5, verticalAlign: -1 }}>
            <polygon points="5.5,0 0,10 11,10" fill="#facc15" />
          </svg>
          BLIND_SPOT (caught!)
        </span>
        <span>
          <span
            className="legend-dot"
            style={{ background: '#0b1118', border: '2px solid #94a3b8' }}
          />
          Suppressed noise / cooldown
        </span>
        <span>
          <span
            className="legend-dot"
            style={{ background: '#0b1118', border: '1px dashed #64748b', borderRadius: 2 }}
          />
          Naive silent stale gap
        </span>
      </div>
    </div>
  );
}
