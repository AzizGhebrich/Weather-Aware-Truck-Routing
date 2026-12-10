import * as ToggleGroup from '@radix-ui/react-toggle-group';
import { LoaderCircle, Route } from 'lucide-react';
import { type FormEvent, useState } from 'react';

import type { IntervalMiles, PlaceValue, PlanRequest } from '../types';
import { nextHourLocalInput } from '../utils/format';
import { PlaceInput } from './PlaceInput';

const INTERVALS: IntervalMiles[] = [10, 25, 50];

interface Props {
  loading: boolean;
  /** Checkpoint spacing; owned by the parent so a change can re-plan straight away. */
  interval: IntervalMiles;
  onIntervalChange: (interval: IntervalMiles) => void;
  onSubmit: (request: PlanRequest) => void;
}

export function RouteForm({ loading, interval, onIntervalChange, onSubmit }: Props) {
  const [origin, setOrigin] = useState<PlaceValue>({ text: 'Chicago, IL', point: null });
  const [destination, setDestination] = useState<PlaceValue>({ text: 'Denver, CO', point: null });
  const [departure, setDeparture] = useState(nextHourLocalInput);
  const [loadLb, setLoadLb] = useState('35000');

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({
      origin: origin.text.trim(),
      destination: destination.text.trim(),
      ...(origin.point && { origin_point: origin.point }),
      ...(destination.point && { destination_point: destination.point }),
      departure: new Date(departure).toISOString(),
      load_lb: Number(loadLb),
      interval_miles: interval,
    });
  };

  return (
    <form className="route-form" onSubmit={handleSubmit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="row">
        <label>
          Departure
          <input
            type="datetime-local"
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
            required
          />
        </label>
        <label>
          Load (lb)
          <input
            type="number"
            min={1}
            max={200000}
            step={1}
            value={loadLb}
            onChange={(e) => setLoadLb(e.target.value)}
            required
          />
        </label>
      </div>
      <div className="interval">
        <span id="interval-label">Weather checkpoint every</span>
        <ToggleGroup.Root
          type="single"
          className="segmented"
          value={String(interval)}
          onValueChange={(value) => {
            // Radix sends "" when the active item is clicked again: keep the current value.
            if (value) onIntervalChange(Number(value) as IntervalMiles);
          }}
          aria-labelledby="interval-label"
        >
          {INTERVALS.map((value) => (
            <ToggleGroup.Item key={value} value={String(value)} className="segmented__item">
              {value} mi
            </ToggleGroup.Item>
          ))}
        </ToggleGroup.Root>
      </div>
      <button type="submit" className="primary" disabled={loading}>
        {loading ? (
          <LoaderCircle size={16} className="spin" aria-hidden />
        ) : (
          <Route size={16} aria-hidden />
        )}
        {loading ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  );
}
