// SPDX-License-Identifier: AGPL-3.0-or-later
// The core as the browser sees it, for the end-to-end tests: a small library kept in memory and
// the requests the gallery makes answered from it. The tests run the built app alone, without a
// core, a database or Immich.
import type { Page, Route } from '@playwright/test';

export interface FakePhoto {
	id: string;
	local_taken_at: string;
	type: 'IMAGE' | 'VIDEO';
	people: boolean;
	camera: string;
	width: number;
	height: number;
	live?: boolean;
	spherical?: boolean;
	/** In an Immich stack. */
	stacked?: boolean;
	/** The Immich stack it is in, and whether it is the stack's primary photo (D-312). */
	stack?: string;
	primary?: boolean;
	/** Its location, when it has one. */
	location?: { lat: number; lon: number };
	/** Other fields of the gallery item, such as the hints. */
	fields?: Record<string, unknown>;
}

/** A case of the checks, with its photos. */
export interface FakeCase {
	id: string;
	ok: boolean;
	photos: { side: number; item: { id: string } }[];
	[field: string]: unknown;
}

const CAMERAS = ['Canon|EOS R6', 'Apple|iPhone 15'];

/** Three months of photos, one a day at noon, newest first: every third one with people, every
 * tenth a video and as many Live Photos and panoramas, every fifteenth a 360° photo, the cameras
 * taking turns; every eighth with the one after it in an Immich stack, the first its primary. */
export function library(): FakePhoto[] {
	const photos: FakePhoto[] = [];
	for (const [month, days] of [
		['2024-08', 31],
		['2024-07', 31],
		['2024-06', 30]
	] as const) {
		for (let day = days; day >= 1; day--) {
			const n = photos.length;
			photos.push({
				id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
				local_taken_at: `${month}-${String(day).padStart(2, '0')}T12:00:00`,
				type: n % 10 === 9 ? 'VIDEO' : 'IMAGE',
				people: n % 3 === 0,
				camera: CAMERAS[n % 2],
				width: n % 10 === 6 ? 6000 : n % 15 === 7 ? 6000 : n % 4 === 0 ? 3000 : 4000,
				height: n % 10 === 6 ? 2000 : n % 15 === 7 ? 3000 : n % 4 === 0 ? 4000 : 3000,
				live: n % 10 === 4,
				spherical: n % 15 === 7,
				stacked: n % 8 === 5 || n % 8 === 6,
				stack: n % 8 === 5 ? `s${n}` : n % 8 === 6 ? `s${n - 1}` : undefined,
				primary: n % 8 === 5
			});
		}
	}
	return photos;
}

const SETTINGS = {
	gallery_tooltip: true,
	video_sound: false,
	groups_similarity: 0.47,
	groups_core_neighbors: 3,
	groups_mutual: true,
	trash_auto: true,
	trash_auto_marks: 3,
	trash_auto_similarity: 0.5,
	details_confirmed_from: 100,
	details_masked_from: 80,
	masks_enabled: true,
	masks_groups: ['person', 'animal'],
	details_first: true,
	details_candidates_auto: 20,
	details_candidates_manual: 5,
	street_shown: false,
	nearby_shown: false,
	nearby_radius_m: 250,
	nearby_batch: 25,
	ui_mode: 'work',
	ui_mode_chosen: true,
	filter_folded_work: false,
	filter_folded_view: true,
	filter_sections: ['todo', 'hints', 'content'],
	filter_sets: [],
	gallery_tile_size: 3,
	gallery_tile_shape: 'square',
	gallery_tile_fit: 'cover',
	check_repeats: 3
};

/** The photos the filter of the address keeps: the type, the cameras, people, the stacks, 360°
 * and Live Photos,
 * orientation; with `stacks=one` a stack only by its primary, or the first other photo kept. */
