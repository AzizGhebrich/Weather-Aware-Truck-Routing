// @vitest-environment jsdom
/**
 * Checkpoint spacing switch (10 / 25 / 50 mi): after a trip is planned, a click
 * on a spacing must update the map straight away, with no "Plan routes" click.
 *
 * The real App, form and Radix spacing selector are rendered. The API is faked
 * and the Leaflet map is replaced by a stub that shows what it was given.
 */
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from './App';
import type { PlanRequest, PlanResponse, RouteResult } from './types';

vi.mock('./components/MapView', () => ({
  MapView: ({ routes, selectedId }: { routes: RouteResult[]; selectedId: string }) => (
    <div data-testid="map">
      {routes.map((r) => (
        <span key={r.id} data-testid={`map-route-${r.id}`} data-selected={r.id === selectedId}>
          {r.checkpoints.map((c) => c.mile).join(',')}
        </span>
      ))}
    </div>
  ),
}));
vi.mock('./components/HeatmapControls', () => ({ HeatmapControls: () => null }));

const ROUTE_MILES = 100;

function checkpointMiles(interval: number): number[] {
  const miles: number[] = [];
  for (let m = 0; m < ROUTE_MILES; m += interval) miles.push(m);
  return [...miles, ROUTE_MILES];
}

function fakePlan(request: PlanRequest): PlanResponse {
  const route = (id: string): RouteResult => ({
    id,
    label: `Route ${id}`,
    via_detour: false,
    geometry: [
      [40, -90],
      [41, -90],
    ],
    summary: {
      distance_miles: ROUTE_MILES,
      duration_s: 7200,
      arrival: '2026-12-10T12:00:00Z',
      no_travel_miles: 0,
      severe_miles: 0,
      high_miles: 0,
      avg_risk: 0,
      max_level: 0,
      checkpoint_count: 0,
    },
    checkpoints: checkpointMiles(request.interval_miles).map((mile) => ({
      lat: 40 + mile / 100,
      lon: -90,
      mile,
      segment_miles: request.interval_miles,
      eta: '2026-12-10T10:00:00Z',
      forecast_time: '2026-12-10T10:00:00Z',
      wind_mph: 5,
      rain_in_hr: 0,
      snow_in_hr: 0,
      level: 0,
      level_label: 'Low',
      reasons: ['conditions below all risk thresholds'],
      factors: { wind: 0, rain: 0, snow: 0, load: 0 },
    })),
  });
  return {
    origin: { name: `${request.origin}, Some County, Ohio, United States`, lat: 40, lon: -90 },
    destination: { name: `${request.destination}, Some County, Quebec, Canada`, lat: 41, lon: -90 },
    departure: request.departure,
    load_lb: request.load_lb,
    interval_miles: request.interval_miles,
    routes: [route('A'), route('B')],
    recommended_id: 'A',
    recommendation_reason: 'Same weather risk as Route B and 10 min faster.',
    heatmap: { points: [], spacing_miles: 10, cell_deg: [0.1, 0.1], hours: [], levels: [] },
    warnings: [],
  };
}

type Reply = { status: number; body: unknown };
let nextReplies: Reply[] = [];
const fetchMock = vi.fn(async (_url: string, init: RequestInit) => {
  const request = JSON.parse(String(init.body)) as PlanRequest;
  const reply = nextReplies.shift() ?? { status: 200, body: fakePlan(request) };
  return { ok: reply.status < 400, status: reply.status, json: async () => reply.body };
});

const sentIntervals = () =>
  fetchMock.mock.calls.map(
    ([, init]) => (JSON.parse(String(init.body)) as PlanRequest).interval_miles,
  );
const mapMiles = (routeId = 'A') => screen.getByTestId(`map-route-${routeId}`).textContent;
const spacing = (miles: number) => screen.getByRole('radio', { name: `${miles} mi` });

