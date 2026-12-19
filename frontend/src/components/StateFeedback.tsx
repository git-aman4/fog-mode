import { AlertCircle, TrainFront } from 'lucide-react';

export function LoadingCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="sheet stack-sm" aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className="skeleton"
          style={{ width: idx === 0 ? '42%' : idx === lines - 1 ? '70%' : '100%' }}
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
        <button type="button" className="btn btn-sm btn-quiet" onClick={onRetry}>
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
    <div className="empty-state">
      <TrainFront size={26} color="var(--ink-muted)" aria-hidden="true" />
      <h3 className="display" style={{ fontSize: 22, textTransform: 'uppercase' }}>
        {title}
      </h3>
      <p className="muted" style={{ maxWidth: 440, fontSize: 13.5 }}>
        {description}
      </p>
      {action}
    </div>
  );
}
