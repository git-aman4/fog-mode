import { Bell, Compass, GitCompare, Radio, TrainFront } from 'lucide-react';
import { NavLink, useLocation } from 'react-router-dom';
import { useAlerts, useAssessment, useJourneys, useMeta } from '../hooks/useQueries';
import type { ToastItem } from '../hooks/useToast';
import { ProvenanceBanner } from './ProvenanceBanner';

export function Layout({
  children,
  toasts,
}: {
  children: React.ReactNode;
  toasts: ToastItem[];
}) {
  const { data: meta } = useMeta();
  const { data: alertsData } = useAlerts(false);
  const { data: journeysData } = useJourneys();
  const location = useLocation();
  const match = location.pathname.match(/^\/journeys\/([^/]+)/);
  const activeJourneyId = match?.[1];
  const latestJourneyId = activeJourneyId ?? journeysData?.journeys[0]?.journey_id;
  const { data: activeAssess } = useAssessment(activeJourneyId);

  const isHome = location.pathname === '/';
  const unread = alertsData?.unread_count ?? 0;
  const dashPath = latestJourneyId ? `/journeys/${latestJourneyId}` : null;
  const auditPath = latestJourneyId ? `/journeys/${latestJourneyId}/audit` : null;

  return (
    <div className={`app-shell ${isHome ? 'has-scene' : ''}`}>
      {isHome && (
        <div className="scene" aria-hidden="true">
          <div className="scene-fog scene-fog-a" />
          <div className="scene-fog scene-fog-b" />
        </div>
      )}
      <ProvenanceBanner
        isSimulated={
          activeAssess?.journey?.data_mode
            ? activeAssess.journey.data_mode !== 'live'
            : activeAssess?.journey?.scenario_id
              ? true
              : (meta?.is_simulated ?? true)
        }
        timetableSource={
          activeAssess?.journey?.data_mode === 'live'
            ? 'railradar'
            : (meta?.timetable_source ?? 'curated-sample')
        }
        liveAttribution={
          activeAssess?.journey?.data_mode === 'live' ? meta?.live_attribution : null
        }
        weather={activeAssess?.assessment.weather}
      />

      <header className="masthead">
        <div className="masthead-inner">
          <NavLink to="/" className="brand">
            <span className="brand-mark" aria-hidden="true">
              <TrainFront size={22} strokeWidth={2} />
              <span className="brand-signal" />
            </span>
            <span>
              <span className="brand-wordmark">Fog Mode</span>
              <span className="brand-sub">Winter rail connection dispatch</span>
            </span>
          </NavLink>

          <span className="masthead-context">North India fog &amp; Mumbai suburban · Dec 2026</span>

          <nav className="nav-desktop" aria-label="Primary navigation">
            <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              Timetable
            </NavLink>
            {dashPath && auditPath && (
              <>
                <NavLink
                  to={dashPath}
                  end
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  Live Board
                </NavLink>
                <NavLink
                  to={auditPath}
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  Alert Log
                </NavLink>
              </>
            )}
            <NavLink
              to="/alerts"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              Inbox
              {unread > 0 && <span className="nav-badge">{unread}</span>}
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="main-content">{children}</main>

      <nav className="nav-mobile" aria-label="Mobile navigation">
        <NavLink
          to="/"
          end
          className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
        >
          <Compass size={16} aria-hidden="true" />
          Planner
        </NavLink>
        {dashPath ? (
          <NavLink
            to={dashPath}
            end
            className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
          >
            <Radio size={16} aria-hidden="true" />
            Board
          </NavLink>
        ) : (
          <span className="nav-mobile-item disabled" aria-disabled="true">
            <Radio size={16} aria-hidden="true" />
            Board
          </span>
        )}
        {auditPath ? (
          <NavLink
            to={auditPath}
            className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
          >
            <GitCompare size={16} aria-hidden="true" />
            Audit
          </NavLink>
        ) : (
          <span className="nav-mobile-item disabled" aria-disabled="true">
            <GitCompare size={16} aria-hidden="true" />
            Audit
          </span>
        )}
        <NavLink
          to="/alerts"
          className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
        >
          <Bell size={16} aria-hidden="true" />
          Inbox{unread > 0 ? ` (${unread})` : ''}
        </NavLink>
      </nav>

      <div className="toast-region" aria-live="polite" aria-atomic="true">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.tone}`} role="status">
            {t.message}
          </div>
        ))}
      </div>
    </div>
  );
}
