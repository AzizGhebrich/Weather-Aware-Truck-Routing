import L from 'leaflet';
import { memo, useEffect, useMemo, useRef } from 'react';
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet';

import { ROUTE_COLOR_OTHER, ROUTE_COLOR_SELECTED, riskStyle } from '../constants/risk';
import type { Checkpoint, CheckpointFocus, HeatmapData, RouteResult } from '../types';
import { formatDateTime, formatDuration, formatMiles } from '../utils/format';
import { CheckpointDetails } from './CheckpointDetails';
import { HeatmapLayer } from './HeatmapLayer';

interface Props {
  routes: RouteResult[];
  loadLb: number;
  selectedId: string;
  onSelect: (id: string) => void;
  focus: CheckpointFocus | null;
  onFocus: (focus: CheckpointFocus) => void;
  heatmap: HeatmapData | null;
  heatmapHour: number;
}

const US_CENTER: L.LatLngTuple = [39.5, -98.35];

export function MapView({
  routes,
  loadLb,
  selectedId,
  onSelect,
  focus,
  onFocus,
  heatmap,
  heatmapHour,
}: Props) {
  // Draw the selected route last so it sits on top.
  const ordered = useMemo(
    () => [...routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId)),
    [routes, selectedId],
  );

  return (
    <MapContainer center={US_CENTER} zoom={4} preferCanvas className="map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {heatmap && <HeatmapLayer data={heatmap} hourIndex={heatmapHour} />}
      {ordered.map((route) => (
        <RouteLayer
          key={route.id}
          route={route}
          loadLb={loadLb}
          selected={route.id === selectedId}
          focusedIndex={focus?.routeId === route.id ? focus.index : -1}
          onSelect={onSelect}
          onFocus={onFocus}
        />
      ))}
      <FitBounds routes={routes} />
    </MapContainer>
  );
}

interface RouteLayerProps {
  route: RouteResult;
  loadLb: number;
  selected: boolean;
  focusedIndex: number;
  onSelect: (id: string) => void;
  onFocus: (focus: CheckpointFocus) => void;
}

const RouteLayer = memo(function RouteLayer({
  route,
  loadLb,
  selected,
  focusedIndex,
  onSelect,
  onFocus,
}: RouteLayerProps) {
  const s = route.summary;
  return (
    <>
      <Polyline
        positions={route.geometry}
        pathOptions={{
          color: selected ? ROUTE_COLOR_SELECTED : ROUTE_COLOR_OTHER,
          weight: selected ? 6 : 4,
          opacity: selected ? 0.95 : 0.6,
        }}
        smoothFactor={1.5}
        eventHandlers={{ click: () => onSelect(route.id) }}
      >
        <Tooltip sticky>
          {route.label} · {formatMiles(s.distance_miles)} · {formatDuration(s.duration_s)}
        </Tooltip>
      </Polyline>
      {route.checkpoints.map((cp, index) => (
        <CheckpointMarker
          key={cp.mile}
          checkpoint={cp}
          index={index}
          total={route.checkpoints.length}
          routeId={route.id}
          routeLabel={route.label}
          routeMiles={s.distance_miles}
          loadLb={loadLb}
          selected={selected}
          focused={index === focusedIndex}
          onSelect={onSelect}
          onFocus={onFocus}
        />
      ))}
    </>
  );
});

interface CheckpointMarkerProps {
  checkpoint: Checkpoint;
  index: number;
  total: number;
  routeId: string;
  routeLabel: string;
  routeMiles: number;
  loadLb: number;
  selected: boolean;
  focused: boolean;
  onSelect: (id: string) => void;
  onFocus: (focus: CheckpointFocus) => void;
}

const CheckpointMarker = memo(function CheckpointMarker({
  checkpoint: cp,
  index,
  total,
  routeId,
  routeLabel,
  routeMiles,
  loadLb,
  selected,
  focused,
  onSelect,
  onFocus,
}: CheckpointMarkerProps) {
  const map = useMap();
  const ref = useRef<L.CircleMarker>(null);
  const style = riskStyle(cp.level);

  // Focus set from outside (e.g. a table row): bring the point into view and open it.
  useEffect(() => {
    const marker = ref.current;
    if (!focused || !marker) return;
    if (!map.getBounds().pad(-0.1).contains(marker.getLatLng())) {
      map.setView(marker.getLatLng(), Math.max(map.getZoom(), 7));
    }
    marker.bringToFront();
    if (!marker.isPopupOpen()) marker.openPopup();
  }, [focused, map]);

  return (
    <CircleMarker
      ref={ref}
      center={[cp.lat, cp.lon]}
      radius={focused ? 10 : selected ? 6 : 4}
      pathOptions={{
        color: focused ? '#0d47a1' : '#fff',
        weight: focused ? 3 : 1,
        fillColor: style.color,
        fillOpacity: selected || focused ? 1 : 0.55,
      }}
      eventHandlers={{
        click: () => {
          onSelect(routeId);
          onFocus({ routeId, index });
        },
      }}
    >
      <Tooltip direction="top" offset={[0, -6]} opacity={0.95}>
        <span className="cp-tip">
          <span className="dot" style={{ background: style.color }} />
          {routeLabel} · mile {Math.round(cp.mile)} · {formatDateTime(cp.eta)} · {style.label}
        </span>
      </Tooltip>
      <Popup className="cp-popup" minWidth={320} maxWidth={320} autoPanPadding={[40, 40]}>
        <CheckpointDetails
          checkpoint={cp}
          index={index}
          total={total}
          routeLabel={routeLabel}
          routeMiles={routeMiles}
          loadLb={loadLb}
        />
      </Popup>
    </CircleMarker>
  );
});

/** Fit the map to the routes only when the routes themselves change (not on re-sampling). */
function FitBounds({ routes }: { routes: RouteResult[] }) {
  const map = useMap();
  const signature = routes.map((r) => `${r.id}:${r.summary.distance_miles}`).join('|');
  const routesRef = useRef(routes);
  routesRef.current = routes;

  useEffect(() => {
    const points = routesRef.current.flatMap((r) => r.geometry);
    if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [30, 30] });
  }, [map, signature]);
  return null;
}
