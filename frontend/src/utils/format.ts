export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / 60);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `${hours} h ${String(minutes).padStart(2, '0')} min` : `${minutes} min`;
}

const dateTimeFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: '2-digit',
  minute: '2-digit',
  day: 'numeric',
  month: 'short',
});

export function formatDateTime(iso: string): string {
  return dateTimeFormat.format(new Date(iso));
}

const shortTimeFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: '2-digit',
  minute: '2-digit',
});

/** Compact "Fri 04:25" for tables, where the full date does not fit. */
export function formatShortDateTime(iso: string): string {
  return shortTimeFormat.format(new Date(iso));
}

export function formatMiles(miles: number): string {
  return `${Math.round(miles).toLocaleString()} mi`;
}

/** Value for <input type="datetime-local">, in local time, rounded up to the next hour. */
export function nextHourLocalInput(now: Date = new Date()): string {
  const d = new Date(now);
  d.setMinutes(0, 0, 0);
  d.setHours(d.getHours() + 1);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}

const COUNTRIES = new Set(['United States', 'Canada']);

/**
 * "Columbus, Franklin County, Ohio, United States" → "Columbus, Ohio".
 * Keeps the first part (the place) and the last part before the country (the state or province).
 */
export function shortPlaceName(fullName: string): string {
  const parts = fullName
    .split(',')
    .map((p) => p.trim())
    .filter(
      (p) =>
        p && !COUNTRIES.has(p) && !/^\d[\d\s-]*$/.test(p) && !/^[A-Z]\d[A-Z] ?\d[A-Z]\d$/.test(p),
    );
  if (parts.length <= 1) return parts[0] ?? fullName;
  return `${parts[0]}, ${parts[parts.length - 1]}`;
}
