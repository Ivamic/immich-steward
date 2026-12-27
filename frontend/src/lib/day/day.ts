// SPDX-License-Identifier: AGPL-3.0-or-later
// What the Day on the map (D-319) draws, made of the day the core sends: the lanes of the time
// scale, the ways of the cameras on the map, the points offered, the place for the sun.
import type {
	Day,
	DayCamera,
	DayPhoto,
	DaySuggestion,
	DayTrack,
	ModuleSuggestions,
	TriedShift
} from '#lib/api.js';
import type { LatLon } from '#lib/coords.js';
import { formatDelta } from '#lib/suggestions/format.js';
import type { WayPoint } from '#lib/map/markers.js';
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
	/** Of its photos, the share with a location (0…1). */
	share?: number;
	/** Its photos are dated in two ways (the camera and the file differ). */
	differs?: boolean;
	/** A partner's camera: whose. */
	partner?: string | null;
	/** After the label: the shift of its clock ("+1 h 7 min"). */
	badge?: string | null;
	strokes: Stroke[];
	/** Where its clock seems set back: before the photo at `t`. */
	/** Keyed by the photo after it: two photos may share their time (an edited copy). */
	cuts?: { id: string; t: number; title: string }[];
	/** A GPS track (D-329), not a camera: `runs` are the spans it covers, no strokes. */
	track?: boolean;
	runs?: { from: number; to: number }[];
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
		partner: camera.partner ?? null,
		color: colors.get(cameraKey(camera)) ?? cameraColor(0),
		hidden: camera.hidden,
		// A partner's photos are all located here (those without a location are left out):
		// how many, no share to fill.
		count: camera.partner ? `${camera.photos}` : `${camera.located}/${camera.photos}`,
		share: camera.partner ? 0 : camera.photos ? camera.located / camera.photos : 0,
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
			.map((c) => ({ id: c.after, t: times.get(c.after)!, title: cutTitle(c.step_s) }))
	}));
}

/** The ways of the cameras: through their located photos, by time; a place set on the map and
 * not confirmed yet (`drafts`) stands for the photo's own, marked `draft`. */
