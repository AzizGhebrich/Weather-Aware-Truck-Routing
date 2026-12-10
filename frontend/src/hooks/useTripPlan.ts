import { useCallback, useRef, useState } from 'react';

import { planTrip } from '../api/client';
import type { PlanRequest, PlanResponse } from '../types';

interface State {
  data: PlanResponse | null;
  /** The request that produced `data`, so it can be re-run with one field changed. */
  request: PlanRequest | null;
  loading: boolean;
  error: string | null;
}

/** Calls the planner; a new request cancels the one still in flight. */
export function useTripPlan() {
  const [state, setState] = useState<State>({
    data: null,
    request: null,
    loading: false,
    error: null,
  });
  const controller = useRef<AbortController | null>(null);

  const plan = useCallback(async (request: PlanRequest) => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await planTrip(request, current.signal);
      setState({ data, request, loading: false, error: null });
    } catch (err) {
      if (current.signal.aborted) return;
      const message = err instanceof Error ? err.message : 'Something went wrong';
      setState((s) => ({ ...s, loading: false, error: message }));
    }
  }, []);

  return { ...state, plan };
}
