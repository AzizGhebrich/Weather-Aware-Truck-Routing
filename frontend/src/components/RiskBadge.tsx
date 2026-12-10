import { Ban, OctagonAlert, ShieldCheck, TriangleAlert, type LucideIcon } from 'lucide-react';

import { riskStyle } from '../constants/risk';
import type { RiskLevel } from '../types';

const ICONS: Record<RiskLevel, LucideIcon> = {
  0: ShieldCheck,
  1: TriangleAlert,
  2: TriangleAlert,
  3: OctagonAlert,
  4: Ban,
};

interface Props {
  level: RiskLevel;
  prefix?: string;
}

/** Coloured pill with an icon and the level name, e.g. "⚠ High". */
export function RiskBadge({ level, prefix }: Props) {
  const style = riskStyle(level);
  const Icon = ICONS[level];
  return (
    <span className="risk-badge" style={{ background: style.color }}>
      <Icon size={13} strokeWidth={2.5} aria-hidden />
      {prefix ? `${prefix} ${style.label}` : style.label}
    </span>
  );
}

/** Four segments (Moderate .. No Travel) filled up to `level`. */
export function RiskMeter({ level }: { level: RiskLevel }) {
  return (
    <span className="risk-meter" role="img" aria-label={`${riskStyle(level).label} risk`}>
      {[1, 2, 3, 4].map((step) => (
        <span
          key={step}
          className="risk-meter__step"
          style={step <= level ? { background: riskStyle(level).color } : undefined}
        />
      ))}
    </span>
  );
}
