import { memo } from 'react';

import { RiskBadge } from './RiskBadge';
import type { RouteResult } from '../types';
import { formatDateTime, formatDuration, formatMiles } from '../utils/format';

interface Props {
  routes: RouteResult[];
  recommendedId: string;
  recommendationReason: string;
  selectedId: string;
  onSelect: (id: string) => void;
}

export const RouteList = memo(function RouteList({
  routes,
  recommendedId,
  recommendationReason,
  selectedId,
  onSelect,
}: Props) {
  return (
    <ul className="route-list">
      {routes.map((route) => {
        const s = route.summary;
        const recommended = route.id === recommendedId;
        return (
          <li key={route.id}>
            <button
              type="button"
              className={`route-card${route.id === selectedId ? ' selected' : ''}`}
              onClick={() => onSelect(route.id)}
              aria-pressed={route.id === selectedId}
            >
              <div className="route-card__head">
                <strong>{route.label}</strong>
                {recommended && <span className="badge">Recommended</span>}
                <RiskBadge level={s.max_level} prefix="Worst:" />
              </div>
              <div className="route-card__stats">
                <span>{formatMiles(s.distance_miles)}</span>
                <span>{formatDuration(s.duration_s)}</span>
                <span>arrive {formatDateTime(s.arrival)}</span>
              </div>
              <div className="route-card__risk">
                {s.no_travel_miles > 0 && (
                  <span className="danger">{formatMiles(s.no_travel_miles)} No Travel</span>
                )}
                <span>{formatMiles(s.severe_miles)} severe</span>
                <span>{formatMiles(s.high_miles)} high</span>
                <span>avg risk {s.avg_risk.toFixed(2)} / 4</span>
              </div>
              {recommended && <p className="reason">{recommendationReason}</p>}
              {route.via_detour && (
                <p className="note">Alternative built through a detour waypoint</p>
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
});
