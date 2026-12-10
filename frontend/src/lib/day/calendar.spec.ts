// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { monthGrid, monthOf, shiftMonth } from './calendar.js';

describe('the calendar of the Day', () => {
	it('steps over the years', () => {
		expect(shiftMonth('2024-12', 1)).toBe('2025-01');
		expect(shiftMonth('2024-01', -1)).toBe('2023-12');
		expect(shiftMonth('2024-05', 0)).toBe('2024-05');
		expect(monthOf('2024-05-14')).toBe('2024-05');
	});

	it('lays the month in weeks from the first day of the week', () => {
		// May 2024 began on a Wednesday.
		const monday = monthGrid('2024-05', 1);
		expect(monday.slice(0, 3)).toEqual([null, null, '2024-05-01']);
		expect(monday.length % 7).toBe(0);
		expect(monday.filter(Boolean)).toHaveLength(31);
		const sunday = monthGrid('2024-05', 7);
		expect(sunday.slice(0, 4)).toEqual([null, null, null, '2024-05-01']);
		// A leap February.
		expect(monthGrid('2024-02', 1).filter(Boolean).at(-1)).toBe('2024-02-29');
	});
});
