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
        return <CheckCircle2 size={11} aria-hidden="true" />;
      case 'BLIND_SPOT':
      case 'PATCHY_GAP':
      case 'DARK':
        return <CloudOff size={11} aria-hidden="true" />;
      case 'PLATFORM_SHIFT_AT_RISK':
        return <Shuffle size={11} aria-hidden="true" />;
      case 'HIGH_RISK':
      case 'CRITICAL':
      case 'MISSED':
        return <ShieldAlert size={11} aria-hidden="true" />;
      case 'WATCH':
      case 'IN_APP_WATCH':
        return <AlertTriangle size={11} aria-hidden="true" />;
      default:
        return <HelpCircle size={11} aria-hidden="true" />;
    }
  };

  return (
    <span className={`status-stamp status-${status}`}>
      {renderIcon()}
      {formatStatusLabel(status)}
    </span>
  );
}
