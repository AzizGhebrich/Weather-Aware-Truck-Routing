import { useEffect, useState } from 'react';

import { suggestPlaces } from '../api/client';
import type { PlaceSuggestion } from '../types';

export const SUGGEST_DELAY_MS = 250;
export const MIN_QUERY_LENGTH = 2;

/**
 * Suggestions for `query`, fetched after a short pause in typing.
 * A newer query cancels the older request, so results never arrive out of order.
 */
export function usePlaceSuggestions(query: string, enabled: boolean) {
  const [results, setResults] = useState<PlaceSuggestion[]>([]);
  const [loading, setLoading] = useState(false);
  const trimmed = query.trim();
  const active = enabled && trimmed.length >= MIN_QUERY_LENGTH;

  useEffect(() => {
    if (!active) {
      setResults([]);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    const timer = setTimeout(() => {
      suggestPlaces(trimmed, controller.signal)
        .then((found) => setResults(found))
        .catch(() => {
          // Aborted or offline: keep whatever is shown; typing still works.
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, SUGGEST_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [trimmed, active]);

  return { results, loading: active && loading };
}
