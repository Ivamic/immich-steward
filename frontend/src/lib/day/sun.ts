// SPDX-License-Identifier: AGPL-3.0-or-later
// Day, twilight or night at a place and moment, for the background of the time scale of the Day
// (`_dev/34-day-on-map.md`, 9, 10): a photo dark as night laid at noon shows at a glance. The
// place follows the way of the day, the sun is reckoned where the photos were at each moment.
//
// The sun by the short formulas of the Astronomical Almanac (about 0.01° in the declination for
// years 1950–2050): enough for minutes of twilight, no library needed.

const RAD = Math.PI / 180;
const DAY_MS = 86_400_000;

/** The height of the sun over the horizon, in degrees, at the moment (ms since 1970, UTC). */
export function sunAltitude(utcMs: number, lat: number, lon: number): number {
	const d = utcMs / DAY_MS + 2440587.5 - 2451545.0;
	const g = (357.529 + 0.98560028 * d) * RAD;
	const q = 280.459 + 0.98564736 * d;
	const L = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD;
	const e = (23.439 - 0.00000036 * d) * RAD;
	const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L));
	const dec = Math.asin(Math.sin(e) * Math.sin(L));
	const gmst = (18.697374558 + 24.06570982441908 * d) * 15 * RAD;
	const hour = gmst + lon * RAD - ra;
	const phi = lat * RAD;
	const sin = Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(hour);
	return Math.asin(Math.max(-1, Math.min(1, sin))) / RAD;
}

export type Light = 'day' | 'twilight' | 'night';

/** Day from the moment the upper edge of the sun shows (refraction included); twilight while
 * it is less than 6° below the horizon (civil twilight); night after. */
export function lightOf(altitude: number): Light {
	if (altitude > -0.833) return 'day';
	return altitude > -6 ? 'twilight' : 'night';
}

/** A located moment of the day: its time (ms, of the time of the day read as if UTC). */
export interface Fix {
	t: number;
	lat: number;
	lon: number;
}

/** Where the photos were at the moment: between the located photos just before and after it,
 * by time; before the first and after the last, there. Null without any. */
export function placeAt(fixes: readonly Fix[], t: number): { lat: number; lon: number } | null {
	if (!fixes.length) return null;
	if (t <= fixes[0].t) return fixes[0];
	const last = fixes[fixes.length - 1];
	if (t >= last.t) return last;
	let low = 0;
	let high = fixes.length - 1;
	while (high - low > 1) {
		const mid = (low + high) >> 1;
		if (fixes[mid].t <= t) low = mid;
		else high = mid;
	}
	const a = fixes[low];
	const b = fixes[high];
	const share = b.t === a.t ? 0 : (t - a.t) / (b.t - a.t);
	return { lat: a.lat + (b.lat - a.lat) * share, lon: a.lon + (b.lon - a.lon) * share };
}

export interface LightSpan {
	from: number;
	to: number;
	light: Light;
}

const STEP_MS = 5 * 60_000;

/**
 * The light from `from` to `to` (times of the day, ms read as UTC), as spans of one light each.
 * `offsetS`: how far the time of the day is from UTC; null: by the longitude of the place (the
 * sun's own time, up to an hour or two off where the zone is wide).
 */
export function lightSpans(
	fixes: readonly Fix[],
	from: number,
	to: number,
	offsetS: number | null
): LightSpan[] {
	const spans: LightSpan[] = [];
	for (let t = from; t < to; t += STEP_MS) {
		const middle = Math.min(t + STEP_MS / 2, to);
		const place = placeAt(fixes, middle);
		if (!place) return [];
		const offset = offsetS ?? Math.round(place.lon / 15) * 3600;
		const light = lightOf(sunAltitude(middle - offset * 1000, place.lat, place.lon));
		const end = Math.min(t + STEP_MS, to);
		const previous = spans[spans.length - 1];
		if (previous?.light === light) previous.to = end;
		else spans.push({ from: t, to: end, light });
	}
	return spans;
}

/** A time of the day as the core sends it ("2024-05-14T10:00:00", no zone), as ms. */
export const timeMs = (value: string): number => Date.parse(`${value.slice(0, 19)}Z`);
