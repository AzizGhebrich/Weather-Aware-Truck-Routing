import {
  Clock,
  CloudRain,
  Info,
  MapPin,
  Snowflake,
  Truck,
  Wind,
  type LucideIcon,
} from 'lucide-react';

import { riskStyle } from '../constants/risk';
import type { Checkpoint, RiskLevel } from '../types';
import { formatDateTime, formatMiles } from '../utils/format';
import { RiskBadge, RiskMeter } from './RiskBadge';

interface Props {
  checkpoint: Checkpoint;
  index: number;
  total: number;
  routeLabel: string;
  routeMiles: number;
  loadLb: number;
}

/** Popup content for one checkpoint: overall risk, timing and each factor's level. */
export function CheckpointDetails({
  checkpoint: cp,
  index,
  total,
  routeLabel,
  routeMiles,
  loadLb,
}: Props) {
  const color = riskStyle(cp.level).color;
  return (
    <article className="cp" style={{ borderTopColor: color }}>
      <header className="cp__head">
        <RiskBadge level={cp.level} />
        <span className="cp__title">
          {routeLabel} · checkpoint {index + 1}/{total}
        </span>
      </header>

      <div className="cp__meta">
        <span>
          <MapPin size={14} aria-hidden /> Mile {Math.round(cp.mile)} of {formatMiles(routeMiles)}
        </span>
        <span>
          <Clock size={14} aria-hidden /> ETA {formatDateTime(cp.eta)}
        </span>
      </div>

      <ul className="cp__factors">
        <FactorRow
          icon={Wind}
          label="Wind"
          value={`${cp.wind_mph.toFixed(0)} mph`}
          level={cp.factors.wind}
        />
        <FactorRow
          icon={CloudRain}
          label="Rain"
          value={`${cp.rain_in_hr.toFixed(2)} in/hr`}
          level={cp.factors.rain}
        />
        <FactorRow
          icon={Snowflake}
          label="Snow"
          value={`${cp.snow_in_hr.toFixed(2)} in/hr`}
          level={cp.factors.snow}
        />
        <FactorRow
          icon={Truck}
          label="Load rule"
          value={`${loadLb.toLocaleString()} lb`}
          level={cp.factors.load}
          note={cp.factors.load > 0 ? 'raises the wind risk' : 'no effect at this wind'}
        />
      </ul>

      <p className="cp__why">
        <Info size={14} aria-hidden />
        <span>{cp.reasons.join('; ')}</span>
      </p>

      <footer className="cp__foot">
        Forecast hour {formatDateTime(cp.forecast_time)} · covers {cp.segment_miles.toFixed(0)} mi
        of the route
      </footer>
    </article>
  );
}

interface FactorRowProps {
  icon: LucideIcon;
  label: string;
  value: string;
  level: RiskLevel;
  note?: string;
}

function FactorRow({ icon: Icon, label, value, level, note }: FactorRowProps) {
  return (
    <li className="cp__factor">
      <Icon size={16} aria-hidden className="cp__factor-icon" />
      <span className="cp__factor-label">
        {label}
        {note && <small>{note}</small>}
      </span>
      <span className="cp__factor-value">{value}</span>
      <RiskMeter level={level} />
      <span className="cp__factor-level" style={{ color: riskStyle(level).color }}>
        {riskStyle(level).label}
      </span>
    </li>
  );
}
