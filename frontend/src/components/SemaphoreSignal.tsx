/**
 * Authentic Indian Railways 3-aspect semaphore signal lamp.
 * Used as both the masthead mark (`size="mini"`) and the live board aspect indicator.
 */
export function SemaphoreSignal({
  status = 'SAFE',
  size = 'board',
}: {
  status?: string;
  size?: 'mini' | 'board';
}) {
  const isDanger =
    status === 'CRITICAL' || status === 'MISSED' || status === 'PLATFORM_SHIFT_AT_RISK';
  const isHigh = status === 'HIGH_RISK';
  const isWarn = status === 'WATCH' || status === 'IN_APP_WATCH' || status === 'BLIND_SPOT';
  const isBlind = status === 'BLIND_SPOT' || status === 'PATCHY_GAP' || status === 'DARK';
  const isSafe = status === 'SAFE' || status === 'RECOVERED';

  const redOn = isDanger;
  const amberOn = isHigh || isWarn || isBlind;
  const greenOn = isSafe;

  if (size === 'mini') {
    return (
      <svg width="16" height="32" viewBox="0 0 16 32" aria-hidden="true">
        <rect
          x="1"
          y="1"
          width="14"
          height="30"
          rx="3"
          fill="#141512"
          stroke="#2e2f28"
          strokeWidth="1"
        />
        <circle cx="8" cy="8" r="2.7" fill="#b8251a" />
        <circle cx="8" cy="16" r="2.7" fill="#f5b83d" />
        <circle cx="8" cy="24" r="2.7" fill="#2c7a52" />
      </svg>
    );
  }

  return (
    <svg
      width="38"
      height="88"
      viewBox="0 0 38 88"
      role="img"
      aria-label={`Signal aspect for ${status.replace(/_/g, ' ')}`}
    >
      <title>Signal aspect: {status.replace(/_/g, ' ')}</title>
      {/* Mast */}
      <rect x="16" y="78" width="6" height="10" fill="#2e2f28" />
      {/* Housing */}
      <rect
        x="4"
        y="3"
        width="30"
        height="76"
        rx="12"
        fill="#1e1f1a"
        stroke="#3e3f37"
        strokeWidth="1.5"
      />
      {/* Red lamp (Stop / Missed / Shift) */}
      {redOn && (
        <circle
          cx="19"
          cy="19"
          r="9"
          fill="none"
          stroke="#ef4444"
          strokeWidth="1.8"
          className="signal-pulse-ring"
        />
      )}
      <circle
        cx="19"
        cy="19"
        r="7.5"
        fill={redOn ? '#ef4444' : '#3a1b19'}
        stroke={redOn ? '#fca5a5' : '#2c221f'}
        strokeWidth="1"
      />
      {/* Amber lamp (Caution / Blind Spot) */}
      {isBlind && (
        <circle
          cx="19"
          cy="41"
          r="9"
          fill="none"
          stroke="#f5b83d"
          strokeWidth="1.8"
          strokeDasharray="4 3"
          className="signal-pulse-ring"
        />
      )}
      <circle
        cx="19"
        cy="41"
        r="7.5"
        fill={amberOn ? '#f5b83d' : '#3a3019'}
        stroke={amberOn ? '#fde68a' : '#2d281f'}
        strokeWidth="1"
      />
      {/* Green lamp (Clear / Safe) */}
      <circle
        cx="19"
        cy="63"
        r="7.5"
        fill={greenOn ? '#22c55e' : '#182f22'}
        stroke={greenOn ? '#86efac' : '#1e2c24'}
        strokeWidth="1"
      />
    </svg>
  );
}
