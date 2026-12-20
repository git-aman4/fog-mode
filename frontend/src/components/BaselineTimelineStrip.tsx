import type { BaselineTick } from '../api/types';

function fogColor(action: string): string {
  if (action === 'BLIND_SPOT') return '#9a5b00';
  if (action === 'PLATFORM_SHIFT_AT_RISK' || action === 'CRITICAL' || action === 'MISSED')
    return '#b8251a';
  if (action === 'HIGH_RISK') return '#b0410b';
  if (action === 'IN_APP_WATCH') return '#c58a14';
  if (action === 'RECOVERED') return '#146c43';
  if (action.startsWith('SUPPRESSED_')) return '#526b85';
  return '#146c43';
}

function naiveColor(action: string): string {
  if (action === 'NAIVE_ALERT' || action === 'NAIVE_MISSED') return '#b8251a';
  if (action === 'STALE_SILENT') return '#526b85';
  return '#9eb6ce';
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
  const width = 760;
  const leftPad = 104;
  const rightPad = 24;
  const colW = (width - leftPad - rightPad) / Math.max(ticks.length, 1);

  return (
    <div className="stack-sm">
      <svg
        viewBox={`0 0 ${width} 130`}
        className="svg-box"
        role="img"
        aria-label="Fog Mode vs Naive timeline comparison"
        style={{
          background: '#eaf2fa',
          border: '1px solid var(--rule)',
          borderRadius: 'var(--radius-sm)',
        }}
      >
        <title>Fog Mode vs Naive baseline alert timeline across replay ticks</title>

        <text
          x={14}
          y={45}
          fill="#172f50"
          fontSize="13.5"
          fontFamily="var(--font-display)"
          fontWeight={800}
          letterSpacing="0.03em"
        >
          FOG MODE
        </text>
        <text
          x={14}
          y={91}
          fill="#526b85"
          fontSize="13.5"
          fontFamily="var(--font-display)"
          fontWeight={700}
          letterSpacing="0.03em"
        >
          NAIVE RULE
        </text>

        <line x1={leftPad} y1={40} x2={width - rightPad} y2={40} stroke="#a9c3dc" strokeWidth={1.5} />
        <line
          x1={leftPad}
          y1={86}
          x2={width - rightPad}
          y2={86}
          stroke="#a9c3dc"
          strokeWidth={1.2}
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
              {/* Faint vertical column hairline */}
              <line x1={cx} y1={14} x2={cx} y2={106} stroke="rgba(30,58,95,0.09)" />

              {isSel && (
                <rect
                  x={cx - 19}
                  y={10}
                  width={38}
                  height={98}
                  rx={4}
                  fill="rgba(245, 158, 11, 0.22)"
                  stroke="#172f50"
                  strokeWidth={1.8}
                />
              )}

              {/* Fog Mode geometric stamp */}
              {t.fogmode_action === 'BLIND_SPOT' ? (
                <polygon
                  points={`${cx},28 ${cx - 10},48 ${cx + 10},48`}
                  fill="#f59e0b"
                  stroke="#172f50"
                  strokeWidth={1.4}
                />
              ) : isSuppressed ? (
                <circle cx={cx} cy={40} r={8} fill="#f8faff" stroke={fCol} strokeWidth={2.4} />
              ) : (
                <circle
                  cx={cx}
                  cy={40}
                  r={t.fogmode_send_sns ? 10 : 7}
                  fill={fCol}
                  stroke={t.fogmode_send_sns ? '#172f50' : 'none'}
                  strokeWidth={1.4}
                />
              )}

              {/* Naive stamp */}
              {isStale ? (
                <rect
                  x={cx - 8}
                  y={78}
                  width={16}
                  height={16}
                  rx={2}
                  fill="#f8faff"
                  stroke={nCol}
                  strokeWidth={1.4}
                  strokeDasharray="3 2"
                />
              ) : isNaiveAlarm ? (
                <g>
                  <circle cx={cx} cy={86} r={9} fill={nCol} />
                  <text
                    x={cx}
                    y={90}
                    textAnchor="middle"
                    fill="#f8faff"
                    fontSize="11.5"
                    fontFamily="var(--font-mono)"
                    fontWeight={800}
                  >
                    !
                  </text>
                </g>
              ) : (
                <circle cx={cx} cy={86} r={4.5} fill={nCol} />
              )}

              <text
                x={cx}
                y={121}
                textAnchor="middle"
                fill={isSel ? '#172f50' : '#526b85'}
                fontSize="10.5"
                fontFamily="var(--font-mono)"
                fontWeight={isSel ? 700 : 500}
              >
                T{t.tick}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="svg-legend">
        <span>
          <span className="legend-dot" style={{ background: '#b8251a' }} />
          SNS / Naive Alarm
        </span>
        <span>
          <span className="legend-dot" style={{ background: '#c58a14' }} />
          WATCH (in-app)
        </span>
        <span>
          <svg width="11" height="10" viewBox="0 0 11 10" style={{ marginRight: 5, verticalAlign: -1 }}>
            <polygon points="5.5,0.8 0.8,9.2 10.2,9.2" fill="#f59e0b" stroke="#172f50" strokeWidth="1" />
          </svg>
          BLIND_SPOT (caught!)
        </span>
        <span>
          <span
            className="legend-dot"
            style={{ background: '#f8faff', border: '2px solid #526b85' }}
          />
          Suppressed noise / cooldown
        </span>
        <span>
          <span
            className="legend-dot"
            style={{ background: '#f8faff', border: '1.5px dashed #526b85', borderRadius: 1 }}
          />
          Naive silent stale gap
        </span>
      </div>
    </div>
  );
}
