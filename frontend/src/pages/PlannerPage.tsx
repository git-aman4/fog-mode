import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Accessibility, ArrowRight, GitFork, Mail, MapPin, Play, Trash2, TrainFront } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { EmptyState, ErrorBanner, LoadingCard } from '../components/StateFeedback';
import { FeatureStrip } from '../components/FeatureStrip';
import { SnowHeadline } from '../components/SnowHeadline';
import { StatusPill } from '../components/StatusPill';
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
  const [corridor, setCorridor] = useState<'all' | 'north' | 'mumbai'>('all');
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
      onToast(err instanceof Error ? err.message : 'Failed to load scenario', 'error');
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

  const exploreReplays = () => {
    const el = document.getElementById('replay');
    if (!el) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
    el.focus({ preventScroll: true });
  };

  const stations = stationsData?.stations ?? [];
  const journeys = journeysData?.journeys ?? [];
  const scenarios = meta?.scenarios ?? [];
  const getCorridor = (scenarioId: string): 'north' | 'mumbai' =>
    scenarioId.startsWith('mumbai_') ? 'mumbai' : 'north';
  const northCount = scenarios.filter((s) => getCorridor(s.scenario_id) === 'north').length;
  const mumbaiCount = scenarios.filter((s) => getCorridor(s.scenario_id) === 'mumbai').length;
  const visibleScenarios = scenarios
    .map((sc, idx) => ({ sc, idx }))
    .filter(({ sc }) => corridor === 'all' || getCorridor(sc.scenario_id) === corridor);

  return (
    <div className="stack-lg page-enter">
      {/* Hero: copy on the left, two-leg trip composer on the right, railway scene behind */}
      <section className="planner-split">
        <div className="hero-copy">
          <span className="hero-kicker">Stay on track, even in the fog</span>
          <SnowHeadline />
          <p className="hero-lede">
            We watch patchy updates and shifting platforms at your junction, stay quiet on
            single-ping glitches, warn honestly during signal blackouts, and flag a backup train
            before it leaves.
          </p>
          <button type="button" className="hero-link" onClick={exploreReplays}>
            <span className="hero-link-icon" aria-hidden="true">
              <Play size={14} fill="currentColor" />
            </span>
            Explore replay scenarios
          </button>
        </div>

        <aside className="composer" aria-labelledby="composer-title">
          <div className="composer-head">
            <h2 id="composer-title" className="composer-title">
              <TrainFront size={20} aria-hidden="true" />
              Two-leg trip composer
            </h2>
            <span className="mono composer-code">FORM FM-02</span>
          </div>

          <div className="station-stamp-row" aria-hidden="true">
            <div className="station-stamp">{origin}</div>
            <ArrowRight size={14} color="var(--ink-muted)" />
            <div className="station-stamp hub">{hub}</div>
            <ArrowRight size={14} color="var(--ink-muted)" />
            <div className="station-stamp">{dest}</div>
          </div>

          <form className="composer-form" onSubmit={handleSubmit}>
            <div className="composer-row">
              <div className="field">
                <label htmlFor="origin">From</label>
                <div className="control">
                  <MapPin className="control-icon" size={16} aria-hidden="true" />
                  <select
                    id="origin"
                    className="select has-icon"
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
              </div>
              <div className="field">
                <label htmlFor="dest">To</label>
                <div className="control">
                  <MapPin className="control-icon" size={16} aria-hidden="true" />
                  <select
                    id="dest"
                    className="select has-icon"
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
              </div>
            </div>

            <div className="composer-row">
              <div className="field">
                <label htmlFor="hub">Via hub</label>
                <div className="control">
                  <GitFork className="control-icon" size={16} aria-hidden="true" />
                  <select
                    id="hub"
                    className="select has-icon"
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
              </div>
              <div className="field">
                <label htmlFor="svc-date">Service date (IST)</label>
                <input
                  id="svc-date"
                  type="date"
                  className="input"
                  value={serviceDate}
                  onChange={(e) => setServiceDate(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="leg1">
                Leg 1 · {origin} → {hub}
              </label>
              <div className="control">
                <TrainFront className="control-icon" size={16} aria-hidden="true" />
                <select
                  id="leg1"
                  className="select has-icon"
                  value={leg1No}
                  onChange={(e) => setLeg1No(e.target.value)}
                >
                  {(leg1Query.data?.trains ?? []).length === 0 && (
                    <option value="">
                      No direct sample train on {origin} → {hub}
                    </option>
                  )}
                  {(leg1Query.data?.trains ?? []).map((t) => (
                    <option key={t.train_no} value={t.train_no}>
                      {t.train_no} · {t.train_name} (
                      {formatIstTime(t.sched_dep_utc).replace(' IST', '')}→
                      {formatIstTime(t.sched_arr_utc).replace(' IST', '')})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field">
              <label htmlFor="leg2">
                Leg 2 · {hub} → {dest}
              </label>
              <div className="control">
                <TrainFront className="control-icon" size={16} aria-hidden="true" />
                <select
                  id="leg2"
                  className="select has-icon"
                  value={leg2No}
                  onChange={(e) => setLeg2No(e.target.value)}
                >
                  {(leg2Query.data?.trains ?? []).length === 0 && (
                    <option value="">
                      No direct sample train on {hub} → {dest}
                    </option>
                  )}
                  {(leg2Query.data?.trains ?? []).map((t) => (
                    <option key={t.train_no} value={t.train_no}>
                      {t.train_no} · {t.train_name} (
                      {formatIstTime(t.sched_dep_utc).replace(' IST', '')}, PF {t.platform ?? '?'})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="composer-row composer-row-mobility">
              <div className="field">
                <label htmlFor="profile">Passenger mobility</label>
                <div className="control">
                  <Accessibility className="control-icon" size={16} aria-hidden="true" />
                  <select
                    id="profile"
                    className="select has-icon"
                    value={profile}
                    onChange={(e) => setProfile(e.target.value)}
                  >
                    {(meta?.mobility_profiles ?? []).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="field">
                <span id="cushion-label" className="field-label">
                  Extra cushion
                </span>
                <div className="segmented-row" role="group" aria-labelledby="cushion-label">
                  {(meta?.extra_cushions ?? [0, 5, 10]).map((m) => (
                    <button
                      key={m}
                      type="button"
                      className={`seg-btn mono ${cushion === m ? 'selected' : ''}`}
                      aria-pressed={cushion === m}
                      onClick={() => setCushion(m)}
                    >
                      +{m}m
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="field">
              <label htmlFor="notify-email">Alert email (optional)</label>
              <div className="control">
                <Mail className="control-icon" size={16} aria-hidden="true" />
                <input
                  id="notify-email"
                  type="email"
                  className="input has-icon"
                  placeholder="you@uni.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </div>

            {formErr && <ErrorBanner message={formErr} />}

            <button
              type="submit"
              className="btn btn-primary btn-track"
              disabled={createMut.isPending}
            >
              {createMut.isPending ? 'Saving trip...' : 'Track Journey'}
              <ArrowRight size={16} aria-hidden="true" />
            </button>
          </form>
        </aside>
      </section>

      <FeatureStrip />

      {/* Replay scenarios (moved out of the hero; same handlers) */}
      <section id="replay" className="replay-section stack-sm" tabIndex={-1} aria-labelledby="replay-title">
        <div className="row-between">
          <h2 id="replay-title" className="section-title">
            Replay scenarios
          </h2>
          <span className="mono muted" style={{ fontSize: 11 }}>
            {visibleScenarios.length} / {scenarios.length} curated scenarios
          </span>
        </div>

        <div className="corridor-tabs" role="tablist" aria-label="Filter replay scenarios by corridor">
          <button
            type="button"
            role="tab"
            aria-selected={corridor === 'all'}
            className={`corridor-tab ${corridor === 'all' ? 'active' : ''}`}
            onClick={() => setCorridor('all')}
          >
            All ({scenarios.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={corridor === 'north'}
            className={`corridor-tab ${corridor === 'north' ? 'active' : ''}`}
            onClick={() => setCorridor('north')}
          >
            North India Fog ({northCount})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={corridor === 'mumbai'}
            className={`corridor-tab ${corridor === 'mumbai' ? 'active' : ''}`}
            onClick={() => setCorridor('mumbai')}
          >
            Mumbai Locals ({mumbaiCount})
          </button>
        </div>

        <div className="stub-list">
          {visibleScenarios.map(({ sc, idx }, listIdx) => {
            const isFeatured = sc.scenario_id === 'fog_night';
            const scCorridor = getCorridor(sc.scenario_id);
            const isOddLast =
              visibleScenarios.length % 2 === 1 && listIdx === visibleScenarios.length - 1;
            return (
              <button
                key={sc.scenario_id}
                type="button"
                className={`ticket-stub ${isFeatured ? 'featured' : ''} ${isOddLast ? 'span-wide' : ''}`}
                disabled={loadReplayMut.isPending}
                onClick={() => loadReplayMut.mutate(sc.scenario_id)}
              >
                <span className="stub-index">{String(idx + 1).padStart(2, '0')}</span>
                <span style={{ minWidth: 0 }}>
                  <span className="stub-corridor">
                    {scCorridor === 'mumbai' ? 'Mumbai Suburban' : 'North India Fog'}
                  </span>
                  <span className="stub-title" style={{ display: 'block' }}>
                    {sc.title}
                  </span>
                  <span className="stub-meta" style={{ display: 'block' }}>
                    {sc.description}
                  </span>
                </span>
                <span className="stub-cta">
                  {loadReplayMut.isPending ? 'Loading' : 'Load'}
                  <ArrowRight size={13} aria-hidden="true" />
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Bottom Ruled Active Trips Ledger */}
      <section className="rule-top-strong stack-sm">
        <div className="row-between">
          <h2 className="section-kicker">Tracked Journeys Ledger</h2>
          <span className="mono muted" style={{ fontSize: 11 }}>
            {journeys.length} active
          </span>
        </div>

        {journeysLoading ? (
          <LoadingCard lines={3} />
        ) : journeys.length === 0 ? (
          <EmptyState
            title="No trips on the board"
            description="Select one of the replay ticket stubs above or compose a custom two-leg trip to begin monitoring."
          />
        ) : (
          <div className="sheet ledger-wrap" style={{ padding: '4px 16px' }}>
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Route</th>
                  <th>Trains</th>
                  <th>Description</th>
                  <th>Miss Risk</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {journeys.map((j) => (
                  <tr key={j.journey_id}>
                    <td className="mono nowrap" style={{ fontWeight: 700 }}>
                      {j.origin} → {j.interchange_station} → {j.destination}
                    </td>
                    <td className="mono nowrap muted" style={{ fontSize: 12 }}>
                      {j.legs[0].train_no} + {j.legs[1].train_no}
                    </td>
                    <td className="secondary" style={{ fontSize: 12.5 }}>
                      {j.label}
                    </td>
                    <td className="mono nowrap" style={{ fontWeight: 700 }}>
                      {formatPct(j.p_miss)}
                    </td>
                    <td className="nowrap">
                      <StatusPill status={j.status} />
                    </td>
                    <td className="nowrap" style={{ textAlign: 'right' }}>
                      <div className="row-wrap" style={{ justifyContent: 'flex-end', gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => navigate(`/journeys/${j.journey_id}`)}
                        >
                          Open
                          <ArrowRight size={12} aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm btn-quiet"
                          aria-label={`Delete ${j.label}`}
                          onClick={() => deleteMut.mutate(j.journey_id)}
                        >
                          <Trash2 size={13} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
