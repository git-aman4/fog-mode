import { AlertTriangle, CloudFog } from 'lucide-react';
import type { WeatherReading } from '../api/types';

export function ProvenanceBanner({
  isSimulated,
  timetableSource,
  weather,
}: {
  isSimulated: boolean;
  timetableSource: string;
  weather?: WeatherReading;
}) {
  const weatherIsLive = weather?.source === 'open-meteo';
  return (
    <div className="provenance-bar" role="note" aria-label="Data provenance disclosure">
      <div className="provenance-inner">
        <span className="provenance-group">
          <AlertTriangle size={13} aria-hidden="true" />
          <span>
            {isSimulated
              ? 'Simulated replay rail feed — not official IRCTC/NTES live data.'
              : 'External live rail feed active.'}
          </span>
        </span>
        <span className="provenance-group">
          <span className={`badge-chip ${isSimulated ? 'sim' : 'live'}`}>
            {isSimulated ? 'REPLAY SIMULATED' : 'LIVE FEED'}
          </span>
          <span className="badge-chip">{timetableSource.toUpperCase()}</span>
          {weather && (
            <span className={`badge-chip ${weatherIsLive ? 'live' : ''}`}>
              <CloudFog size={11} aria-hidden="true" />
              {weatherIsLive
                ? 'WEATHER · OPEN-METEO'
                : `WEATHER · ${weather.fog_label.replace('_', ' ')}`}
            </span>
          )}
        </span>
      </div>
    </div>
  );
}