function filtered(photos: FakePhoto[], params: URLSearchParams): FakePhoto[] {
	const kept = matching(photos, params);
	if (params.get('stacks') !== 'one') return kept;
	const shown = new Map<string, FakePhoto>();
	for (const p of kept)
		if (p.stack && (!shown.has(p.stack) || (p.primary && !shown.get(p.stack)!.primary)))
			shown.set(p.stack, p);
	return kept.filter((p) => !p.stack || shown.get(p.stack) === p);
}

function matching(photos: FakePhoto[], params: URLSearchParams): FakePhoto[] {
	const type = params.get('type');
	const cameras = params.getAll('camera');
	const people = params.get('people');
	const stacked = params.get('stacked');
	const spherical = params.get('spherical');
	const live = params.get('live');
	const orientations = params.getAll('orientation');
	return photos.filter(
		(p) =>
			(!type || type === 'all' || p.type === type.toUpperCase()) &&
			(!cameras.length || cameras.includes(p.camera)) &&
			(people !== 'only' || p.people) &&
			(people !== 'without' || !p.people) &&
			(stacked !== 'only' || p.stacked) &&
			(stacked !== 'without' || !p.stacked) &&
			(spherical !== 'only' || p.spherical) &&
			(spherical !== 'without' || !p.spherical) &&
			(live !== 'only' || p.live) &&
			(live !== 'without' || !p.live) &&
			(!orientations.length ||
				orientations.includes(p.width >= p.height ? 'landscape' : 'portrait'))
	);
}

function item(p: FakePhoto, photos: FakePhoto[] = [], params?: URLSearchParams) {
	const [make, model] = p.camera.split('|');
	const counted = params?.get('stacks') === 'one' && p.stack;
	return {
		id: p.id,
		local_taken_at: p.local_taken_at,
		type: p.type,
		file_name: `${p.id.slice(-4)}.jpg`,
		has_location: Boolean(p.location),
		geoclip_confident: false,
		similar_confident: false,
		details_confirmed: false,
		nearby: null,
		width: p.width,
		height: p.height,
		duration_s: p.type === 'VIDEO' ? 42 : null,
		live: p.live ?? false,
		spherical: p.spherical ?? false,
		camera_make: make,
		camera_model: model,
		version: null,
		stacked: Boolean(p.stack),
		stack_count: counted
			? matching(photos, params!).filter((other) => other.stack === p.stack).length
			: null,
		...p.fields
	};
}

// A grey square: what a tile shows.
/** The photo as its card asks for it: the item and what the card adds, all empty. */
export function detail(p: FakePhoto, photos: FakePhoto[]) {
	const frames = p.stack ? photos.filter((other) => other.stack === p.stack) : [];
	return {
		...item(p),
		taken_at: null,
		time_zone: null,
		lens_model: null,
		latitude: p.location?.lat ?? null,
		longitude: p.location?.lon ?? null,
		city: null,
		state: null,
		country: null,
		review_status: 'new',
		albums: [],
		location_history: [],
		can_undo: false,
		previous_id: null,
		next_id: null,
		stack: frames
			.sort((a, b) => Number(b.primary ?? false) - Number(a.primary ?? false))
			.map((frame) => ({
				id: frame.id,
				file_name: `${frame.id.slice(-4)}.jpg`,
				version: null,
				has_location: Boolean(frame.location),
				primary: frame.primary ?? false
			}))
	};
}

