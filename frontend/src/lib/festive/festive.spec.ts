// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { isFestive, SNOW_MS, snowOpacity } from './festive.js';

describe('the hat on the logo', () => {
	it('is there through 15 January 2027 and gone after it, by the local clock', () => {
		expect(isFestive(new Date(2026, 11, 25))).toBe(true);
		expect(isFestive(new Date(2027, 0, 15, 23, 59, 59))).toBe(true);
		expect(isFestive(new Date(2027, 0, 16))).toBe(false);
		expect(isFestive(new Date(2027, 11, 25))).toBe(false);
	});
});

describe('the snow', () => {
	it('comes, stays and thins out', () => {
		expect(snowOpacity(0)).toBe(0);
		expect(snowOpacity(SNOW_MS / 2)).toBe(1);
		expect(snowOpacity(SNOW_MS - 1000)).toBeCloseTo(1 / 3);
		expect(snowOpacity(SNOW_MS)).toBe(0);
	});
});
