// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { carried, parseShift, scopeRange, shiftText } from './day.js';

describe('the shift of a clock', () => {
	it('is typed as hours and minutes, with days and seconds if need be', () => {
		expect(parseShift('+1:07')).toBe(4020);
		expect(parseShift('1:07')).toBe(4020);
		expect(parseShift('−0:05:30')).toBe(-330);
		expect(parseShift('-90')).toBe(-5400);
		expect(parseShift('+2d 3:00')).toBe(2 * 86_400 + 3 * 3600);
		expect(parseShift('1:75')).toBeNull();
		expect(parseShift('soon')).toBeNull();
	});

	it('is written back as it is typed', () => {
		for (const s of [4020, -330, 0, 2 * 86_400 + 3 * 3600, -86_400])
			expect(parseShift(shiftText(s))).toBe(s);
		expect(shiftText(4020)).toBe('+1:07');
		expect(shiftText(-330)).toBe('-0:05:30');
	});

	it('covers the clock times of the scope', () => {
		// A clock 67 minutes fast: the day is from 1:07 to 1:07 the day after, by the clock.
		expect(scopeRange('day', '2024-05-14', -4020)).toEqual({
			valid_from: '2024-05-14T01:07:00',
			valid_to: '2024-05-15T01:07:00'
		});
		expect(scopeRange('onward', '2024-05-14', 0)).toEqual({
			valid_from: '2024-05-14T00:00:00',
			valid_to: null
		});
		expect(scopeRange('always', '2024-05-14', 60)).toEqual({ valid_from: null, valid_to: null });
	});

	it('is carried to a day by stretching its period, the drift going on', () => {
		const before = {
			valid_from: '2024-05-12T00:00:00',
			valid_to: '2024-05-13T00:00:00',
			shift_s: -4020,
			drift_s_per_day: 0
		};
		expect(carried(before, '2024-05-14')).toEqual({
			valid_from: '2024-05-12T00:00:00',
			valid_to: '2024-05-15T01:07:00',
			shift_s: -4020,
			drift_s_per_day: 0
		});
		// A period after the day, drifting 10 s a day: it starts two days and 10 minutes earlier.
		const after = {
			valid_from: '2024-05-16T00:00:00',
			valid_to: null,
			shift_s: 600,
			drift_s_per_day: 10
		};
		const stretched = carried(after, '2024-05-14');
		expect(stretched.valid_from).toBe('2024-05-13T23:50:00');
		expect(stretched.valid_to).toBeNull();
		expect(stretched.shift_s).toBe(600 - 20);
	});
});
