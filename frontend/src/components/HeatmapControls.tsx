import * as Slider from '@radix-ui/react-slider';
import * as Switch from '@radix-ui/react-switch';
import { Pause, Play } from 'lucide-react';
import { useEffect, useState } from 'react';

import { RISK_STYLES } from '../constants/risk';
import { formatDateTime } from '../utils/format';

const PLAY_STEP_MS = 500;
const TICKS = [0, 12, 24, 36, 48];

interface Props {
  hours: string[];
  hourIndex: number;
  onHourChange: (index: number) => void;
  visible: boolean;
  onVisibleChange: (visible: boolean) => void;
}

/** Floating panel on the map: heatmap switch, 0-48 h slider with play, and the legend. */
export function HeatmapControls({
  hours,
  hourIndex,
  onHourChange,
  visible,
  onVisibleChange,
}: Props) {
  const [playing, setPlaying] = useState(false);
  const last = hours.length - 1;

  // Play steps one hour at a time and stops at +48 h.
  useEffect(() => {
    if (!playing) return;
    if (hourIndex >= last) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => onHourChange(hourIndex + 1), PLAY_STEP_MS);
    return () => window.clearTimeout(timer);
  }, [playing, hourIndex, last, onHourChange]);

  const togglePlay = () => {
    if (!playing && hourIndex >= last) onHourChange(0);
    setPlaying((p) => !p);
  };

  return (
    <div className="map-panel">
      <label className="switch-row">
        <Switch.Root
          className="switch"
          checked={visible}
          onCheckedChange={onVisibleChange}
          aria-label="Weather heatmap"
        >
          <Switch.Thumb className="switch__thumb" />
        </Switch.Root>
        Weather heatmap
      </label>

      {visible && hours.length > 0 && (
        <div className="hours">
          <div className="hours__row">
            <button
              type="button"
              className="icon-button"
              onClick={togglePlay}
              aria-label={playing ? 'Pause forecast' : 'Play forecast'}
            >
              {playing ? <Pause size={14} /> : <Play size={14} />}
            </button>
            <Slider.Root
              className="slider"
              min={0}
              max={last}
              step={1}
              value={[hourIndex]}
              onValueChange={([value]) => {
                setPlaying(false);
                onHourChange(value);
              }}
            >
              <Slider.Track className="slider__track">
                <Slider.Range className="slider__range" />
              </Slider.Track>
              <Slider.Thumb className="slider__thumb" aria-label="Forecast hour" />
            </Slider.Root>
          </div>
          <div className="slider__ticks" aria-hidden>
            {TICKS.filter((t) => t <= last).map((t) => (
              <span key={t} style={{ left: `${(t / last) * 100}%` }}>
                {t}h
              </span>
            ))}
          </div>
          <div className="hours__label">
            <strong>+{hourIndex} h</strong>
            <span>{formatDateTime(hours[hourIndex])}</span>
          </div>
        </div>
      )}

      <ul className="legend">
        {RISK_STYLES.map((s) => (
          <li key={s.label}>
            <span className="dot" style={{ background: s.color }} />
            {s.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
