import { CircleCheck, LoaderCircle, MapPin } from 'lucide-react';
import { type KeyboardEvent, useId, useState } from 'react';

import { usePlaceSuggestions } from '../hooks/usePlaceSuggestions';
import type { PlaceSuggestion, PlaceValue } from '../types';

interface Props {
  label: string;
  value: PlaceValue;
  onChange: (value: PlaceValue) => void;
}

/**
 * Text input with place suggestions (ARIA combobox pattern).
 * Picking a suggestion stores its exact coordinates; typing again clears them,
 * and free text is still accepted (the backend geocodes it).
 */
export function PlaceInput({ label, value, onChange }: Props) {
  const id = useId();
  const listId = `${id}-list`;
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const { results, loading } = usePlaceSuggestions(value.text, open);
  const expanded = open && results.length > 0;

  const pick = (suggestion: PlaceSuggestion) => {
    onChange({ text: suggestion.label, point: { lat: suggestion.lat, lon: suggestion.lon } });
    setOpen(false);
    setActive(-1);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!expanded) {
        setOpen(true);
        return;
      }
      event.preventDefault();
      const down = event.key === 'ArrowDown';
      const count = results.length;
      // From no highlight, ↓ goes to the first suggestion and ↑ to the last; both wrap around.
      setActive((i) => (i < 0 ? (down ? 0 : count - 1) : (i + (down ? 1 : -1) + count) % count));
    } else if (event.key === 'Enter' && expanded && active >= 0) {
      event.preventDefault(); // pick, don't submit the form
      pick(results[active]);
    } else if (event.key === 'Escape' && expanded) {
      event.preventDefault();
      setOpen(false);
      setActive(-1);
    }
  };

  return (
    <div className="place-input">
      <label htmlFor={id}>{label}</label>
      <div className="place-input__field">
        <input
          id={id}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={listId}
          aria-activedescendant={expanded && active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          value={value.text}
          onChange={(e) => {
            onChange({ text: e.target.value, point: null });
            setOpen(true);
            setActive(-1);
          }}
          onKeyDown={onKeyDown}
          onBlur={() => setOpen(false)}
          required
          maxLength={200}
        />
        <span className="place-input__status" aria-hidden>
          {loading ? (
            <LoaderCircle size={14} className="spin" />
          ) : value.point ? (
            <CircleCheck size={14} className="place-input__exact" />
          ) : null}
        </span>
      </div>
      {value.point && <span className="sr-only">Exact place selected</span>}
      <ul
        id={listId}
        role="listbox"
        aria-label={`${label} suggestions`}
        className="suggestions"
        hidden={!expanded}
      >
        {results.map((s, i) => (
          <li
            key={`${s.label}|${s.kind}|${s.lat}`}
            id={`${listId}-${i}`}
            role="option"
            aria-selected={i === active}
            className="suggestion"
            // mousedown fires before the input's blur closes the list
            onMouseDown={(e) => {
              e.preventDefault();
              pick(s);
            }}
            onMouseEnter={() => setActive(i)}
          >
            <MapPin size={14} aria-hidden />
            <span>
              <span className="suggestion__label">{s.label}</span>
              <span className="suggestion__detail">{s.detail}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