export function ways(
	day: Day,
	drafts: ReadonlyMap<string, { lat: number; lon: number }> = new Map()
): { key: string; points: WayPoint[] }[] {
	return day.cameras.map((camera) => ({
		key: cameraKey(camera),
		points: day.photos
			.filter((p) => cameraKey(p) === cameraKey(camera))
			.flatMap((p) => {
				const draft = drafts.get(p.asset_id);
				const overlap = p.overlap || undefined;
				if (draft) return [{ lat: draft.lat, lon: draft.lon, draft: true, overlap }];
				return located(p) ? [{ lat: p.latitude!, lon: p.longitude!, overlap }] : [];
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

// The points offered on the way of the day, as the core finds them (`day.suggest`), for places
// not confirmed yet: the same numbers.
const BASE_RADIUS_M = 50;
const SPEED_M_S = 1;
const MAX_RADIUS_M = 20_000;
const MAX_SPEED_M_S = 70;
const MOST_GAP_MS = 6 * 3_600_000;
/** How far a place right only to the district, the city… may be off (D-321). */
const ROUGH_M: Record<string, number> = {
	country: 300_000,
	region: 100_000,
	city: 10_000,
	district: 2_000
};

/** The circle of a place right only to the district, the city…; 0 when exact. */
export const markRadiusM = (mark: string | null | undefined): number =>
	mark ? (ROUGH_M[mark] ?? 0) : 0;

/** The suggestions of a photo as the Day shows them: "Nearby in time" resting only on photos of
 * the photo's own camera that lie on the map that day is left out, its way shows as much. Those
 * of another camera stay: they are the hint (another device about the same time). */
export function beyondOwnWay(
	modules: ModuleSuggestions[],
	photos: DayPhoto[]
): ModuleSuggestions[] {
	const onMap = new Set(photos.filter(located).map((p) => p.asset_id));
	return modules.map((module) =>
		// The tracks of the day are on its map, and their point is the one offered (D-329).
		module.module === 'track'
			? { ...module, candidates: [] }
			: module.module !== 'time_neighbors'
				? module
				: {
						...module,
						candidates: module.candidates.filter((c) => {
							const neighbors = c.evidence.neighbors ?? [];
							return !(
								neighbors.length &&
								neighbors.every((n) => n.same_camera === true && onMap.has(n.asset_id))
							);
						})
					}
	);
}

/** Great-circle distance (haversine), in meters. */
export function distanceM(a: { lat: number; lon: number }, b: { lat: number; lon: number }) {
	const rad = Math.PI / 180;
	const dp = (b.lat - a.lat) * rad;
	const dl = (b.lon - a.lon) * rad;
	const h =
		Math.sin(dp / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dl / 2) ** 2;
	return 2 * 6_371_000 * Math.asin(Math.sqrt(h));
}

/** A point for each photo without a location, between the located photos just before and after
 * it, or at the nearer one; a place not confirmed yet (`drafts`) counts as the photo's location.
 * The located photos are those of its own camera and of the cameras linked with it on the day
 * (`along`: camera key → the keys of its group, D-336, D-337); unlinked, a camera keeps to its own. */
export function suggest(
	photos: DayPhoto[],
	drafts: ReadonlyMap<string, { point: { lat: number; lon: number }; mark: string | null }>,
	along: ReadonlyMap<string, readonly string[]> = new Map()
): DaySuggestion[] {
	interface Known {
		camera: string;
		id: string;
		t: number;
		lat: number;
		lon: number;
		mark: string | null;
	}
	const fixes: Known[] = photos.flatMap((p) => {
		const draft = drafts.get(p.asset_id);
		const camera = cameraKey(p);
		if (draft)
			return [{ camera, id: p.asset_id, t: timeMs(p.time), ...draft.point, mark: draft.mark }];
		return located(p)
			? [
					{
						camera,
						id: p.asset_id,
						t: timeMs(p.time),
						lat: p.latitude!,
						lon: p.longitude!,
						mark: p.place_mark ?? null
					}
				]
			: [];
	});
	const rough = (...of: Known[]) => Math.max(0, ...of.map((f) => markRadiusM(f.mark)));
	const found: DaySuggestion[] = [];
	for (const photo of photos) {
		if (located(photo) || drafts.has(photo.asset_id)) continue;
		const t = timeMs(photo.time);
		const own = cameraKey(photo);
		const ways = new Set([own, ...(along.get(own) ?? [])]);
		let before: Known | null = null;
		let after: Known | null = null;
		for (const f of fixes) {
			if (!ways.has(f.camera)) continue;
			if (f.t <= t && (!before || f.t > before.t)) before = f;
			if (f.t > t && (!after || f.t < after.t)) after = f;
		}
		if (before && t - before.t > MOST_GAP_MS) before = null;
		if (after && after.t - t > MOST_GAP_MS) after = null;
		if (before && after) {
			const gap = (after.t - before.t) / 1000;
			const distance = distanceM(before, after);
			if (gap > 0 && distance / gap <= MAX_SPEED_M_S) {
				const share = (t - before.t) / 1000 / gap;
				const nearest = Math.min(t - before.t, after.t - t) / 1000;
				found.push({
					asset_id: photo.asset_id,
					latitude: before.lat + (after.lat - before.lat) * share,
					longitude: before.lon + (after.lon - before.lon) * share,
					radius_m: Math.max(
						Math.min(BASE_RADIUS_M + distance / 4 + SPEED_M_S * nearest, MAX_RADIUS_M),
						rough(before, after)
					),
					before: before.id,
					after: after.id,
					gap_s: nearest
				});
				continue;
			}
		}
		const near = [before, after]
			.filter((f): f is Known => f !== null)
			.sort((a, b) => Math.abs(a.t - t) - Math.abs(b.t - t))[0];
		if (!near) continue;
		const gap = Math.abs(near.t - t) / 1000;
		found.push({
			asset_id: photo.asset_id,
			latitude: near.lat,
			longitude: near.lon,
			radius_m: Math.max(Math.min(BASE_RADIUS_M + SPEED_M_S * gap, MAX_RADIUS_M), rough(near)),
			before: near.t <= t ? near.id : null,
			after: near.t > t ? near.id : null,
			gap_s: gap
		});
	}
	return found;
}

/** The photos of the shown cameras of a day, by camera: kept from the days loaded, to show a
 * camera again at once (the server leaves out the photos of a hidden one). */
export function stashPhotos(stash: Map<string, DayPhoto[]>, day: Day) {
	for (const camera of day.cameras) {
		if (camera.hidden) continue;
		const key = cameraKey(camera);
		stash.set(
			key,
			day.photos.filter((p) => cameraKey(p) === key)
		);
	}
}

/** The day as it is with these cameras hidden, at once, before the server answers: the cameras
 * hidden since the day was loaded lose their photos and points offered, those shown again get
 * the photos they had (the points offered for them come with the day again). */
export function withHidden(day: Day, hidden: Set<string>, stash: Map<string, DayPhoto[]>): Day {
	const changed = day.cameras.filter((c) => c.hidden !== hidden.has(cameraKey(c)));
	if (!changed.length) return day;
	const kept = day.photos.filter((p) => !hidden.has(cameraKey(p)));
	const there = new Set(kept.map((p) => p.asset_id));
	const back = changed
		.filter((c) => !hidden.has(cameraKey(c)))
		.flatMap((c) => stash.get(cameraKey(c)) ?? [])
		.filter((p) => !there.has(p.asset_id));
	const photos = [...kept, ...back].sort(
		(a, b) => timeMs(a.time) - timeMs(b.time) || a.asset_id.localeCompare(b.asset_id)
	);
	const shown = new Set(photos.map((p) => p.asset_id));
	return {
		...day,
		cameras: day.cameras.map((c) => ({ ...c, hidden: hidden.has(cameraKey(c)) })),
		photos,
		suggestions: day.suggestions.filter((s) => shown.has(s.asset_id)),
		cuts: day.cuts.filter((c) => !hidden.has(cameraKey(c)))
	};
}

/** How far a point is from the ways of the cameras of the day (their lines, or a lone point),
 * in meters; null without any. A suggestion far from them is less likely for a photo of it. */
export function wayDistanceM(
	point: { lat: number; lon: number },
	ways: { points: { lat: number; lon: number }[] }[]
): number | null {
	let best: number | null = null;
	const keep = (meters: number) => (best = best === null ? meters : Math.min(best, meters));
	for (const way of ways) {
		const points = way.points;
		if (points.length === 1) keep(distanceM(point, points[0]));
		for (let i = 1; i < points.length; i++) {
			const a = points[i - 1];
			const b = points[i];
			// Planar near the segment: fine at the scale of a day's way.
			const k = Math.cos((a.lat * Math.PI) / 180);
			const dx = (b.lon - a.lon) * k;
			const dy = b.lat - a.lat;
			const length = dx * dx + dy * dy;
			const t = length
				? Math.max(
						0,
						Math.min(1, ((point.lon - a.lon) * k * dx + (point.lat - a.lat) * dy) / length)
					)
				: 0;
			keep(
				distanceM(point, { lat: a.lat + t * (b.lat - a.lat), lon: a.lon + t * (b.lon - a.lon) })
			);
		}
	}
	return best;
}

/** The key of a GPS track (D-329) among the lanes and the ways of the day. */
export const trackKey = (track: { device_id: string }) => `track|${track.device_id}`;

/** The colors of the tracks of the day: after those of its cameras. */
export function trackColors(day: Day): Map<string, string> {
	return new Map(
		(day.tracks ?? []).map((track, i) => [trackKey(track), cameraColor(day.cameras.length + i)])
	);
}

/** The lanes of the tracks of the day: where each covers it. */
export function trackLanes(
	day: Day,
	colors: Map<string, string>,
	title: (track: DayTrack) => string = (t) => t.name
): Lane[] {
	return (day.tracks ?? []).map((track) => ({
		key: trackKey(track),
		label: track.name,
		color: colors.get(trackKey(track)) ?? cameraColor(0),
		track: true,
		countTitle: title(track),
		strokes: [],
		runs: track.runs.map(([from, to]) => ({ from: timeMs(from), to: timeMs(to) }))
	}));
}

/** A time just before or after a run still takes its end (as the core has it, `tracks.EDGE`). */
const TRACK_EDGE_MS = 60_000;

/** What a track has for the photos of a camera that already have a location: how many it
 * puts elsewhere (`over`) and how many it has where they are; and how many photos of the camera,
 * with a location or not, were taken while it was not recording (`outside`). */
export function onTrack(
	day: Day,
	track: DayTrack,
	camera: string
): { over: number; there: number; outside: number } {
	const spans = track.runs.map(([from, to]) => [
		timeMs(from) - TRACK_EDGE_MS,
		timeMs(to) + TRACK_EDGE_MS
	]);
	const by = new Map((day.over ?? []).map((s) => [s.asset_id, s.track_id]));
	const found = { over: 0, there: 0, outside: 0 };
	for (const p of day.photos) {
		if (p.camera !== camera || p.partner !== null || p.overlap) continue;
		const t = timeMs(p.time);
		if (by.get(p.asset_id) === track.device_id) found.over++;
		else if (!spans.some(([from, to]) => t >= from && t <= to)) found.outside++;
		// Of two tracks, the one nearer in time: this one leaves the photo to it.
		else if (located(p) && !by.has(p.asset_id)) found.there++;
	}
	return found;
}

/** When a track was recording on the day itself, by its time. */
export function recorded(day: Day, track: DayTrack): { from: number; to: number }[] {
	const dayFrom = timeMs(`${day.day}T00:00:00`);
	const dayTo = dayFrom + 86_400_000;
	return track.runs
		.map(([from, to]) => ({
			from: Math.max(timeMs(from), dayFrom),
			to: Math.min(timeMs(to), dayTo)
		}))
		.filter((run) => run.from <= run.to && run.from < dayTo);
}

/** The lines of the tracks of the day, broken where a track breaks off; pale outside the day. */
export function trackWays(day: Day): { key: string; points: WayPoint[] }[] {
	const dayFrom = timeMs(`${day.day}T00:00:00`);
	const dayTo = dayFrom + 86_400_000;
	return (day.tracks ?? []).flatMap((track) => {
		const runs: WayPoint[][] = [];
		// Where it breaks off, the core says (`runs`).
		const starts = track.runs.map(([from]) => timeMs(from));
		let next = 0;
		for (const point of track.points) {
			const t = timeMs(point.time);
			if (!runs.length || t >= starts[next]) runs.push([]);
			while (t >= starts[next]) next++;
			runs[runs.length - 1].push({
				lat: point.latitude,
				lon: point.longitude,
				overlap: t < dayFrom || t >= dayTo || undefined
			});
		}
		return runs.map((points, i) => ({ key: `${trackKey(track)}|${i}`, points }));
	});
}

/** What the map of the day opens on: the located photos, the points offered and the tracks of
 * the day; the hours of the days around count only when the day itself has nothing. */
export function viewPoints(day: Day): LatLon[] {
	const dayFrom = timeMs(`${day.day}T00:00:00`);
	const dayTo = dayFrom + 86_400_000;
	const photos = day.photos.filter(located);
	const points = (day.tracks ?? []).flatMap((track) => track.points);
	const inDay = points.filter((p) => {
		const t = timeMs(p.time);
		return t >= dayFrom && t < dayTo;
	});
	const own = [
		...photos.filter((p) => !p.overlap).map((p) => ({ lat: p.latitude!, lon: p.longitude! })),
		...day.suggestions.map((s) => ({ lat: s.latitude, lon: s.longitude })),
		...inDay.map((p) => ({ lat: p.latitude, lon: p.longitude }))
	];
	if (own.length) return own;
	return [
		...photos.map((p) => ({ lat: p.latitude!, lon: p.longitude! })),
		...points.map((p) => ({ lat: p.latitude, lon: p.longitude }))
	];
}

/** The track a point offered for a photo lies on (D-329), if any. */
export function trackOf(day: Day, s: { track_id?: string | null }): DayTrack | null {
	return s.track_id ? ((day.tracks ?? []).find((t) => t.device_id === s.track_id) ?? null) : null;
}

/** The time of day (HH:MM:SS) of a photo by the clock of its camera with a shift. */
export function timeWithShift(clock: string, shift: number): string {
	const at = new Date(`${clock.slice(0, 19)}Z`).getTime() + shift * 1000;
	return new Date(at).toISOString().slice(11, 19);
}

/** The shift that gives the photo this time of day (HH:MM or HH:MM:SS): the one nearest the
 * shift it has (a time past midnight is the next day, not 23 hours back); null if unreadable. */
export function shiftByTime(clock: string, shift: number, time: string): number | null {
	const parts = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(time.trim());
	if (!parts) return null;
	const [, h, mi, s] = parts;
	const wanted = Number(h) * 3600 + Number(mi) * 60 + Number(s ?? 0);
	const [nh, nm, ns] = timeWithShift(clock, shift).split(':').map(Number);
	let delta = wanted - (nh * 3600 + nm * 60 + ns);
	if (delta > 43_200) delta -= 86_400;
	if (delta < -43_200) delta += 86_400;
	return shift + delta;
}

/** The day with a shift tried on a camera, at once, before the server answers (D-332): its
 * photos (from the clock time `from` on, when the shift starts at a photo) move by the change of
 * their shift; the points offered come with the day again. A day that has it already stays. */
export function withTrial(day: Day, trial: TriedShift | null): Day {
	if (!trial) return day;
	const key = cameraKey(trial);
	const moves = (p: DayPhoto) =>
		cameraKey(p) === key && p.shift_s !== trial.shift_s && (!trial.from || p.clock >= trial.from);
	if (!day.photos.some(moves)) return day;
	const shifted = (p: DayPhoto): DayPhoto => {
		if (!moves(p)) return p;
		const at = timeMs(p.time) + (trial.shift_s - p.shift_s) * 1000;
		return { ...p, time: new Date(at).toISOString().slice(0, 19), shift_s: trial.shift_s };
	};
	return {
		...day,
		photos: day.photos
			.map(shifted)
			.sort((a, b) => timeMs(a.time) - timeMs(b.time) || a.asset_id.localeCompare(b.asset_id))
	};
}
