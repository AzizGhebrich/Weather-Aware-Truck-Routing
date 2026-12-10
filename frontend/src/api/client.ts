import type { PlaceSuggestion, PlanRequest, PlanResponse } from '../types';

export class ApiError extends Error {}

/** Turn a DRF error body ({detail} or {field: [messages]}) into one readable line. */
function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === 'string') return record.detail;
    const messages = Object.entries(record).map(([field, value]) => {
      const text = Array.isArray(value) ? value.join(' ') : String(value);
      return field === 'non_field_errors' ? text : `${field}: ${text}`;
    });
    if (messages.length) return messages.join(' · ');
  }
  return `Request failed (${status})`;
}

export async function planTrip(request: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  const response = await fetch('/api/routes/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(body, response.status));
  return body as PlanResponse;
}

/** Cities, counties and states matching what the user is typing. Never throws on a service error. */
export async function suggestPlaces(
  query: string,
  signal?: AbortSignal,
): Promise<PlaceSuggestion[]> {
  const response = await fetch(`/api/places/suggest?q=${encodeURIComponent(query)}`, { signal });
  if (!response.ok) return [];
  const body = (await response.json().catch(() => null)) as { results?: PlaceSuggestion[] } | null;
  return body?.results ?? [];
}
