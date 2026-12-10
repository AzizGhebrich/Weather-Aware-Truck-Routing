import { LoaderCircle, TriangleAlert } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';

import { CheckpointTable } from './components/CheckpointTable';
import { HeatmapControls } from './components/HeatmapControls';
import { MapView } from './components/MapView';
import { RouteForm } from './components/RouteForm';
import { RouteList } from './components/RouteList';
import { TripPlaces } from './components/TripPlaces';
import { useTripPlan } from './hooks/useTripPlan';
import type { CheckpointFocus, IntervalMiles, PlanResponse } from './types';

/** Same trip = same places, time and load; only the checkpoint spacing may differ. */
const tripKey = (d: PlanResponse) =>
  [d.origin.name, d.destination.name, d.departure, d.load_lb].join('|');

export default function App() {
  const { data, request, loading, error, plan } = useTripPlan();
  const [interval, setIntervalMiles] = useState<IntervalMiles>(25);
  const [selectedId, setSelectedId] = useState('');
  const [focus, setFocus] = useState<CheckpointFocus | null>(null);
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [heatmapHour, setHeatmapHour] = useState(0);
  const lastTrip = useRef<string | null>(null);

  // A new trip selects the recommended route and resets the slider. A new
  // checkpoint spacing for the same trip keeps the user's route and hour.
  useEffect(() => {
    if (!data) return;
    const key = tripKey(data);
    const sameTrip = key === lastTrip.current;
    lastTrip.current = key;
    setFocus(null);
    if (!sameTrip) {
      setSelectedId(data.recommended_id);
      setHeatmapHour(0);
    }
  }, [data]);

  // If a re-plan fails, the map still shows the previous result: put the
  // spacing selector back to match it so the screen never contradicts itself.
  useEffect(() => {
    if (error && data) setIntervalMiles(data.interval_miles as IntervalMiles);
  }, [error, data]);

  // Changing the spacing re-plans the current trip at once: no need to press "Plan routes".
  const changeInterval = useCallback(
    (value: IntervalMiles) => {
      setIntervalMiles(value);
      if (request) plan({ ...request, interval_miles: value });
    },
    [request, plan],
  );

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id);
    setFocus((f) => (f?.routeId === id ? f : null));
  }, []);

  const focusRow = useCallback(
    (index: number) => setFocus({ routeId: selectedId, index }),
    [selectedId],
  );

  const selected = data?.routes.find((r) => r.id === selectedId);
  const updating = loading && data !== null;

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <RouteForm
          loading={loading}
          interval={interval}
          onIntervalChange={changeInterval}
          onSubmit={plan}
        />
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {loading && !data && <p className="muted">Fetching routes and forecasts…</p>}
        {data && (
          <>
            <TripPlaces origin={data.origin.name} destination={data.destination.name} />
            {data.warnings.map((w) => (
              <p key={w} className="warning">
                {w}
              </p>
            ))}
            <RouteList
              routes={data.routes}
              recommendedId={data.recommended_id}
              recommendationReason={data.recommendation_reason}
              selectedId={selectedId}
              onSelect={selectRoute}
            />
            {selected && (
              <section>
                <h2>
                  {selected.label}: {selected.checkpoints.length} checkpoints every{' '}
                  {data.interval_miles} mi
                </h2>
                <p className="hint">Click a row or a dot on the map for full details.</p>
                <CheckpointTable
                  checkpoints={selected.checkpoints}
                  focusedIndex={focus?.routeId === selected.id ? focus.index : -1}
                  onFocus={focusRow}
                />
              </section>
            )}
          </>
        )}
      </aside>
      <main className="map-area">
        <MapView
          routes={data?.routes ?? []}
          loadLb={data?.load_lb ?? 0}
          selectedId={selectedId}
          onSelect={selectRoute}
          focus={focus}
          onFocus={setFocus}
          heatmap={heatmapVisible && data ? data.heatmap : null}
          heatmapHour={heatmapHour}
        />
        {updating && (
          <div className="map-status" role="status">
            <LoaderCircle size={14} className="spin" aria-hidden />
            Updating checkpoints…
          </div>
        )}
        {error && data && !loading && (
          <div className="map-status map-status--error" role="alert">
            <TriangleAlert size={14} aria-hidden />
            Map not updated: {error} Still showing checkpoints every {data.interval_miles} mi.
          </div>
        )}
        <HeatmapControls
          hours={data?.heatmap.hours ?? []}
          hourIndex={heatmapHour}
          onHourChange={setHeatmapHour}
          visible={heatmapVisible}
          onVisibleChange={setHeatmapVisible}
        />
      </main>
    </div>
  );
}
