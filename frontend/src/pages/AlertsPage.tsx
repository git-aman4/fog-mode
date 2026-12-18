import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Bell, Check, Cloud, Mail } from 'lucide-react';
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
      onToast('Subscription request submitted.', 'success');
    },
    onError: (err) => {
      onToast(err instanceof Error ? err.message : 'Subscription failed', 'error');
    },
  });

  const alerts = data?.alerts ?? [];

  return (
    <div className="stack-lg">
      <section className="card stack-md">
        <div className="row-between">
          <div className="row-wrap">
            <Bell size={18} color="var(--accent-frost)" aria-hidden="true" />
            <h1 className="hero-title" style={{ fontSize: 22 }}>
              Alert Inbox
            </h1>
            {(data?.unread_count ?? 0) > 0 && (
              <span className="nav-count">{data?.unread_count} unread</span>
            )}
          </div>
          <div className="chip-group">
            <button
              type="button"
              className={`chip ${!unreadOnly ? 'selected' : ''}`}
              onClick={() => setUnreadOnly(false)}
            >
              All
            </button>
            <button
              type="button"
              className={`chip ${unreadOnly ? 'selected' : ''}`}
              onClick={() => setUnreadOnly(true)}
            >
              Unread
            </button>
          </div>
        </div>

        {isLoading ? (
          <LoadingCard lines={3} />
        ) : alerts.length === 0 ? (
          <EmptyState
            title="Inbox is quiet"
            description="Fog Mode only emits alerts on actionable risk transitions, foggy blind spots, platform shifts, and confirmed recovery — never single glitches."
          />
        ) : (
          <div className="stack-sm">
            {alerts.map((a) => (
              <div key={`${a.journey_id}-${a.sk_ts_id}`} className="card-elevated stack-sm">
                <div className="row-between">
                  <div className="row-wrap">
                    <StatusPill status={a.event_type} />
                    <span className="badge-chip">{a.station}</span>
                    {a.resolved_at_utc && <span className="badge-chip live">RESOLVED</span>}
                    {a.is_simulated && <span className="badge-chip sim">SIMULATED</span>}
                  </div>
                  <span className="mono muted" style={{ fontSize: 12 }}>
                    {formatIstTime(a.created_at_utc, true)}
                  </span>
                </div>

                <p className="secondary" style={{ fontSize: 13 }}>
                  {a.message}
                </p>

                <div className="row-between">
                  <div className="row-wrap mono muted" style={{ fontSize: 11 }}>
                    <span>P(miss) {formatPct(a.p_miss)}</span>
                    <span aria-hidden="true">·</span>
                    <span>buf P50 {formatSignedMin(a.buffer_p50_min)}</span>
                    <span aria-hidden="true">·</span>
                    <span>SNS: {a.sns_message_id || 'pending'}</span>
                  </div>
                  <div className="row-wrap">
                    <Link to={`/journeys/${a.journey_id}`} className="btn btn-sm btn-ghost">
                      Open Trip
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
                        <Check size={13} aria-hidden="true" />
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

      <section className="grid-2">
        <div className="card stack-md">
          <div className="row-wrap">
            <Mail size={16} color="var(--accent-frost)" aria-hidden="true" />
            <h2 className="section-title">Subscribe to Amazon SNS Email Alerts</h2>
          </div>
          <p className="muted" style={{ fontSize: 13 }}>
            Subscriptions apply an SNS <code className="mono">MessageAttributes</code> filter policy
            so you only receive actionable events (never WATCH noise or glitches). Check Spam /
            Promotions for AWS&apos;s confirmation link.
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

        <div className="card stack-sm">
          <div className="row-wrap">
            <Cloud size={16} color="var(--accent-frost)" aria-hidden="true" />
            <h2 className="section-title">Runtime &amp; Data Provenance</h2>
          </div>
          <div className="row-between mono" style={{ fontSize: 12 }}>
            <span className="muted">Storage mode</span>
            <span>{health?.storage_mode ?? '...'}</span>
          </div>
          <div className="row-between mono" style={{ fontSize: 12 }}>
            <span className="muted">AWS region</span>
            <span>{health?.region ?? 'local'}</span>
          </div>
          <div className="row-between mono" style={{ fontSize: 12 }}>
            <span className="muted">Rail provider</span>
            <span>{meta?.provider ?? 'replay-sim'}</span>
          </div>
          <hr className="divider" />
          <p className="muted" style={{ fontSize: 12 }}>
            {meta?.disclaimer}
          </p>
          <p className="muted" style={{ fontSize: 12 }}>
            {meta?.weather_attribution} · SMS/India TRAI DLT noted as production channel extension;
            SNS Email runs live globally.
          </p>
        </div>
      </section>
    </div>
  );
}
