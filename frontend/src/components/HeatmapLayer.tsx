import L from 'leaflet';
import { useEffect, useRef } from 'react';
import { useMap } from 'react-leaflet';

import { HEAT_FILL_OPACITY, HEAT_PANE, riskStyle } from '../constants/risk';
import type { HeatmapData, RiskLevel } from '../types';

interface Props {
  data: HeatmapData;
  hourIndex: number;
}

/**
 * Corridor weather heatmap: one grid cell per forecast point, filled with the
 * exact colour of its risk level (so it always matches the legend). Cells are
 * drawn on their own canvas pane, which CSS blurs slightly for a smooth look.
 *
 * Cells are created once per data set. Moving the slider only restyles the
 * cells whose level changed: no remount, no network call.
 */
export function HeatmapLayer({ data, hourIndex }: Props) {
  const map = useMap();
  const cellsRef = useRef<L.Rectangle[]>([]);
  const levelsRef = useRef<RiskLevel[]>([]);

  useEffect(() => {
    if (!map.getPane(HEAT_PANE)) {
      const pane = map.createPane(HEAT_PANE);
      pane.style.zIndex = '350'; // above tiles, below routes and markers
      pane.style.pointerEvents = 'none';
    }
    const renderer = L.canvas({ pane: HEAT_PANE, padding: 0.5 });
    const [height, width] = data.cell_deg;
    const cells = data.points.map(([lat, lon]) =>
      L.rectangle(
        [
          [lat - height / 2, lon - width / 2],
          [lat + height / 2, lon + width / 2],
        ],
        { renderer, stroke: false, fillOpacity: 0, interactive: false },
      ),
    );
    const group = L.layerGroup(cells).addTo(map);
    cellsRef.current = cells;
    levelsRef.current = cells.map(() => 0);
    return () => {
      group.remove();
      cellsRef.current = [];
      levelsRef.current = [];
    };
  }, [map, data]);

  useEffect(() => {
    const levels = data.levels[hourIndex] ?? [];
    cellsRef.current.forEach((cell, i) => {
      const level = levels[i] ?? 0;
      if (level === levelsRef.current[i]) return;
      levelsRef.current[i] = level;
      cell.setStyle(
        level === 0
          ? { fillOpacity: 0 }
          : { fillColor: riskStyle(level).color, fillOpacity: HEAT_FILL_OPACITY },
      );
    });
  }, [data, hourIndex]);

  return null;
}