// A grey picture of the size of an Immich thumbnail (480 × 240, 2:1 as a 360 degree one), a
// raster: a sphere is drawn from one (not SVG), and the gallery lays out real sizes.
const PIXEL = Buffer.from(
	'iVBORw0KGgoAAAANSUhEUgAAAeAAAADwCAIAAABXFyDtAAAClklEQVR42u3UMQ0AAAzDsMIv7NKYJhtCjqQAnBQJAAwaAIMGMGgADBrAoAEwaAAMGsCgATBoAIMGwKABMGgAgwbAoAEMGgCDBjBoAAwaAIMGMGgADBrAoAEwaAAMGsCgATBoAIMGwKABDBoAgwbAoAEMGgCDBjBoAAwaAIMGMGgADBrAoAEwaACDBsCgATBoAIMGwKABDBoAgwbAoAEMGgCDBjBoAAwaAIMGMGgADBrAoAEwaACDBsCgATBoAIMGwKABDBoAgwbAoAEMGgCDBjBoAAwawKABMGgADBrAoAEwaACDBsCgATBoAIMGwKABDBoAgwYwaAAMGgCDBjBoAAwawKABMGgADBrAoAEwaACDBsCgATBoAIMGwKABDBoAgwYwaAAMGgCDBjBoAAwawKABMGgADBrAoAEwaACDBsCgAQwaAIMGwKABDBoAgwYwaAAMGgCDBjBoAAwawKABMGgAgwbAoAEwaACDBsCgAQwaAIMGwKABDBoAgwYwaAAMGgCDBjBoAAwawKABMGgAgwbAoAEwaACDBsCgAQwaAIMGwKABDBoAgwYwaAAMGsCgATBoAAwawKABMGgAgwbAoAEwaACDBsCgAQwaAIMGMGgADBoAgwYwaAAMGsCgATBoAAwawKABMGgAgwbAoAEwaACDBsCgAQwaAIMGMGgADBoAgwYwaAAMGsCgATBoAAwawKABMGgAgwbAoAEMGgCDBsCgAQwaAIMGMGgADBoAgwYwaAAMGsCgATBoAIMGwKABMGgAgwbAoAEMGgCDBsCgAQwaAIMGMGgADBoAgwYwaAAMGsCgATBoAIMGwKABMGgAgwbAoAEMGgCDBsCgAQwaAIMGMGgADBrAoAEwaAAMGsCgATBogP8GTPVaBBVcSa0AAAAASUVORK5CYII=',
	'base64'
);

/** The state of a healthy server (`/api/health`); a test changes what it needs. */
export function healthy() {
	return {
		status: 'ok',
		version: '0.18.0',
		database: {
			ok: true,
			server_version: '17.6',
			pgvector_version: '0.8.1',
			error: null,
			shared_memory_errors: 0,
			shared_memory_last_at: null
		},
		immich: { configured: true, reachable: true, version: '2.6.0', supported: true }
	};
}

