import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, Mail } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { EmptyState, LoadingCard } from '../components/StateFeedback';
import { StatusPill } from '../components/StatusPill';
import { useAlerts, useHealth, useMeta } from '../hooks/useQueries';
import { formatIstTime, formatPct, formatSignedMin } from '../utils/format';

export function AlertsPage({
  onToast,
}: {
  onToast: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}) {
  const qc = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [subEmail, setSubEmail] = useState('');
  const [subResult, setSubResult] = useState<string | null>(null);

  const { data, isLoading } = useAlerts(unreadOnly);
  const { data: health } = useHealth();
  const { data: meta } = useMeta();

  const ackMut = useMutation({
    mutationFn: ({ journeyId, skTsId }: { journeyId: string; skTsId: string }) =>
      api.ackAlert(journeyId, skTsId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['alerts'] });
      onToast('Alert acknowledged.', 'success');
    },
  });

  const subMut = useMutation({
    mutationFn: api.subscribeEmail,
    onSuccess: (res) => {
      setSubResult(res.message);
      setSubEmail('');
      onToast('SNS subscription request sent.', 'success');
    },
    onError: (err) => {
      onToast(err instanceof Error ? err.message : 'Subscription failed', 'error');
    },
  });

  const alerts = data?.alerts ?? [];

  return (
    <div className="stack-lg page-enter">
      <div className="row-between">
        <div className="stack-xs">
          <h1 className="page-title">
            Alert Inbox {(data?.unread_count ?? 0) > 0 && `(${data?.unread_count})`}
          </h1>
          <p className="secondary" style={{ fontSize: 13.5 }}>
            Actionable alerts only — glitches, oscillations, and minor WATCH dips stay quiet.
          </p>
        </div>

        <div className="segmented-row" style={{ width: 170, gridTemplateColumns: '1fr 1fr' }}>
          <button
            type="button"
            className={`seg-btn ${!unreadOnly ? 'selected' : ''}`}
            onClick={() => setUnreadOnly(false)}
          >
            All
          </button>
          <button
            type="button"
            className={`seg-btn ${unreadOnly ? 'selected' : ''}`}
            onClick={() => setUnreadOnly(true)}
          >
            Unread
          </button>
        </div>
      </div>

      <section>
        {isLoading ? (
          <LoadingCard lines={3} />
        ) : alerts.length === 0 ? (
          <EmptyState
            title="Line clear — inbox quiet"
            description="Alerts appear only for actionable risk transitions, foggy blackouts, platform shifts, or confirmed recovery."
          />
        ) : (
          <div className="sheet" style={{ padding: 0 }}>
            {alerts.map((a) => (
              <div key={`${a.journey_id}-${a.sk_ts_id}`} className={`alert-row sev-${a.severity}`}>
                <div className="row-between">
                  <div className="row-wrap">
                    <StatusPill status={a.event_type} />
                    <span className="inline-badge">{a.station}</span>
                    {a.resolved_at_utc && (
                      <span className="status-stamp status-SAFE">RESOLVED</span>
                    )}
                    {a.is_simulated && <span className="inline-badge">SIMULATED</span>}
                  </div>
                  <span className="mono muted" style={{ fontSize: 11.5 }}>
                    {formatIstTime(a.created_at_utc, true)}
                  </span>
                </div>

                <p className="secondary" style={{ fontSize: 13.5 }}>
                  {a.message}
                </p>

                <div className="row-between">
                  <div className="row-wrap mono muted" style={{ fontSize: 11, gap: '4px 12px' }}>
                    <span>P(miss) {formatPct(a.p_miss)}</span>
                    <span>buf P50 {formatSignedMin(a.buffer_p50_min)}</span>
                    <span>SNS: {a.sns_message_id || 'pending'}</span>
                  </div>
                  <div className="row-wrap">
                    <Link to={`/journeys/${a.journey_id}`} className="btn btn-sm btn-quiet">
                      Open Board
                    </Link>
                    {!a.acknowledged_at_utc && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={ackMut.isPending}
                        onClick={() =>
                          ackMut.mutate({ journeyId: a.journey_id, skTsId: a.sk_ts_id })
                        }
                      >
                        <Check size={12} aria-hidden="true" />
                        Acknowledge
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="board-split">
        <div className="board-split-pane stack-sm">
          <div className="row-wrap">
            <Mail size={15} aria-hidden="true" />
            <span className="section-kicker">Amazon SNS Email Dispatch Registration</span>
          </div>
          <p className="secondary" style={{ fontSize: 13 }}>
            Registers your email with an SNS <code className="mono">MessageAttributes</code> filter
            policy so only actionable events arrive (never WATCH flickers). Check Spam / Promotions
            for AWS&apos;s confirmation link.
          </p>
          <form
            className="row-wrap"
            onSubmit={(e) => {
              e.preventDefault();
              if (subEmail.trim()) subMut.mutate(subEmail.trim());
            }}
          >
            <input
              id="subscribe-email"
              name="email"
              type="email"
              aria-label="Email address for Amazon SNS alerts"
              required
              className="input"
              style={{ flex: 1, minWidth: 200 }}
              placeholder="student@university.edu"
              value={subEmail}
              onChange={(e) => setSubEmail(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" disabled={subMut.isPending}>
              {subMut.isPending ? 'Sending...' : 'Subscribe'}
            </button>
          </form>
          {subResult && <div className="warning-note">{subResult}</div>}
        </div>

        <div className="board-split-pane stack-xs">
          <span className="section-kicker">System Provenance &amp; AWS Manifest</span>
          <div style={{ marginTop: 4 }}>
            <div className="manifest-row">
              <span className="muted">Storage engine</span>
              <span className="mono">{health?.storage_mode ?? '...'}</span>
            </div>
            <div className="manifest-row">
              <span className="muted">AWS region</span>
              <span className="mono">{health?.region ?? 'local'}</span>
            </div>
            <div className="manifest-row">
              <span className="muted">Rail data provider</span>
              <span className="mono">{meta?.provider ?? 'replay-sim'}</span>
            </div>
            <div className="manifest-row">
              <span className="muted">AWS stack</span>
              <span className="mono" style={{ textAlign: 'right' }}>
                EventBridge · Lambda · DynamoDB · SNS
              </span>
            </div>
            <div className="manifest-row">
              <span className="muted">Weather attribution</span>
              <span className="mono">Open-Meteo (CC BY 4.0)</span>
            </div>
          </div>
          <p className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>
            {meta?.disclaimer} SMS delivery in India requires TRAI DLT registration; SNS Email runs
            live globally.
          </p>
        </div>
      </section>
    </div>
  );
}
