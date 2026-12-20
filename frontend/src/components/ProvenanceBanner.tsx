import type { WeatherReading } from '../api/types';

export function ProvenanceBanner({
  isSimulated,
  timetableSource,
  weather,
  liveAttribution,
}: {
  isSimulated: boolean;
  timetableSource: string;
  weather?: WeatherReading;
  liveAttribution?: string | null;
}) {
  const weatherIsLive = weather?.source === 'open-meteo';
  return (
    <div className="utility-ticker" role="note" aria-label="Data provenance disclosure">
      <div className="utility-ticker-inner">
        <span className="ticker-tags">
          <span className={`ticker-tag ${isSimulated ? 'amber' : 'green'}`}>
            {isSimulated ? 'SIMULATED REPLAY FEED' : 'LIVE RAIL FEED'}
          </span>
          <span className="ticker-tag">{timetableSource.toUpperCase()}</span>
          {weather && (
            <span className={`ticker-tag ${weatherIsLive ? 'green' : ''}`}>
              {weatherIsLive
                ? 'OPEN-METEO LIVE FOG'
                : `${weather.fog_label.replace('_', ' ')}${weather.visibility_m !== null ? ` ${Math.round(weather.visibility_m)}M` : ''}`}
            </span>
          )}
        </span>
        <span style={{ whiteSpace: 'nowrap' }}>
          {liveAttribution ?? 'Not official IRCTC / NTES live data'}
        </span>
      </div>
    </div>
  );
}
