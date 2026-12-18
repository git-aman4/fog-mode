import { Bell, Compass, GitCompare, Radio } from 'lucide-react';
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

  const unread = alertsData?.unread_count ?? 0;
  const dashPath = latestJourneyId ? `/journeys/${latestJourneyId}` : null;
  const auditPath = latestJourneyId ? `/journeys/${latestJourneyId}/audit` : null;

  return (
    <div className="app-shell">
      <ProvenanceBanner
        isSimulated={meta?.is_simulated ?? true}
        timetableSource={meta?.timetable_source ?? 'curated-sample'}
        weather={activeAssess?.assessment.weather}
      />

      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand">
            <span className="brand-mark" aria-hidden="true">
              <Radio size={17} />
            </span>
            <span>
              Fog Mode
              <span className="brand-sub">Fog-aware rail connection guardian</span>
            </span>
          </NavLink>

          <nav className="nav-desktop" aria-label="Primary navigation">
            <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Compass size={15} />
              Planner
            </NavLink>
            {dashPath && auditPath && (
              <>
                <NavLink
                  to={dashPath}
                  end
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  <Radio size={15} />
                  Dashboard
                </NavLink>
                <NavLink
                  to={auditPath}
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  <GitCompare size={15} />
                  Why Alerted?
                </NavLink>
              </>
            )}
            <NavLink
              to="/alerts"
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Bell size={15} />
              Alerts
              {unread > 0 && <span className="nav-count">{unread}</span>}
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="main-content">{children}</main>

      <nav className="nav-mobile" aria-label="Mobile navigation">
        <NavLink to="/" end className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}>
          <Compass size={18} />
          Planner
        </NavLink>
        {dashPath ? (
          <NavLink
            to={dashPath}
            end
            className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
          >
            <Radio size={18} />
            Live
          </NavLink>
        ) : (
          <span className="nav-mobile-item disabled" aria-disabled="true">
            <Radio size={18} />
            Live
          </span>
        )}
        {auditPath ? (
          <NavLink
            to={auditPath}
            className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
          >
            <GitCompare size={18} />
            Audit
          </NavLink>
        ) : (
          <span className="nav-mobile-item disabled" aria-disabled="true">
            <GitCompare size={18} />
            Audit
          </span>
        )}
        <NavLink
          to="/alerts"
          className={({ isActive }) => `nav-mobile-item ${isActive ? 'active' : ''}`}
        >
          <Bell size={18} />
          Alerts{unread > 0 ? ` (${unread})` : ''}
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
