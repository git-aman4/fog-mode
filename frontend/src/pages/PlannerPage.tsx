import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, Play, Sparkles, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { StatusPill } from '../components/StatusPill';
import { EmptyState, ErrorBanner, LoadingCard } from '../components/StateFeedback';
import { useJourneys, useMeta, useStations } from '../hooks/useQueries';
import { formatIstTime, formatPct, todayIstIso } from '../utils/format';

export function PlannerPage({
  onToast,
}: {
  onToast: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const { data: stationsData } = useStations();
  const { data: journeysData, isLoading: journeysLoading } = useJourneys();

  const [origin, setOrigin] = useState('NDLS');
  const [hub, setHub] = useState('CNB');
  const [dest, setDest] = useState('BSB');
  const [serviceDate, setServiceDate] = useState(todayIstIso());
  const [leg1No, setLeg1No] = useState('');
  const [leg2No, setLeg2No] = useState('');
  const [profile, setProfile] = useState('heavy_winter_luggage');
  const [cushion, setCushion] = useState(0);
  const [email, setEmail] = useState('');
  const [formErr, setFormErr] = useState<string | null>(null);

  const leg1Query = useQuery({
    queryKey: ['trains', origin, hub, serviceDate],
    queryFn: () => api.searchTrains(origin, hub, serviceDate),
    enabled: Boolean(origin && hub && origin !== hub && serviceDate),
  });

  const leg2Query = useQuery({
    queryKey: ['trains', hub, dest, serviceDate],
    queryFn: () => api.searchTrains(hub, dest, serviceDate),
    enabled: Boolean(hub && dest && hub !== dest && serviceDate),
  });

  useEffect(() => {
    const list = leg1Query.data?.trains ?? [];
    if (list.length > 0 && !list.some((t) => t.train_no === leg1No)) {
      setLeg1No(list[0].train_no);
    } else if (list.length === 0) {
      setLeg1No('');
    }
  }, [leg1Query.data, leg1No]);

  useEffect(() => {
    const list = leg2Query.data?.trains ?? [];
    if (list.length > 0 && !list.some((t) => t.train_no === leg2No)) {
      setLeg2No(list[0].train_no);
    } else if (list.length === 0) {
      setLeg2No('');
    }
  }, [leg2Query.data, leg2No]);

  const loadReplayMut = useMutation({
    mutationFn: (scenarioId: string) => api.loadReplay(scenarioId, false),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['journeys'] });
      qc.invalidateQueries({ queryKey: ['alerts'] });
      onToast(`Loaded ${res.journey.label}`, 'success');
      navigate(`/journeys/${res.journey.journey_id}`);
    },
    onError: (err) => {
      onToast(err instanceof Error ? err.message : 'Failed to load demo', 'error');
    },
  });

  const createMut = useMutation({
    mutationFn: api.createJourney,
    onSuccess: (res) => {
      setFormErr(null);
      qc.invalidateQueries({ queryKey: ['journeys'] });
      onToast('Journey saved and monitoring started.', 'success');
      navigate(`/journeys/${res.journey.journey_id}`);
    },
    onError: (err) => {
      setFormErr(err instanceof ApiError ? err.message : 'Could not create journey.');
    },
  });

  const deleteMut = useMutation({
    mutationFn: api.deleteJourney,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['journeys'] });
      qc.invalidateQueries({ queryKey: ['alerts'] });
      onToast('Journey deleted.', 'info');
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormErr(null);
    if (origin === hub || hub === dest || origin === dest) {
      setFormErr('Origin, interchange hub, and destination must all be distinct stations.');
      return;
    }
    if (!leg1No || !leg2No) {
      setFormErr('Select a train for both legs of the journey.');
      return;
    }
    createMut.mutate({
      service_date: serviceDate,
      origin,
      interchange_station: hub,
      destination: dest,
      leg1_train_no: leg1No,
      leg2_train_no: leg2No,
      passenger_profile: profile,
      extra_cushion_min: cushion,
      notify_email: email.trim() || undefined,
    });
  };

  const stations = stationsData?.stations ?? [];
  const journeys = journeysData?.journeys ?? [];
  const scenarios = meta?.scenarios ?? [];

  return (
    <div className="stack-lg">
      <section className="hero-card">
        <div className="row-wrap">
          <span className="badge-chip live">
            <Sparkles size={11} aria-hidden="true" />
            Winter Hacks · Fog Mode
          </span>
          <span className="badge-chip">EventBridge · Lambda · DynamoDB · SNS</span>
        </div>
        <h1 className="hero-title">
          Know <em style={{ fontStyle: 'normal', color: 'var(--accent-frost)' }}>when</em> to warn
          through winter fog — before the backup train leaves.
        </h1>
        <p className="secondary" style={{ maxWidth: 680 }}>
          Enter two connecting legs on North India&apos;s fog corridor. Fog Mode suppresses glitchy
          single pings, warns honestly during signal blackouts, models variable platform-change
          times, and tells you when to switch services.
        </p>
        <div className="row-wrap">
          <button
            type="button"
            className="btn btn-primary"
            disabled={loadReplayMut.isPending}
            onClick={() => loadReplayMut.mutate('fog_night')}
          >
            <Play size={15} aria-hidden="true" />
            {loadReplayMut.isPending ? 'Loading Demo...' : 'Launch Fog Night Demo'}
          </button>
          {scenarios
            .filter((s) => s.scenario_id !== 'fog_night')
            .map((sc) => (
              <button
                key={sc.scenario_id}
                type="button"
                className="btn"
                disabled={loadReplayMut.isPending}
                onClick={() => loadReplayMut.mutate(sc.scenario_id)}
              >
                {sc.title.split('·')[0].trim()}
              </button>
            ))}
        </div>
      </section>

      <section className="card stack-md">
        <div className="row-between">
          <h2 className="section-title">Plan a Custom Two-Leg Trip</h2>
          <span className="muted" style={{ fontSize: 12 }}>
            Curated Indo-Gangetic sample corridor
          </span>
        </div>

        <form className="stack-md" onSubmit={handleSubmit}>
          <div className="grid-4">
            <div className="field">
              <label htmlFor="origin">Origin</label>
              <select
                id="origin"
                className="select"
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
              >
                {stations.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="hub">Interchange Hub</label>
              <select
                id="hub"
                className="select"
                value={hub}
                onChange={(e) => setHub(e.target.value)}
              >
                {stations.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} · {s.name} ({s.platforms} PF)
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="dest">Destination</label>
              <select
                id="dest"
                className="select"
                value={dest}
                onChange={(e) => setDest(e.target.value)}
              >
                {stations.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} · {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="svc-date">Service Date (IST)</label>
              <input
                id="svc-date"
                type="date"
                className="input mono"
                value={serviceDate}
                onChange={(e) => setServiceDate(e.target.value)}
              />
            </div>
          </div>

          <div className="grid-2">
            <div className="field">
              <label htmlFor="leg1">Leg 1 Train ({origin} → {hub})</label>
              <select
                id="leg1"
                className="select mono"
                value={leg1No}
                onChange={(e) => setLeg1No(e.target.value)}
              >
                {(leg1Query.data?.trains ?? []).length === 0 && (
                  <option value="">No direct sample train on {origin} → {hub}</option>
                )}
                {(leg1Query.data?.trains ?? []).map((t) => (
                  <option key={t.train_no} value={t.train_no}>
                    {t.train_no} · {t.train_name} ({formatIstTime(t.sched_dep_utc)} →{' '}
                    {formatIstTime(t.sched_arr_utc)})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="leg2">Leg 2 Train ({hub} → {dest})</label>
              <select
                id="leg2"
                className="select mono"
                value={leg2No}
                onChange={(e) => setLeg2No(e.target.value)}
              >
                {(leg2Query.data?.trains ?? []).length === 0 && (
                  <option value="">No direct sample train on {hub} → {dest}</option>
                )}
                {(leg2Query.data?.trains ?? []).map((t) => (
                  <option key={t.train_no} value={t.train_no}>
                    {t.train_no} · {t.train_name} ({formatIstTime(t.sched_dep_utc).replace(' IST', '')}, PF{' '}
                    {t.platform ?? '?'})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid-2">
            <div className="field">
              <span id="mobility-label" className="field-label">
                Passenger Mobility Profile (scales transfer time)
              </span>
              <div className="mobility-group" role="group" aria-labelledby="mobility-label">
                {(meta?.mobility_profiles ?? []).map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`chip ${profile === p.id ? 'selected' : ''}`}
                    onClick={() => setProfile(p.id)}
                  >
                    {p.label} <span className="mono">×{p.multiplier}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="field">
                <span id="cushion-label" className="field-label">
                  Extra Cushion
                </span>
                <div className="chip-group" role="group" aria-labelledby="cushion-label">
                  {(meta?.extra_cushions ?? [0, 5, 10]).map((m) => (
                    <button
                      key={m}
                      type="button"
                      className={`chip mono ${cushion === m ? 'selected' : ''}`}
                      onClick={() => setCushion(m)}
                    >
                      +{m}m
                    </button>
                  ))}
                </div>
              </div>
              <div className="field">
                <label htmlFor="notify-email">Alert Email (optional)</label>
                <input
                  id="notify-email"
                  type="email"
                  className="input"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </div>
          </div>

          {formErr && <ErrorBanner message={formErr} />}

          <div>
            <button type="submit" className="btn btn-primary" disabled={createMut.isPending}>
              {createMut.isPending ? 'Creating Trip...' : 'Start Monitoring Trip'}
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </form>
      </section>

      <section className="stack-md">
        <div className="row-between">
          <h2 className="section-title">Tracked Journeys</h2>
          <span className="mono muted" style={{ fontSize: 12 }}>
            {journeys.length} saved
          </span>
        </div>

        {journeysLoading ? (
          <LoadingCard lines={3} />
        ) : journeys.length === 0 ? (
          <EmptyState
            title="No trips tracked yet"
            description="Launch the Fog Night Demo above to see how Fog Mode suppresses glitch spikes, warns through signal blackouts, and handles platform shifts."
          />
        ) : (
          <div className="grid-2">
            {journeys.map((j) => (
              <div key={j.journey_id} className="card stack-sm">
                <div className="row-between">
                  <span className="route-code">
                    {j.origin} → {j.interchange_station} → {j.destination}
                  </span>
                  <StatusPill status={j.status} />
                </div>
                <p className="secondary" style={{ fontSize: 13 }}>
                  {j.label}
                </p>
                <div className="row-between mono muted" style={{ fontSize: 12 }}>
                  <span>
                    {j.legs[0].train_no} + {j.legs[1].train_no}
                  </span>
                  <span>P(miss): {formatPct(j.p_miss)}</span>
                </div>
                <div className="row-between" style={{ marginTop: 4 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => navigate(`/journeys/${j.journey_id}`)}
                  >
                    Open Dashboard
                    <ArrowRight size={13} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    aria-label={`Delete ${j.label}`}
                    onClick={() => deleteMut.mutate(j.journey_id)}
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
