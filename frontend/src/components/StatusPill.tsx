import {
  AlertTriangle,
  CheckCircle2,
  CloudOff,
  HelpCircle,
  ShieldAlert,
  Shuffle,
} from 'lucide-react';
import { formatStatusLabel } from '../utils/format';

export function StatusPill({ status }: { status: string }) {
  const renderIcon = () => {
    switch (status) {
      case 'SAFE':
      case 'RECOVERED':
        return <CheckCircle2 size={12} aria-hidden="true" />;
      case 'BLIND_SPOT':
      case 'PATCHY_GAP':
      case 'DARK':
        return <CloudOff size={12} aria-hidden="true" />;
      case 'PLATFORM_SHIFT_AT_RISK':
        return <Shuffle size={12} aria-hidden="true" />;
      case 'HIGH_RISK':
      case 'CRITICAL':
      case 'MISSED':
        return <ShieldAlert size={12} aria-hidden="true" />;
      case 'WATCH':
      case 'IN_APP_WATCH':
        return <AlertTriangle size={12} aria-hidden="true" />;
      default:
        return <HelpCircle size={12} aria-hidden="true" />;
    }
  };

  return (
    <span className={`status-pill status-${status}`}>
      {renderIcon()}
      {formatStatusLabel(status)}
    </span>
  );
}
