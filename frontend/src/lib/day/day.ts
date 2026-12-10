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
	/** The location was set in Steward, not by the camera. */
	placed?: boolean;
	/** Set on the map and not confirmed yet. */
	draft?: boolean;
	chosen: boolean;
	title: string;
}

export interface Lane {
	key: string;
	label: string;
	/** CSS color of the camera. */
	color: string;
	/** Left out of the day: no strokes, shown so in its label. */
	hidden?: boolean;
	/** "10/100": with a location, of all; and said in full, for its title. */
	count?: string;
	countTitle?: string;
	/** Its photos are dated in two ways (the camera and the file differ). */
	differs?: boolean;
	/** After the label: the shift of its clock ("+1 h 7 min"). */
	badge?: string | null;
	strokes: Stroke[];
	/** Where its clock seems set back: before the photo at `t`. */
	cuts?: { t: number; title: string }[];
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

/** The location was set in Steward (by hand or by a suggestion), not by the camera. */
export const placed = (p: DayPhoto) => located(p) && p.place === 'steward';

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
	label: (camera: DayCamera) => string,
	cutTitle: (stepS: number) => string = () => '',
	drafts: ReadonlySet<string> = new Set(),
	count: (camera: DayCamera) => string = () => ''
): Lane[] {
	const times = new Map(day.photos.map((p) => [p.asset_id, timeMs(p.time)]));
	return day.cameras.map((camera) => ({
		key: cameraKey(camera),
		label: label(camera),
		color: colors.get(cameraKey(camera)) ?? cameraColor(0),
		hidden: camera.hidden,
		count: `${camera.located}/${camera.photos}`,
		countTitle: count(camera),
		differs: camera.differs,
		badge: shiftBadge(day, camera),
		strokes: day.photos
			.filter((p) => cameraKey(p) === cameraKey(camera))
			.map((p) => ({
				id: p.asset_id,
				t: timeMs(p.time),
				located: located(p) || drafts.has(p.asset_id),
				placed: placed(p),
				draft: drafts.has(p.asset_id),
				chosen: p.asset_id === chosen,
				title: `${p.file_name} · ${p.time.slice(11, 16)}`
			})),
		cuts: day.cuts
			.filter((c) => cameraKey(c) === cameraKey(camera) && times.has(c.after))
			.map((c) => ({ t: times.get(c.after)!, title: cutTitle(c.step_s) }))
	}));
}

/** The ways of the cameras: through their located photos, by time; a place set on the map and
 * not confirmed yet (`drafts`) stands for the photo's own, marked `draft`. */
export function ways(
	day: Day,
	drafts: ReadonlyMap<string, { lat: number; lon: number }> = new Map()
): { key: string; points: { lat: number; lon: number; draft?: boolean }[] }[] {
	return day.cameras.map((camera) => ({
		key: cameraKey(camera),
		points: day.photos
			.filter((p) => cameraKey(p) === cameraKey(camera))
			.flatMap((p) => {
				const draft = drafts.get(p.asset_id);
				if (draft) return [{ lat: draft.lat, lon: draft.lon, draft: true }];
				return located(p) ? [{ lat: p.latitude!, lon: p.longitude! }] : [];
			})
	}));
}

/** Where the photos were through the day, for the sun: every located photo, by time. */
export function fixes(day: Day): Fix[] {
	return day.photos
		.filter(located)
		.map((p) => ({ t: timeMs(p.time), lat: p.latitude!, lon: p.longitude! }))
		.sort((a, b) => a.t - b.t);
}

const HOUR_S = 3600;
const DAY_S = 86_400;

