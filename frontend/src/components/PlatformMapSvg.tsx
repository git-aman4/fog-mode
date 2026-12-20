import type { Station } from '../api/types';

/**
 * Data-driven top-down station island & Foot-Overbridge (FOB) schematic SVG.
 * Uses the exact `station.islands` array served from GET /api/stations.
 */
export function PlatformMapSvg({
  station,
  pfArr,
  pfDep,
  relation,
}: {
  station: Station;
  pfArr: number | null;
  pfDep: number | null;
  relation: string;
}) {
  const islands = station.islands;
  const iArr = pfArr !== null ? islands.findIndex((g) => g.includes(pfArr)) : -1;
  const iDep = pfDep !== null ? islands.findIndex((g) => g.includes(pfDep)) : -1;

  const width = 480;
  const topPad = 28;
  const rowH = islands.length > 7 ? 17 : 22;
  const gap = islands.length > 7 ? 6 : 8;
  const totalH = topPad + islands.length * rowH + Math.max(0, islands.length - 1) * gap + 22;
  const yCenter = (idx: number) => topPad + idx * (rowH + gap) + rowH / 2;

  const samePlatform = pfArr !== null && pfDep !== null && pfArr === pfDep;
  const sameIsland = iArr >= 0 && iArr === iDep && !samePlatform;
  const crossFob = iArr >= 0 && iDep >= 0 && iArr !== iDep;
  const isFar = relation === 'FAR_CROSS_FOB';

  const bridgeX = 240;
  const traceColor = crossFob ? (isFar ? '#b8251a' : '#9a5b00') : '#146c43';

  const ariaSummary = `${station.name} (${station.code}) platform schematic with ${station.platforms} platforms across ${islands.length} islands. Arriving PF ${pfArr ?? 'unknown'}, departing PF ${pfDep ?? 'unknown'}. ${crossFob ? 'Requires crossing foot-overbridge.' : samePlatform ? 'Same platform transfer.' : sameIsland ? 'Same island walk, no foot-overbridge needed.' : 'Platform assignment unknown.'}`;

  return (
    <div className="stack-xs">
      <div className="row-between">
        <span className="section-kicker">
          {station.code} Track Layout · {station.platforms} PF
        </span>
        <span
          className="mono"
          style={{
            fontSize: 10.5,
            fontWeight: 700,
            color: station.has_elevator ? 'var(--signal-safe)' : 'var(--signal-warn)',
          }}
        >
          {station.has_elevator ? 'LIFT ACCESS' : 'NO ELEVATOR (+5M)'}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${totalH}`}
        className="svg-box"
        role="img"
        aria-label={ariaSummary}
        style={{
          background: '#eaf2fa',
          border: '1px solid var(--rule)',
          borderRadius: 'var(--radius-sm)',
        }}
      >
        <title>{ariaSummary}</title>

        {/* Faint station compass header */}
        <text
          x={14}
          y={17}
          fill="#526b85"
          fontSize="9.5"
          fontFamily="var(--font-mono)"
          fontWeight={600}
          letterSpacing="0.06em"
        >
          {station.name.toUpperCase()} — TOP-DOWN ISLAND SCHEMATIC
        </text>
        <text
          x={width - 14}
          y={17}
          textAnchor="end"
          fill="#526b85"
          fontSize="9"
          fontFamily="var(--font-mono)"
        >
          FOB BRIDGE →
        </text>

        {/* Faint foot-overbridge structural beam */}
        <rect
          x={bridgeX - 18}
          y={topPad - 4}
          width={36}
          height={totalH - topPad - 16}
          fill="rgba(30, 58, 95, 0.06)"
          stroke="rgba(30, 58, 95, 0.16)"
          strokeWidth={1}
          strokeDasharray="3 3"
        />

        {/* Render each track + concrete island platform */}
        {islands.map((group, idx) => {
          const y = topPad + idx * (rowH + gap);
          const yc = y + rowH / 2;
          const isArrHere = idx === iArr;
          const isDepHere = idx === iDep;
          const fill =
            isArrHere && isDepHere
              ? '#e3efe8'
              : isDepHere
                ? isFar
                  ? '#f7e1df'
                  : '#f6ecd9'
                : isArrHere
                  ? '#1e3a5f'
                  : '#d8e6f3';
          const stroke =
            isArrHere && isDepHere
              ? '#146c43'
              : isDepHere
                ? traceColor
                : isArrHere
                  ? '#172f50'
                  : '#a9c3dc';
          const textFill = isArrHere && !isDepHere ? '#f59e0b' : '#172f50';

          return (
            <g key={group.join('-')}>
              {/* Parallel steel rail line */}
              <line x1={8} y1={yc - 2} x2={width - 8} y2={yc - 2} stroke="#a9c3dc" strokeWidth={0.8} />
              <line x1={8} y1={yc + 2} x2={width - 8} y2={yc + 2} stroke="#a9c3dc" strokeWidth={0.8} />

              {/* Island concrete deck */}
              <rect
                x={32}
                y={y}
                width={width - 64}
                height={rowH}
                rx={2}
                fill={fill}
                stroke={stroke}
                strokeWidth={isArrHere || isDepHere ? 1.8 : 1}
              />

              {/* Platform labels */}
              <text
                x={44}
                y={yc + 3.5}
                fill={textFill}
                fontSize={islands.length > 7 ? '9.5' : '10.5'}
                fontFamily="var(--font-mono)"
                fontWeight={700}
              >
                PF {group.join(' · ')}
              </text>

              {/* Arrival train badge */}
              {isArrHere && (
                <g>
                  <circle cx={154} cy={yc} r={5} fill={isDepHere ? '#146c43' : '#f59e0b'} />
                  <text
                    x={165}
                    y={yc + 3.5}
                    fill={isDepHere ? '#146c43' : '#f8faff'}
                    fontSize="9"
                    fontFamily="var(--font-mono)"
                    fontWeight={700}
                  >
                    ARR PF {pfArr}
                  </text>
                </g>
              )}

              {/* Departure train badge */}
              {isDepHere && (
                <g>
                  <circle cx={322} cy={yc} r={5} fill={traceColor} />
                  <text
                    x={333}
                    y={yc + 3.5}
                    fill={traceColor}
                    fontSize="9"
                    fontFamily="var(--font-mono)"
                    fontWeight={700}
                  >
                    {samePlatform ? 'SAME PF' : `DEP PF ${pfDep}`}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Animated dashed walking path across Foot-Overbridge */}
        {crossFob && (
          <g>
            <path
              d={`M 218 ${yCenter(iArr)} L ${bridgeX} ${yCenter(iArr)} L ${bridgeX} ${yCenter(iDep)} L 315 ${yCenter(iDep)}`}
              fill="none"
              stroke={traceColor}
              strokeWidth={3}
              strokeLinecap="round"
              strokeLinejoin="round"
              className="fob-walk-path"
            />
            <rect
              x={bridgeX - 36}
              y={(yCenter(iArr) + yCenter(iDep)) / 2 - 9}
              width={72}
              height={18}
              rx={2}
              fill={traceColor}
            />
            <text
              x={bridgeX}
              y={(yCenter(iArr) + yCenter(iDep)) / 2 + 3.5}
              textAnchor="middle"
              fill="#f8faff"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
              fontWeight={700}
            >
              {isFar ? 'FAR FOB' : 'CROSS FOB'}
            </text>
          </g>
        )}

        {/* Same-island straight connector (no stairs!) */}
        {sameIsland && (
          <g>
            <line
              x1={222}
              y1={yCenter(iArr)}
              x2={315}
              y2={yCenter(iDep)}
              stroke="#146c43"
              strokeWidth={2.5}
              className="fob-walk-path"
            />
          </g>
        )}

        <text
          x={14}
          y={totalH - 6}
          fill="#526b85"
          fontSize="9"
          fontFamily="var(--font-mono)"
        >
          {crossFob
            ? station.has_elevator
              ? 'FOB CROSSING REQUIRED (LIFT AVAILABLE) — SCALED BY MOBILITY & FOG'
              : 'STAIRS / FOB CROSSING REQUIRED — NO LIFT (+5M ACCESSIBILITY PENALTY)'
            : sameIsland || samePlatform
              ? 'NO FOOT-OVERBRIDGE CLIMB REQUIRED'
              : 'PLATFORM TBD — WIDE UNCERTAINTY APPLIED'}
        </text>
      </svg>
    </div>
  );
}
