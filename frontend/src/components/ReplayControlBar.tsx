import { Pause, Play, RotateCcw, SkipForward } from 'lucide-react';
import type { ScenarioSummary } from '../api/types';

export function ReplayControlBar({
  scenarioId,
  tick,
  totalTicks,
  autoplay,
  stepping,
  scenarios,
  weatherMode,
  weatherSource,
  weatherPending,
  onToggleWeather,
  onStep,
  onToggleAutoplay,
  onReset,
  onSwitchScenario,
}: {
  scenarioId: string;
  tick: number;
  totalTicks: number;
  autoplay: boolean;
  stepping: boolean;
  scenarios: ScenarioSummary[];
  weatherMode: 'preset' | 'live';
  weatherSource: string;
  weatherPending: boolean;
  onToggleWeather: () => void;
  onStep: () => void;
  onToggleAutoplay: () => void;
  onReset: () => void;
  onSwitchScenario: (id: string) => void;
}) {
  const done = tick >= totalTicks;
  const paddedTick = String(tick).padStart(2, '0');
  const paddedTotal = String(totalTicks).padStart(2, '0');

  return (
    <div className="tape-bar" role="region" aria-label="Replay simulation controls">
      <div className="row-wrap">
        <span className="tape-counter">
          <span className={`tape-dot ${autoplay ? 'playing' : ''}`} aria-hidden="true" />
          Step {paddedTick} / {paddedTotal}
        </span>
        <select
          id="replay-scenario-select"
          name="scenario_id"
          aria-label="Switch replay scenario"
          className="select"
          style={{ width: 'auto', minHeight: 36, padding: '4px 34px 4px 10px', fontSize: 12.5 }}
          value={scenarioId}
          onChange={(e) => onSwitchScenario(e.target.value)}
        >
          {scenarios.map((s) => (
            <option key={s.scenario_id} value={s.scenario_id}>
              {s.title}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={weatherPending}
          onClick={onToggleWeather}
          className="board-toggle"
          aria-label="Toggle live Open-Meteo weather"
          title="Switch between scenario fog preset and live Open-Meteo visibility"
        >
          {weatherPending
            ? 'Checking weather…'
            : weatherMode === 'live'
              ? `Weather: Live (${weatherSource === 'open-meteo' ? 'Open-Meteo' : 'Clear'})`
              : 'Weather: Preset fog'}
        </button>
      </div>

      <div className="row-wrap">
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={stepping || done}
          onClick={onStep}
        >
          <SkipForward size={13} aria-hidden="true" />
          {done ? 'Complete' : stepping ? 'Stepping...' : 'Step +1'}
        </button>
        <button
          type="button"
          className="btn btn-sm"
          onClick={onToggleAutoplay}
          title="When enabled, EventBridge Scheduler advances 1 tick per minute"
        >
          {autoplay ? <Pause size={13} aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
          {autoplay ? 'Pause' : 'Auto'}
        </button>
        <button type="button" className="btn btn-sm btn-quiet" onClick={onReset}>
          <RotateCcw size={13} aria-hidden="true" />
          Reset
        </button>
      </div>
    </div>
  );
}
