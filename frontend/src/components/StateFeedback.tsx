import { AlertCircle, CloudRainWind } from 'lucide-react';

export function LoadingCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="card stack-sm" aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className="skeleton"
          style={{ width: idx === 0 ? '45%' : idx === lines - 1 ? '72%' : '100%' }}
        />
      ))}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="error-banner row-between" role="alert">
      <span className="row-wrap">
        <AlertCircle size={15} aria-hidden="true" />
        <span>{message}</span>
      </span>
      {onRetry && (
        <button type="button" className="btn btn-sm btn-ghost" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="card empty-state">
      <CloudRainWind size={32} color="var(--accent-frost)" aria-hidden="true" />
      <h3>{title}</h3>
      <p className="muted" style={{ maxWidth: 420 }}>
        {description}
      </p>
      {action}
    </div>
  );
}
