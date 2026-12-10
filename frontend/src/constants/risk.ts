import type { RiskLevel } from '../types';

export interface RiskStyle {
  label: string;
  color: string;
}

/** One entry per level, index = level (0 Low .. 4 No Travel). */
export const RISK_STYLES: readonly RiskStyle[] = [
  { label: 'Low', color: '#2e7d32' },
  { label: 'Moderate', color: '#f9a825' },
  { label: 'High', color: '#ef6c00' },
  { label: 'Severe', color: '#c62828' },
  { label: 'No Travel', color: '#4a148c' },
];

export const riskStyle = (level: RiskLevel): RiskStyle => RISK_STYLES[level] ?? RISK_STYLES[0];

/** Heatmap cells: Low stays transparent so calm areas don't hide the map. */
export const HEAT_FILL_OPACITY = 0.45;
export const HEAT_PANE = 'heatmap';

export const ROUTE_COLOR_SELECTED = '#1565c0';
export const ROUTE_COLOR_OTHER = '#78909c';
