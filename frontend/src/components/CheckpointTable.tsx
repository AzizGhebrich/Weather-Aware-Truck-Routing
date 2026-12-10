import { memo, useEffect, useRef } from 'react';

import type { Checkpoint } from '../types';
import { formatShortDateTime } from '../utils/format';
import { RiskBadge } from './RiskBadge';

interface Props {
  checkpoints: Checkpoint[];
  focusedIndex: number;
  onFocus: (index: number) => void;
}

/** Checkpoints of the selected route. Clicking a row shows that point on the map. */
export const CheckpointTable = memo(function CheckpointTable({
  checkpoints,
  focusedIndex,
  onFocus,
}: Props) {
  const focusedRow = useRef<HTMLTableRowElement>(null);

  // Keep the row of a checkpoint clicked on the map visible.
  useEffect(() => {
    focusedRow.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [focusedIndex]);

  return (
    <div className="checkpoint-table">
      <table>
        <thead>
          <tr>
            <th>Mile</th>
            <th>ETA</th>
            <th>Wind</th>
            <th>Rain</th>
            <th>Snow</th>
            <th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {checkpoints.map((cp, index) => (
            <tr
              key={cp.mile}
              ref={index === focusedIndex ? focusedRow : undefined}
              className={index === focusedIndex ? 'focused' : undefined}
              title={cp.reasons.join('; ')}
              tabIndex={0}
              onClick={() => onFocus(index)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onFocus(index);
                }
              }}
            >
              <td>{Math.round(cp.mile)}</td>
              <td>{formatShortDateTime(cp.eta)}</td>
              <td>{cp.wind_mph.toFixed(0)} mph</td>
              <td>{cp.rain_in_hr.toFixed(2)}</td>
              <td>{cp.snow_in_hr.toFixed(2)}</td>
              <td>
                <RiskBadge level={cp.level} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
});
