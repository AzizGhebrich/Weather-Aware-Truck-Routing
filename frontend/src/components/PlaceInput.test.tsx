// @vitest-environment jsdom
/**
 * Origin / destination suggestions (Photon, through /api/places/suggest).
 * The real form is rendered; fetch is faked and records every request.
 */
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { PlaceSuggestion, PlanRequest } from '../types';
import { RouteForm } from './RouteForm';

const COLUMBUS_OH: PlaceSuggestion = {
  label: 'Columbus, Ohio',
  detail: 'City · Franklin County · United States',
  kind: 'city',
  lat: 39.9623,
  lon: -83.0007,
};
const COLUMBUS_GA: PlaceSuggestion = {
  label: 'Columbus, Georgia',
  detail: 'City · Muscogee · United States',
  kind: 'city',
  lat: 32.46,
  lon: -84.99,
};
const NEW_YORK: PlaceSuggestion = {
  label: 'New York, New York',
  detail: 'City · United States',
  kind: 'city',
  lat: 40.7127,
  lon: -74.006,
};

let suggestionsFor: (q: string) => PlaceSuggestion[] = () => [];
let suggestStatus = 200;
const fetchMock = vi.fn(async (url: string) => {
  const q = new URL(url, 'http://localhost').searchParams.get('q') ?? '';
  return {
    ok: suggestStatus < 400,
    status: suggestStatus,
    json: async () => ({ results: suggestionsFor(q), available: suggestStatus < 400 }),
  };
});
const queries = () =>
  fetchMock.mock.calls.map(([url]) => new URL(url, 'http://localhost').searchParams.get('q'));

const onSubmit = vi.fn<(request: PlanRequest) => void>();

beforeEach(() => {
  suggestionsFor = (q) =>
    q.toLowerCase().startsWith('colo') || q.toLowerCase().startsWith('colu')
      ? [COLUMBUS_OH, COLUMBUS_GA]
      : q.toLowerCase().startsWith('new')
        ? [NEW_YORK]
        : [];
  suggestStatus = 200;
  fetchMock.mockClear();
  onSubmit.mockClear();
  vi.stubGlobal('fetch', fetchMock);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function setup() {
  const user = userEvent.setup();
  render(
    <RouteForm loading={false} interval={25} onIntervalChange={() => {}} onSubmit={onSubmit} />,
  );
  const destination = screen.getByRole('combobox', { name: 'Destination' });
  const origin = screen.getByRole('combobox', { name: 'Origin' });
  return { user, origin, destination };
}

async function typeInto(
  user: ReturnType<typeof userEvent.setup>,
  input: HTMLElement,
  text: string,
) {
  await user.clear(input);
  await user.type(input, text);
}

const options = () => screen.queryAllByRole('option').map((o) => o.textContent);
const submitted = () => onSubmit.mock.calls.at(-1)![0];

describe('place suggestions', () => {
  it('suggests places while typing, even with a typo', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colombus');

    await waitFor(() => expect(options()).toHaveLength(2));
    expect(options()[0]).toContain('Columbus, Ohio');
    expect(options()[0]).toContain('Franklin County');
    expect(destination.getAttribute('aria-expanded')).toBe('true');
  });

  it('waits for a pause in typing: one request, not one per letter', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Columbus');
    await waitFor(() => expect(options()).toHaveLength(2));
    expect(queries()).toEqual(['Columbus']);
  });

  it('does not search for fewer than two letters', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'C');
    await new Promise((r) => setTimeout(r, 400));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('a clicked suggestion fills the input and sends its exact coordinates', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colombus');
    await user.click(await screen.findByRole('option', { name: /Columbus, Ohio/ }));

    expect(destination).toHaveProperty('value', 'Columbus, Ohio');
    expect(screen.queryAllByRole('option')).toHaveLength(0);
    expect(screen.getByText('Exact place selected')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: /plan routes/i }));
    expect(submitted()).toMatchObject({
      origin: 'Chicago, IL',
      destination: 'Columbus, Ohio',
      destination_point: { lat: 39.9623, lon: -83.0007 },
    });
    expect(submitted()).not.toHaveProperty('origin_point'); // origin was typed, not picked
  });

  it('works from the keyboard: arrows move, Enter picks without submitting', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colum');
    await waitFor(() => expect(options()).toHaveLength(2));

    await user.keyboard('{ArrowDown}{ArrowDown}');
    const active = destination.getAttribute('aria-activedescendant');
    expect(document.getElementById(active!)?.textContent).toContain('Columbus, Georgia');

    await user.keyboard('{Enter}');
    expect(destination).toHaveProperty('value', 'Columbus, Georgia');
    expect(onSubmit).not.toHaveBeenCalled();

    await user.keyboard('{Enter}'); // list closed: Enter now submits the form
    expect(submitted().destination_point).toEqual({ lat: 32.46, lon: -84.99 });
  });

  it('arrow keys wrap around the list', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colum');
    await waitFor(() => expect(options()).toHaveLength(2));
    await user.keyboard('{ArrowUp}');
    const active = destination.getAttribute('aria-activedescendant');
    expect(document.getElementById(active!)?.textContent).toContain('Columbus, Georgia');
  });

  it('Escape closes the list and keeps the typed text', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colum');
    await waitFor(() => expect(options()).toHaveLength(2));
    await user.keyboard('{Escape}');
    expect(screen.queryAllByRole('option')).toHaveLength(0);
    expect(destination).toHaveProperty('value', 'Colum');
  });

  it('typing after a pick drops the exact coordinates', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colum');
    await user.click(await screen.findByRole('option', { name: /Columbus, Ohio/ }));
    await user.type(destination, ' downtown');

    expect(screen.queryByText('Exact place selected')).toBeNull();
    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: /plan routes/i }));
    expect(submitted().destination).toBe('Columbus, Ohio downtown');
    expect(submitted()).not.toHaveProperty('destination_point');
  });

  it('origin and destination each keep their own pick', async () => {
    const { user, origin, destination } = setup();
    await typeInto(user, origin, 'New Y');
    await user.click(await screen.findByRole('option', { name: /New York/ }));
    await typeInto(user, destination, 'Colum');
    await user.click(await screen.findByRole('option', { name: /Columbus, Ohio/ }));

    await user.click(screen.getByRole('button', { name: /plan routes/i }));
    expect(submitted()).toMatchObject({
      origin: 'New York, New York',
      origin_point: { lat: 40.7127, lon: -74.006 },
      destination: 'Columbus, Ohio',
      destination_point: { lat: 39.9623, lon: -83.0007 },
    });
  });

  it('leaving the field closes the list', async () => {
    const { user, destination } = setup();
    await typeInto(user, destination, 'Colum');
    await waitFor(() => expect(options()).toHaveLength(2));
    await user.tab();
    expect(screen.queryAllByRole('option')).toHaveLength(0);
  });

  it('when suggestions are unavailable, typing and planning still work', async () => {
    suggestStatus = 503;
    const { user, destination } = setup();
    await typeInto(user, destination, 'Columbus, OH');
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryAllByRole('option')).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: /plan routes/i }));
    expect(submitted().destination).toBe('Columbus, OH');
  });

  it('the default places are not searched until the user edits them', async () => {
    setup();
    await new Promise((r) => setTimeout(r, 400));
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