/** Answers the requests of the app to the core from the library; what it does not know is 404. */
export async function fakeCore(
	page: Page,
	photos: FakePhoto[] = library(),
	{
		stacksReadable = true,
		health = healthy(),
		mode = 'work',
		street,
		nearby,
		days,
		tracks,
		checks
	}: {
		stacksReadable?: boolean;
		health?: object;
		mode?: 'work' | 'view';
		/** Street-level images near every point (Mapillary), and the worker's comparison. */
		street?: { images: object[]; comparison: object };
		/** The account's own photos near the point (D-318): as found, and once compared. */
		nearby?: { found: object; compared: object };
		/** Places to check (D-361): the cases, and what was sent. */
		checks?: { cases: FakeCase[]; sent: { path: string; body: object }[] };
		/** The Day on the map (D-319): by date; the latest one with a photo without a location. */
		days?: {
			latest: string | null;
			by: Record<string, object>;
			/** The shifts set (POST /api/clocks), as sent; the days asked for with shifts tried. */
			set?: object[];
			tried?: string[][];
			// The starts of the shifts tried from a photo on.
			triedFrom?: string[];
			/** The cameras hidden of each day asked for. */
			hidden?: string[][];
			/** The time written in Immich with the shift (D-322, 3b): the writes and undos sent. */
			timeWrites?: { writes: object[]; undos: object[] };
			/** The suggestions of a photo, as the card asks for them. */
			suggestions?: Record<string, object[]>;
			/** The locations written one photo at a time, as sent (with the photo's id). */
			located?: object[];
			/** Clearing locations (D-356): the counts, the answers, and what was asked for. */
			clear?: {
				preview: { located: number; steward: number };
				result: object;
				latest: { batch_id: string; at: string; photos: number } | null;
				asked: object[];
				undone: string[];
			};
			/** The shift of a clock found by a track (D-329), for any camera. */
			fit?: object | null;
			/** The cameras set to go along the way of another camera, or not (D-336), as sent. */
			along?: object[];
			/** Who was together (D-337): the changes sent; the day served follows them. */
			grouped?: { action: string; members: object[] }[];
		};
		/** The GPS tracks (D-329): as listed, what a file loaded gives, and the changes sent. */
		tracks?: {
			devices: object[];
			cameras: object[];
			loaded: object[];
			calls: { method: string; path: string; body?: unknown; query?: string }[];
			/** The days of each device. */
			days?: Record<string, object[]>;
		};
	} = {}
) {
	const settings: Record<string, unknown> = {
		...SETTINGS,
		ui_mode: mode,
		street_shown: Boolean(street),
		nearby_shown: Boolean(nearby)
	};
	// Compared once the card asked for it.
	let nearbyCompared = false;
	const json = (route: Route, body: unknown, status = 200) =>
		route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });

	await page.route('**/api/**', async (route) => {
		const url = new URL(route.request().url());
		const path = url.pathname;
		const method = route.request().method();
		const params = url.searchParams;

		if (path === '/api/auth/me')
			return json(route, { id: 'u1', name: 'Test', email: 't@example.org' });
		if (path === '/api/health') return json(route, health);
		if (street && path === '/api/street/sources')
			return json(route, [{ id: 'mapillary', enabled: true }]);
		if (street && path === '/api/street/near')
			return json(route, {
				images: street.images,
				sources: [{ id: 'mapillary', status: 'ok', count: street.images.length }]
			});
		if (street && path.startsWith('/api/street/image/'))
			return route.fulfill({ contentType: 'image/png', body: PIXEL });
		if (street && path.startsWith('/api/street/compare/')) return json(route, street.comparison);
		if (nearby && path.startsWith('/api/nearby/')) {
			if (method === 'POST') nearbyCompared = true;
			return json(route, nearbyCompared ? nearby.compared : nearby.found);
		}
		if (checks && path.startsWith('/api/checks/places')) {
			const body = route.request().postDataJSON() as { ids: string[]; to: string[]; ok: boolean };
			if (method !== 'GET') checks.sent.push({ path, body });
			if (path.endsWith('/ok')) {
				for (const c of checks.cases)
					if (c.photos.some((p) => body.ids.includes(p.item.id))) c.ok = body.ok;
				return route.fulfill({ status: 204 });
			}
			if (path.endsWith('/move')) {
				checks.cases = checks.cases.filter(
					(c) => !c.photos.some((p) => body.ids.includes(p.item.id))
				);
				return json(route, { batch_id: 'batch-1', written: body.ids.length, skipped_located: 0 });
			}
			const id = path.split('/')[4];
			if (!id) return json(route, checks.cases);
			const found = checks.cases.find((c) => c.id === id);
			return found ? json(route, found) : json(route, { code: 'check_not_found' }, 404);
		}
		if (days && path === '/api/day') return json(route, { day: days.latest });
		if (days && method === 'PUT' && /^\/api\/day\/\d{4}-\d{2}-\d{2}\/ways$/.test(path)) {
			days.along?.push(JSON.parse(route.request().postData() ?? '{}'));
			return route.fulfill({ status: 204 });
		}
		const grouping = path.match(/^\/api\/day\/(\d{4}-\d{2}-\d{2})\/groups$/);
		if (days && method === 'PUT' && grouping) {
			const sent = route.request().postDataJSON() as { action: string; members: Member[] };
			days.grouped?.push(sent);
			const of = days.by[grouping[1]] as { groups?: Member[][] } | undefined;
			if (of) of.groups = regroup(of.groups ?? [], sent.action, sent.members);
			return route.fulfill({ status: 204 });
		}
		if (days && /^\/api\/day\/\d{4}-\d{2}-\d{2}\/fit$/.test(path))
			return json(route, { fit: days.fit ?? null });
		if (tracks && path === '/api/tracks')
			return json(route, { devices: tracks.devices, cameras: tracks.cameras });
		const trackDays = path.match(/^\/api\/tracks\/devices\/([^/]+)\/days$/);
		if (tracks && trackDays) return json(route, { days: tracks.days?.[trackDays[1]] ?? [] });
		if (tracks && path.startsWith('/api/tracks/')) {
			const sent = route.request().postDataBuffer();
			tracks.calls.push({
				method,
				path,
				query: url.search,
				body:
					path === '/api/tracks/files'
						? sent?.toString()
						: sent
							? JSON.parse(sent.toString())
							: undefined
			});
			if (path === '/api/tracks/files') return json(route, { files: tracks.loaded });
			if (method === 'DELETE') return route.fulfill({ status: 204 });
			if (path.endsWith('/move')) return json(route, { device_id: 'd-new' });
			if (path.endsWith('/shift')) return json(route, { added: 1200 });
			return route.fulfill({ status: 204 });
		}
		// The calendar: the days known, each with its photos of the day itself.
		const monthPath = path.match(/^\/api\/day\/month\/(\d{4}-\d{2})$/);
		if (days && monthPath) {
			const found = Object.entries(days.by)
				.filter(([date]) => date.startsWith(monthPath[1]))
				.sort(([a], [b]) => a.localeCompare(b))
				.map(([date, found]) => {
					const own = (
						found as { photos: { overlap: boolean; latitude: number | null }[] }
					).photos.filter((p) => !p.overlap);
					return {
						day: date,
						photos: own.length,
						unlocated: own.filter((p) => p.latitude === null).length
					};
				});
			return json(route, { days: found });
		}
		const dayPath = path.match(/^\/api\/day\/(\d{4}-\d{2}-\d{2})$/);
		if (days && dayPath) {
			const found = days.by[dayPath[1]];
			if (params.getAll('trying').length) days.tried?.push(params.getAll('trying'));
			if (params.get('trying_from')) days.triedFrom?.push(params.get('trying_from')!);
			days.hidden?.push(params.getAll('hide'));
			if (!found) return json(route, { code: 'not_found' }, 404);
			// The cameras left out are listed so, without their photos, as the core does.
			const hide = params.getAll('hide');
			const out = (p: { owner_id: string; camera: string }) =>
				hide.includes(`${p.owner_id}|${p.camera}`);
			return json(route, {
				...found,
				photos: found.photos.filter((p: { owner_id: string; camera: string }) => !out(p)),
				cameras: found.cameras.map((c: { owner_id: string; camera: string }) => ({
					...c,
					hidden: hide.includes(`${c.owner_id}|${c.camera}`)
				}))
			});
		}
		const timeWrites = days?.timeWrites;
		if (timeWrites && path.startsWith('/api/time-writes')) {
			const latest = () => {
				const writes = timeWrites.writes.length;
				const undone = timeWrites.undos.length ? 2 : 0;
				if (!writes) return null;
				return {
					batch_id: 'b1',
					written: 2,
					undone,
					working: null,
					progress: null,
					action: undone ? 'undo' : 'write',
					result: undone
						? { total: 2, undone: 2, changed: 0, failed: 0 }
						: { total: 2, written: 2, changed: 0, failed: 0 },
					error: null,
					at: '2026-12-11T10:00:00Z'
				};
			};
			if (path === '/api/time-writes/preview')
				return json(route, {
					count: 2,
					days: [{ day: '2024-05-14', count: 2 }],
					samples: [
						{
							asset_id: 'a1',
							file_name: 'IMG_0051.JPG',
							now: '2024-05-14T11:30:00',
							then: '2024-05-14T10:23:00'
						}
					],
					skipped: { videos: 1 }
				});
			if (path === '/api/time-writes/latest') return json(route, latest());
			if (path === '/api/time-writes/undo') {
				timeWrites.undos.push(route.request().postDataJSON());
				return json(route, { batch_id: 'b1', queued: 2 });
			}
			timeWrites.writes.push(route.request().postDataJSON());
			return json(route, { batch_id: 'b1', queued: 2 });
		}
		if (days && path === '/api/clocks' && method === 'POST') {
			days.set?.push(route.request().postDataJSON());
			return json(route, []);
		}
		if (path === '/api/settings' && method === 'GET') return json(route, settings);
		if (path === '/api/settings' && method === 'PUT') {
			Object.assign(settings, route.request().postDataJSON());
			return json(route, settings);
		}
		// Downloading (D-311): a ZIP of several photos through a ticket. The browser saves the files
		// itself, past these routes: the tests look at the address it saves from.
		if (path === '/api/downloads/allowed')
			return json(route, { allowed: true, permission: 'asset.download' });
		if (path === '/api/downloads' && method === 'POST') {
			const { ids } = route.request().postDataJSON() as { ids: string[] };
			return json(route, { url: `/api/downloads/ticket-${ids.length}` });
		}
		if (path === '/api/locked') {
			return json(route, {
				connected: false,
				connected_at: null,
				open: false,
				idle_minutes: 10,
				blocked_until: null
			});
		}
		if (path === '/api/assets/filter-options') {
			return json(route, {
				cameras: CAMERAS.map((value) => {
					const [make, model] = value.split('|');
					return { value, make, model, count: photos.filter((p) => p.camera === value).length };
				}),
				albums: [],
				years: [{ year: 2024, count: photos.length }],
				failed_modules: [],
				nearby_minutes: 15,
				stacks_readable: stacksReadable
			});
		}
		if (path === '/api/assets/months') {
			// The photos of each day of each month, as the core counts them (D-176).
			const months = new Map<string, Map<string, number>>();
			for (const p of filtered(photos, params)) {
				const month = p.local_taken_at.slice(0, 7);
				const days = months.get(month) ?? new Map<string, number>();
				const day = p.local_taken_at.slice(0, 10);
				days.set(day, (days.get(day) ?? 0) + 1);
				months.set(month, days);
			}
			const buckets = [...months].map(([month, days]) => ({
				month,
				count: [...days.values()].reduce((sum, n) => sum + n, 0),
				days: [...days.values()]
			}));
			if (params.get('order') === 'oldest') buckets.reverse();
			return json(route, buckets);
		}
		if (path === '/api/assets/counts') {
			const all = filtered(photos, params).length;
			return json(route, { todo: all, with: 0, skipped: 0, not_applicable: 0 });
		}
		if (path === '/api/assets' && params.get('month')) {
			const month = params.get('month');
			const items = filtered(photos, params)
				.filter((p) => p.local_taken_at.startsWith(month!))
				.map((p) => item(p, photos, params));
			if (params.get('order') === 'oldest') items.reverse();
			return json(route, items);
		}
		const suggested = path.match(/^\/api\/assets\/([^/]+)\/suggestions$/);
		if (days?.suggestions && suggested) return json(route, days.suggestions[suggested[1]] ?? []);
		const thumbnail = path.match(/^\/api\/assets\/([^/]+)\/thumbnail$/);
		if (thumbnail) return route.fulfill({ contentType: 'image/png', body: PIXEL });
		if (/^\/api\/assets\/[^/]+\/mask\.png$/.test(path))
			return route.fulfill({ contentType: 'image/png', body: PIXEL });
		// A location of one photo, from the Day: kept as sent.
		const locating = path.match(/^\/api\/assets\/([^/]+)\/location$/);
		if (days?.located && locating && method === 'PUT') {
			days.located.push({ id: locating[1], ...route.request().postDataJSON() });
			return json(route, { can_undo: true });
		}
		// The word on the date (D-320): kept on the photo as sent.
		const dated = path.match(/^\/api\/assets\/([^/]+)\/date-mark$/);
		if (dated && method === 'PUT') {
			const p = photos.find((photo) => photo.id === dated[1]);
			if (!p) return json(route, { code: 'not_found' }, 404);
			const { mark, fixed_at } = route.request().postDataJSON() as {
				mark: string | null;
				fixed_at?: string | null;
			};
			const shown = detail(p, photos);
			// The date set right (D-335): the photo's time now, the clock it had kept.
			return json(
				route,
				fixed_at
					? {
							...shown,
							date_mark: mark,
							local_taken_at: fixed_at,
							date_fixed_from: shown.local_taken_at,
							date_fixed_writable: ['exact', 'hour', 'day'].includes(mark ?? '')
						}
					: { ...shown, date_mark: mark }
			);
		}
		// The date set right written in Immich (D-335): queued.
		if (/^\/api\/assets\/[^/]+\/date-fixed\/write$/.test(path) && method === 'POST')
			return json(route, { batch_id: 'b-date' });
		// How exact the place is (D-321): kept on the photo as sent.
		const placed = path.match(/^\/api\/assets\/([^/]+)\/place-mark$/);
		if (placed && method === 'PUT') {
			const p = photos.find((photo) => photo.id === placed[1]);
			if (!p) return json(route, { code: 'not_found' }, 404);
			const { mark } = route.request().postDataJSON() as { mark: string | null };
			p.fields = { ...p.fields, place_mark: mark };
			return json(route, detail(p, photos));
		}
		const asset = path.match(/^\/api\/assets\/([^/]+)$/);
		if (asset) {
			const p = photos.find((photo) => photo.id === asset[1]);
			return p ? json(route, detail(p, photos)) : json(route, { code: 'not_found' }, 404);
		}
		// A place for several photos, kept off those that have one unless overwriting.
		const clear = days?.clear;
		if (clear && path.startsWith('/api/selection/location/clear')) {
			if (path.endsWith('/preview')) return json(route, clear.preview);
			if (path.endsWith('/latest')) return json(route, clear.latest);
			const sent = route.request().postDataJSON();
			if (path.endsWith('/undo')) {
				clear.undone.push(sent.batch_id);
				clear.latest = null;
				return json(route, { undone: 1, changed: 0, failed: 0 });
			}
			clear.asked.push(sent);
			clear.latest = { batch_id: 'k1', at: '2024-06-01T10:00:00Z', photos: 1 };
			return json(route, { batch_id: 'k1', ...clear.result });
		}
		if (path === '/api/selection/location' && method === 'POST') {
			const body = route.request().postDataJSON() as {
				ids: string[];
				latitude: number;
				longitude: number;
				overwrite: boolean;
			};
			let written = 0;
			let skipped = 0;
			for (const p of photos.filter((photo) => body.ids.includes(photo.id))) {
				if (p.location && !body.overwrite) skipped++;
				else {
					p.location = { lat: body.latitude, lon: body.longitude };
					written++;
				}
			}
			return json(route, { batch_id: 'b1', written, skipped_located: skipped });
		}
		return json(route, { code: 'not_found' }, 404);
	});
}

/** A camera or a track of a day, in a group (D-337). */
type Member = { owner_id?: string | null; camera?: string | null; device_id?: string | null };

const memberKey = (m: Member) => m.device_id ?? `${m.owner_id}|${m.camera}`;

/** The groups of a day after a change, as the core makes them: joined, the members with the
 * groups they are in; left, each of them on its own. */
function regroup(groups: Member[][], action: string, members: Member[]): Member[][] {
	const keys = new Set(members.map(memberKey));
	if (action === 'leave')
		return groups.map((g) => g.filter((m) => !keys.has(memberKey(m)))).filter((g) => g.length > 1);
	const touched = groups.filter((g) => g.some((m) => keys.has(memberKey(m))));
	const whole = new Map(members.map((m) => [memberKey(m), m]));
	for (const g of touched) for (const m of g) whole.set(memberKey(m), m);
	return [...groups.filter((g) => !touched.includes(g)), [...whole.values()]];
}
