import { Flag, MapPin } from 'lucide-react';

import { shortPlaceName } from '../utils/format';

type Props = { origin: string; destination: string };

/** The places the typed origin and destination were matched to, so a wrong match is easy to spot. */
export function TripPlaces({ origin, destination }: Props) {
  return (
    <dl className="trip-places" aria-label="Matched places">
      <div title={origin}>
        <dt>
          <MapPin size={14} aria-hidden /> From
        </dt>
        <dd>{shortPlaceName(origin)}</dd>
      </div>
      <div title={destination}>
        <dt>
          <Flag size={14} aria-hidden /> To
        </dt>
        <dd>{shortPlaceName(destination)}</dd>
      </div>
    </dl>
  );
}