beforeEach(() => {
  nextReplies = [];
  fetchMock.mockClear();
  vi.stubGlobal('fetch', fetchMock);
  // jsdom does not implement this; the checkpoint table calls it.
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function planTrip() {
  const user = userEvent.setup();
  render(<App />);
  await user.click(screen.getByRole('button', { name: /plan routes/i }));
  await waitFor(() => expect(screen.getByTestId('map-route-A')).toBeTruthy());
  return user;
}

describe('checkpoint spacing switch', () => {
  it('updates the map to 50 mi checkpoints without clicking Plan routes', async () => {
    const user = await planTrip();
    expect(mapMiles()).toBe('0,25,50,75,100'); // default 25 mi

    await user.click(spacing(50));

    await waitFor(() => expect(mapMiles()).toBe('0,50,100'));
    expect(mapMiles('B')).toBe('0,50,100'); // every route, not only the selected one
    expect(sentIntervals()).toEqual([25, 50]);
    expect(spacing(50).getAttribute('aria-checked')).toBe('true');
    expect(screen.getByText(/checkpoints every 50 mi/)).toBeTruthy();
  });

  it('switches 10 → 50 → 25 and always shows the last choice', async () => {
    const user = await planTrip();
    await user.click(spacing(10));
    await waitFor(() => expect(mapMiles()).toBe('0,10,20,30,40,50,60,70,80,90,100'));
    await user.click(spacing(50));
    await waitFor(() => expect(mapMiles()).toBe('0,50,100'));
    await user.click(spacing(25));
    await waitFor(() => expect(mapMiles()).toBe('0,25,50,75,100'));
    expect(sentIntervals()).toEqual([25, 10, 50, 25]);
  });

  it('keeps the route the user picked when only the spacing changes', async () => {
    const user = await planTrip();
    await user.click(screen.getByRole('button', { name: /^Route B/ }));
    expect(screen.getByTestId('map-route-B').dataset.selected).toBe('true');

    await user.click(spacing(50));

    await waitFor(() => expect(mapMiles('B')).toBe('0,50,100'));
    expect(screen.getByTestId('map-route-B').dataset.selected).toBe('true');
  });

  it('does nothing before a trip is planned, then uses the chosen spacing', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(spacing(50));
    expect(fetchMock).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: /plan routes/i }));
    await waitFor(() => expect(mapMiles()).toBe('0,50,100'));
    expect(sentIntervals()).toEqual([50]);
  });

  it('when the update fails, says so on the map and puts the selector back', async () => {
    const user = await planTrip();
    nextReplies = [
      {
        status: 503,
        body: {
          detail: 'The free weather API rate limit was reached. Please wait a minute and retry.',
        },
      },
    ];

    await act(() => user.click(spacing(50)));

    const alert = await screen.findByText(/Map not updated/);
    expect(alert.textContent).toContain('rate limit');
    expect(alert.textContent).toContain('every 25 mi');
    expect(mapMiles()).toBe('0,25,50,75,100'); // previous result kept
    await waitFor(() => expect(spacing(25).getAttribute('aria-checked')).toBe('true'));
    expect(spacing(50).getAttribute('aria-checked')).toBe('false');

    // A retry works once the API answers again.
    await user.click(spacing(50));
    await waitFor(() => expect(mapMiles()).toBe('0,50,100'));
    expect(screen.queryByText(/Map not updated/)).toBeNull();
  });
});

describe('matched places', () => {
  it('shows which places the origin and destination were matched to', async () => {
    await planTrip();
    const places = screen.getByLabelText('Matched places');
    // The full names from the server, shortened to "place, state or province".
    const lines = [...places.querySelectorAll('dl > div')].map((row) =>
      [row.querySelector('dt')?.textContent?.trim(), row.querySelector('dd')?.textContent].join(
        ': ',
      ),
    );
    expect(lines).toEqual(['From: Chicago, Ohio', 'To: Denver, Quebec']);
    expect(places.querySelector('[title*="Some County, Quebec"]')).toBeTruthy(); // full name on hover
  });
});
