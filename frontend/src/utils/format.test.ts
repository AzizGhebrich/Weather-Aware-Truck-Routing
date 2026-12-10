import { describe, expect, it } from 'vitest';

import { formatDuration, formatMiles, nextHourLocalInput, shortPlaceName } from './format';

describe('formatDuration', () => {
  it('shows minutes only under an hour', () => {
    expect(formatDuration(45 * 60)).toBe('45 min');
  });
  it('shows hours and padded minutes', () => {
    expect(formatDuration(3 * 3600 + 5 * 60)).toBe('3 h 05 min');
  });
});

describe('formatMiles', () => {
  it('rounds to whole miles', () => {
    expect(formatMiles(12.6)).toBe('13 mi');
  });
});

describe('nextHourLocalInput', () => {
  it('rounds up to the next full hour', () => {
    expect(nextHourLocalInput(new Date(2026, 11, 9, 14, 37))).toBe('2026-12-09T15:00');
  });
  it('rolls over midnight', () => {
    expect(nextHourLocalInput(new Date(2026, 11, 31, 23, 10))).toBe('2027-01-01T00:00');
  });
});

describe('shortPlaceName', () => {
  it.each([
    ['Columbus, Franklin County, Ohio, United States', 'Columbus, Ohio'],
    ['New York, United States', 'New York'],
    ['Columbus, Bartholomew County, Indiana, 47203, United States', 'Columbus, Indiana'],
    ['Montréal, Agglomération de Montréal, Québec, H2Y 1C6, Canada', 'Montréal, Québec'],
    [
      'Rue du Colombus, Saint-Émile, La Haute-Saint-Charles, Québec, Agglomération de Québec, Capitale-Nationale, Québec, Canada',
      'Rue du Colombus, Québec',
    ],
    ['Ohio', 'Ohio'],
  ])('%s → %s', (full, short) => {
    expect(shortPlaceName(full)).toBe(short);
  });
});