/** A shift typed by hand: "+1:07", "-0:05:30", "1:07", "+2d 3:00", "-90" (minutes); null if not. */
export function parseShift(text: string): number | null {
	const value = text.trim().replace('−', '-');
	const found = value.match(/^([+-])?\s*(?:(\d+)\s*d\s*)?(\d+)(?::(\d{1,2}))?(?::(\d{1,2}))?$/i);
	if (!found) return null;
	const [, sign, days, first, minutes, seconds] = found;
	const total =
		minutes === undefined
			? Number(days ?? 0) * DAY_S + Number(first) * 60
			: Number(days ?? 0) * DAY_S +
				Number(first) * HOUR_S +
				Number(minutes) * 60 +
				Number(seconds ?? 0);
	if (minutes !== undefined && Number(minutes) > 59) return null;
	if (seconds !== undefined && Number(seconds) > 59) return null;
	return sign === '-' ? -total : total;
}

/** A shift as it is typed back: "+1:07", "-0:05:30", "+2d 3:00". */
export function shiftText(seconds: number): string {
	const sign = seconds < 0 ? '-' : '+';
	let rest = Math.abs(Math.round(seconds));
	const days = Math.floor(rest / DAY_S);
	rest -= days * DAY_S;
	const hours = Math.floor(rest / HOUR_S);
	const minutes = Math.floor((rest % HOUR_S) / 60);
	const secs = rest % 60;
	const pad = (n: number) => String(n).padStart(2, '0');
	const time = `${hours}:${pad(minutes)}${secs ? `:${pad(secs)}` : ''}`;
	return `${sign}${days ? `${days}d ` : ''}${time}`;
}

/** The shift the camera's photos of the day have (the most of them), 0 without one. */
export function cameraShift(day: Day, camera: DayCamera): number {
	const counts = new Map<number, number>();
	for (const p of day.photos.filter((p) => cameraKey(p) === cameraKey(camera)))
		counts.set(p.shift_s, (counts.get(p.shift_s) ?? 0) + 1);
	let best = 0;
	let most = 0;
	for (const [shift, count] of counts)
		if (count > most || (count === most && shift === 0)) [best, most] = [shift, count];
	return best;
}

export type Scope = 'day' | 'trip' | 'onward' | 'always';

/** A time of the clock as the core takes it ("2024-05-14T10:00:00"). */
export const clockText = (ms: number) => new Date(ms).toISOString().slice(0, 19);

/** The times of the clock a shift covers for the scope: the day itself is the day on the time of
 * the day, moved back by the shift; the journey comes from the core. */
export function scopeRange(
	scope: Exclude<Scope, 'trip'>,
	date: string,
	shiftS: number
): { valid_from: string | null; valid_to: string | null } {
	const start = timeMs(`${date}T00:00:00`) - shiftS * 1000;
	if (scope === 'always') return { valid_from: null, valid_to: null };
	if (scope === 'onward') return { valid_from: clockText(start), valid_to: null };
	return { valid_from: clockText(start), valid_to: clockText(start + DAY_S * 1000) };
}

/** A period carried to the day: the same shift (and drift), its times stretched over the day. */
export function carried(
	period: {
		valid_from: string | null;
		valid_to: string | null;
		shift_s: number;
		drift_s_per_day: number;
	},
	date: string
): {
	valid_from: string | null;
	valid_to: string | null;
	shift_s: number;
	drift_s_per_day: number;
} {
	const day = scopeRange('day', date, period.shift_s);
	const from =
		period.valid_from === null
			? null
			: Math.min(timeMs(period.valid_from), timeMs(day.valid_from!));
	const to =
		period.valid_to === null ? null : Math.max(timeMs(period.valid_to), timeMs(day.valid_to!));
	// A drifting clock: the shift at the new start, so that the drift goes on as it did.
	const earlier =
		from !== null && period.valid_from !== null ? (from - timeMs(period.valid_from)) / 1000 : 0;
	return {
		valid_from: from === null ? null : clockText(from),
		valid_to: to === null ? null : clockText(to),
		shift_s: period.shift_s + Math.round((period.drift_s_per_day * earlier) / DAY_S),
		drift_s_per_day: period.drift_s_per_day
	};
}
