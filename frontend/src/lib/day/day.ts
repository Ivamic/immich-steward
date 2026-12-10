// SPDX-License-Identifier: AGPL-3.0-or-later
// What the Day on the map (D-319) draws, made of the day the core sends: the lanes of the time
// scale, the ways of the cameras on the map, the points offered, the place for the sun.
import type { Day, DayCamera, DayPhoto } from '#lib/api.js';
import { formatDelta } from '#lib/suggestions/format.js';
import { timeMs, type Fix } from './sun.js';

export interface Stroke {
	id: string;
	/** The time of the day, ms read as UTC. */
	t: number;
	located: boolean;
	chosen: boolean;
	title: string;
}

export interface Lane {
	key: string;
	label: string;
	/** CSS color of the camera. */
	color: string;
	/** After the label: the shift of its clock ("+1 h 7 min"). */
	badge?: string | null;
	strokes: Stroke[];
}

/** A camera of the day (of whose photos: a partner's model is another camera). */
export const cameraKey = (c: { owner_id: string; camera: string }) => `${c.owner_id}|${c.camera}`;

/** The color of the camera: the palette of the modules, tuned for both themes. */
export const cameraColor = (index: number) => `var(--module-${(index % 8) + 1})`;

/** The colors of the cameras of the day, in their order. */
export function cameraColors(day: Day): Map<string, string> {
	return new Map(day.cameras.map((c, i) => [cameraKey(c), cameraColor(i)]));
}

export const located = (p: DayPhoto) => p.latitude !== null && p.longitude !== null;

/** The account's own photos of the day itself without a location: those it can place. */
export const toPlace = (day: Day) =>
	day.photos.filter((p) => !located(p) && p.partner === null && !p.overlap);

/** The shift of the camera on the day, as a badge ("+1 h 7 min"), if any. */
export function shiftBadge(day: Day, camera: DayCamera): string | null {
	const shifts = new Set(
		day.photos.filter((p) => cameraKey(p) === cameraKey(camera)).map((p) => p.shift_s)
	);
	shifts.delete(0);
	if (shifts.size === 0) return null;
	const [first] = shifts;
	return shifts.size === 1 ? formatDelta(first) : `${formatDelta(first)}…`;
}

export function lanes(
	day: Day,
	chosen: string | null,
	colors: Map<string, string>,
	label: (camera: DayCamera) => string
): Lane[] {
	return day.cameras.map((camera) => ({
		key: cameraKey(camera),
		label: label(camera),
		color: colors.get(cameraKey(camera)) ?? cameraColor(0),
		badge: shiftBadge(day, camera),
		strokes: day.photos
			.filter((p) => cameraKey(p) === cameraKey(camera))
			.map((p) => ({
				id: p.asset_id,
				t: timeMs(p.time),
				located: located(p),
				chosen: p.asset_id === chosen,
				title: `${p.file_name} · ${p.time.slice(11, 16)}`
			}))
	}));
}

/** The ways of the cameras: through their located photos, by time. */
export function ways(day: Day): { key: string; points: { lat: number; lon: number }[] }[] {
	return day.cameras.map((camera) => ({
		key: cameraKey(camera),
		points: day.photos
			.filter((p) => cameraKey(p) === cameraKey(camera) && located(p))
			.map((p) => ({ lat: p.latitude!, lon: p.longitude! }))
	}));
}

/** Where the photos were through the day, for the sun: every located photo, by time. */
export function fixes(day: Day): Fix[] {
	return day.photos
		.filter(located)
		.map((p) => ({ t: timeMs(p.time), lat: p.latitude!, lon: p.longitude! }))
		.sort((a, b) => a.t - b.t);
}
