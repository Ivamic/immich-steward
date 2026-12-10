// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { lightOf, lightSpans, placeAt, sunAltitude, timeMs } from './sun.js';

describe('the sun', () => {
	it('stands high at noon in summer and low at night', () => {
		// Lisbon, 21 June 2024: the sun culminates near 13:25 UTC+1 at about 75°.
		const noon = sunAltitude(Date.UTC(2024, 5, 21, 12, 25), 38.72, -9.14);
		expect(noon).toBeGreaterThan(73);
		expect(noon).toBeLessThan(76);
		expect(sunAltitude(Date.UTC(2024, 5, 21, 0, 0), 38.72, -9.14)).toBeLessThan(-20);
		// Tokyo, 21 December 2024, sunrise near 6:47 local (21:47 UTC the day before).
		expect(sunAltitude(Date.UTC(2024, 11, 20, 21, 30), 35.68, 139.77)).toBeLessThan(-0.833);
		expect(sunAltitude(Date.UTC(2024, 11, 20, 22, 10), 35.68, 139.77)).toBeGreaterThan(-0.833);
	});

	it('tells day, twilight and night apart', () => {
		expect([lightOf(10), lightOf(-3), lightOf(-12)]).toEqual(['day', 'twilight', 'night']);
	});

	it('follows the way of the day', () => {
		const fixes = [
			{ t: 0, lat: 10, lon: 20 },
			{ t: 100, lat: 20, lon: 40 }
		];
		expect(placeAt(fixes, 50)).toEqual({ lat: 15, lon: 30 });
		expect(placeAt(fixes, -5)).toEqual(fixes[0]);
		expect(placeAt(fixes, 500)).toEqual(fixes[1]);
		expect(placeAt([], 0)).toBeNull();
	});

	it('lays the light of the day in spans, by the place at each moment', () => {
		const from = timeMs('2024-06-21T00:00:00');
		const to = timeMs('2024-06-22T00:00:00');
		const lisbon = [{ t: from, lat: 38.72, lon: -9.14 }];
		const spans = lightSpans(lisbon, from, to, 3600);
		expect(spans.map((s) => s.light)).toEqual(['night', 'twilight', 'day', 'twilight', 'night']);
		const sunrise = spans[2].from;
		// About 6:12 local time.
		expect(Math.abs(sunrise - timeMs('2024-06-21T06:12:00'))).toBeLessThan(10 * 60_000);
		// A flight east in the evening brings the night sooner.
		const east = [...lisbon, { t: timeMs('2024-06-21T18:00:00'), lat: 41, lon: 29 }];
		const night = (list: typeof spans) => list.find((s) => s.light === 'night' && s.from > sunrise);
		expect(night(lightSpans(east, from, to, 3600))!.from).toBeLessThan(night(spans)!.from);
		expect(lightSpans([], from, to, null)).toEqual([]);
	});
});
