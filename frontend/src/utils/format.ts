const IST_FMT = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

const IST_DATE_FMT = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata',
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

export function formatIstTime(isoUtc: string | null | undefined, includeDate = false): string {
  if (!isoUtc) return '--:--';
  const dt = new Date(isoUtc);
  if (Number.isNaN(dt.getTime())) return '--:--';
  return `${(includeDate ? IST_DATE_FMT : IST_FMT).format(dt)} IST`;
}

export function formatPct(prob: number | null | undefined): string {
  if (prob === null || prob === undefined) return '--';
  return `${Math.round(prob * 100)}%`;
}

export function formatSignedMin(val: number | null | undefined): string {
  if (val === null || val === undefined) return '--';
  const rounded = Math.round(val * 10) / 10;
  return `${rounded >= 0 ? '+' : ''}${rounded.toFixed(rounded % 1 === 0 ? 0 : 1)}m`;
}

export function formatStatusLabel(code: string): string {
  return code.replace(/_/g, ' ');
}

export function todayIstIso(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
  return parts;
}
