<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The Day on the map (D-319, `_dev/34-day-on-map.md` 3): the photos of every camera of a day on
     one time. The located ones lay the ways of the cameras on the map; a photo without a location
     gets a point on the way by its time, set by hand ("Set here"), never by itself. Below, the
     time scale: a lane per camera, night and twilight by the sun where the photos were. -->
<script lang="ts">
	import {
		getDay,
		getMapConfig,
		getSuggestions,
		getTrip,
		resetClock,
		setClockPeriod,
		setDayGroup,
		thumbnailUrl,
		type AssetItem,
		type Candidate,
		type Day,
		type DayCamera,
		type DayPhoto,
		type DaySuggestion,
		type LocationVia,
		type PlaceMark,
		type MapConfig,
		type ModuleSuggestions,
		type NeighborEvidence,
		type TriedShift
	} from '#lib/api.js';
	import { formatCoordinates, parseCoordinates, type LatLon } from '#lib/coords.js';
	import ClockPanel from '#lib/day/ClockPanel.svelte';
	import DayCalendar from '#lib/day/DayCalendar.svelte';
	import DayClear from '#lib/day/DayClear.svelte';
	import DayLinks from '#lib/day/DayLinks.svelte';
	import { laneGroups, members, sharedWays } from '#lib/day/links.js';
	import DayTimeline from '#lib/day/DayTimeline.svelte';
	import TimeWrite from '#lib/day/TimeWrite.svelte';
	import TrackPlace from '#lib/day/TrackPlace.svelte';
	import DaySuggestions from '#lib/day/DaySuggestions.svelte';
	import TrackFit from '#lib/day/TrackFit.svelte';
	import PhotoTime from '#lib/day/PhotoTime.svelte';
	import {
		displayedModules,
		numberCandidates,
		visibleSuggestions
	} from '#lib/suggestions/format.js';
	import type { Highlight } from '#lib/suggestions/highlight.js';
	import {
		beyondOwnWay,
		cameraColors,
		cameraKey,
		cameraShift,
		carried,
		clockText,
		fixes,
		lanes,
		located,
		markRadiusM,
		placed,
		scopeRange,
		stashPhotos,
		suggest as suggestOn,
		toPlace,
		trackColors,
		trackKey,
		trackLanes,
		trackOf,
		trackWays,
		viewPoints,
		wayDistanceM,
		withHidden,
		withTrial,
		ways as waysOf,
		type Scope
	} from '#lib/day/day.js';
	import { lightSpans, timeMs } from '#lib/day/sun.js';
	import { takeOver } from '#lib/day/handover.js';
	import { errorMessage } from '#lib/errors.js';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { galleryChanged } from '#lib/gallery/selection.svelte.js';
	import PhotoPeek from '#lib/gallery/PhotoPeek.svelte';
	import PlacePrecision from '#lib/gallery/PlacePrecision.svelte';
	import PhotoTile from '#lib/gallery/PhotoTile.svelte';
	import PlaceLookups from '#lib/street/PlaceLookups.svelte';
	import { hintsOf } from '#lib/gallery/tile.js';
	import MapView from '#lib/map/MapView.svelte';
	import {
		pinElement,
		type MapDot,
		type MapRing,
		type MapWay,
		type StreetMark
	} from '#lib/map/markers.js';
	import { resolvedColor } from '#lib/map/modulePalette.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { saves } from '#lib/saves.svelte.js';
	import { formatDelta, formatDistance, formatDuration } from '#lib/suggestions/format.js';
	import { theme } from '#lib/theme.svelte.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Kbd from '#lib/ui/Kbd.svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { tick, untrack } from 'svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';

	const date = $derived(page.params.date ?? '');
	// The cameras left out ("owner id|camera"), in the address: they stay so from day to day.
	const hidden = $derived(page.url.searchParams.getAll('hide'));
	const hiddenKey = $derived(hidden.join('\n'));

	// The day as the server gave it; shown with the cameras hidden or shown since at once.
	let loaded = $state<Day | null>(null);
	// The shift tried on the camera whose clock is being set (not set until applied).
	let trial = $state<TriedShift | null>(null);
	// The photos of each camera when it was last shown, this day: to show it again at once.
	// eslint-disable-next-line svelte/prefer-svelte-reactivity -- kept aside, not shown
	const stash = new Map<string, DayPhoto[]>();
	const hiddenSet = $derived(new Set(hidden));
	// The shift tried shows at once on the photos; the points offered come with the day again.
	const day = $derived(loaded ? withTrial(withHidden(loaded, hiddenSet, stash), trial) : null);
	let error = $state<string | null>(null);
	let mapConfig = $state<MapConfig | null>(null);
	let mapView = $state<MapView>();
	/** The street-level image or nearby photo picked for the chosen photo, and what the map shows of them. */
	let streetActive = $state<string | null>(null);
	let streetMarks = $state<StreetMark[]>([]);
	let chosen = $state<string | null>(null);
	// Places set on the map and not confirmed yet, by photo: written only when confirmed.
	// `via`: put there by a track (D-329), saved so; a draft moved by hand is the user's own.
	const drafts = new SvelteMap<
		string,
		{ point: LatLon; mark: PlaceMark | null; via?: LocationVia }
	>();
	const draftPoints = $derived(new Map([...drafts].map(([id, d]) => [id, d.point])));
	let fitted = $state(false);
	// The camera whose clock is being set (the shift tried on it: `trial`, above the day).
	let tuning = $state<string | null>(null);
	// The shift starts at this photo of the camera (D-322): those before keep theirs.
	let tuneFrom = $state<DayPhoto | null>(null);
	$effect(() => {
		if (!tuning) tuneFrom = null;
	});
	let clockBusy = $state(false);
	let clockError = $state<string | null>(null);
	// Leaving with a shift tried and not set: where to, once the user says what to do with it.
	let leaving = $state<URL | null>(null);
	// Or with places not confirmed.
	let leavingDrafts = $state<URL | null>(null);
	// The list beside the map: every photo of the day, those to place, or those on the map.
	let listing = $state<'all' | 'place' | 'map'>('all');
	// Placed on this page (on any day of it): marked so in the list.
	const placedHere = new SvelteSet<string>();
	let peek = $state<AssetItem | null>(null);
	// Photos checked in the list (Ctrl / Shift + click), to drag onto the map together; the
	// last checked, where a Shift + click range starts.
	const checked = new SvelteSet<string>();
	let checkFrom: string | null = null;
	// Photos another page sent here to look at (the checks): checked from the start, those the
	// camera placed too, since the user chose them there.
	const brought = new SvelteSet<string>();
	// The photos a tile dragged now carries: those checked, if it is one of them.
	let dragging: string[] = [];
	// The photo placed last (put on the map or written), and where: "Same place" puts the
	// chosen one there too, on any day of the page.
	let lastPlaced = $state<{
		id: string;
		name: string;
		point: LatLon;
		mark: PlaceMark | null;
	} | null>(null);

	$effect(() => {
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch((e) => (error = errorMessage(e)));
	});

	const camerasByKey = $derived(new Map((day?.cameras ?? []).map((c) => [cameraKey(c), c])));

	function checkBrought(found: Day) {
		const ids = new Set(takeOver(found.day));
		if (!ids.size) return;
		// A copy is shown as the photo that stands for it.
		const shown = found.photos.filter(
			(p) => p.partner === null && [p.asset_id, ...p.copies].some((id) => ids.has(id))
		);
		for (const p of shown) {
			brought.add(p.asset_id);
			checked.add(p.asset_id);
		}
		chosen = shown[0]?.asset_id ?? null;
	}

	let asked = 0;
	/** The day again, with the shift tried if any; the chosen photo stays chosen. */
	function load() {
		const which = date;
		const token = ++asked;
		getDay(which, false, trial ? [trial] : [], hidden)
			.then((found) => {
				if (token !== asked) return;
				// Places saved a moment ago (here or on the card) and not sent yet: as they will be.
				const waiting = saves.pendingPoints;
				if (waiting.length) setPlaces(found, new Map(waiting.map((w) => [w.assetId, w])));
				stashPhotos(stash, found);
				loaded = found;
				checkBrought(found);
			})
			.catch((e) => {
				if (token === asked) error = errorMessage(e);
			});
	}

	$effect(() => {
		void date;
		loaded = null;
		stash.clear();
		error = null;
		chosen = null;
		checked.clear();
		brought.clear();
		restoreDrafts(date);
		fitted = false;
		tuning = null;
		trial = null;
		// The day itself, not the shift tried, starts it again.
		untrack(load);
	});

	// A place written (or undone) in Immich, from here or from the card: the day again.
	$effect(() => {
		const changed = saves.changed;
		if (!changed || !untrack(() => byId.has(changed.assetId) || changed.assetId === '')) return;
		const timer = setTimeout(load, 300);
		return () => clearTimeout(timer);
	});

	// A shift tried, or cameras hidden or shown: the day again, a moment after the last click.
	let tried = false;
	$effect(() => {
		const shown = [trial, hiddenKey];
		if (!tried) {
			tried = true;
			return;
		}
		void shown;
		const timer = setTimeout(load, 200);
		return () => clearTimeout(timer);
	});

	const tuned = $derived(tuning ? (camerasByKey.get(tuning) ?? null) : null);
	// The photos of the camera tuned on the day itself, by its clock: to write their time.
	const tunedDay = $derived.by(() => {
		if (!day || !tuned) return null;
		const clocks = day.photos
			.filter((p) => cameraKey(p) === cameraKey(tuned) && !p.overlap)
			.map((p) => p.clock)
			.sort();
		if (!clocks.length) return null;
		return {
			camera: tuned.camera,
			valid_from: clocks[0].slice(0, 19),
			valid_to: clockText(timeMs(clocks.at(-1)!) + 1000)
		};
	});
	// And the periods of its shift those photos fall in, as one range.
	const tunedPeriods = $derived.by(() => {
		const mine = tuned?.periods.filter((p) => p.mine) ?? [];
		if (!tuned || !mine.length) return null;
		const froms = mine.map((p) => p.valid_from);
		const tos = mine.map((p) => p.valid_to);
		return {
			camera: tuned.camera,
			valid_from: froms.includes(null) ? null : [...(froms as string[])].sort()[0],
			valid_to: tos.includes(null) ? null : [...(tos as string[])].sort().at(-1)!
		};
	});
	const tunedShift = $derived(
		trial && tuned && cameraKey(trial) === cameraKey(tuned)
			? trial.shift_s
			: tuneFrom
				? tuneFrom.shift_s
				: day && tuned
					? cameraShift(day, tuned)
					: 0
	);

	/** The day with these cameras left out: in the address, the same day. */
	function dayHref(to: string, hide: string[] = hidden) {
		const params = new URLSearchParams(hide.map((key) => ['hide', key]));
		const day = resolve('/day/[date]', { date: to });
		return params.size ? resolve(`/day/[date]?${params}`, { date: to }) : day;
	}

	function toggleHidden(camera: DayCamera, only = false) {
		const key = cameraKey(camera);
		const others = (day?.cameras ?? []).map(cameraKey).filter((k) => k !== key);
		// Alone already: all again. A shift tried on another camera keeps that one shown.
		const alone = others.every((k) => hidden.includes(k)) && !hidden.includes(key);
		if (only && trial && cameraKey(trial) !== key) return;
		const hide = only
			? alone
				? []
				: others
			: hidden.includes(key)
				? hidden.filter((k) => k !== key)
				: [...hidden, key];
		if (tuning === key) tuning = null;
		goto(dayHref(date, hide), { replace: true, reset: false });
	}

	function tune(camera: DayCamera, shift: number | null = null) {
		if (trial && cameraKey(trial) !== cameraKey(camera)) return;
		if (camera.hidden) return;
		if (tuning !== cameraKey(camera)) tuneFrom = null;
		tuning = cameraKey(camera);
		clockError = null;
		if (shift !== null)
			trial = {
				owner_id: camera.owner_id,
				camera: camera.camera,
				shift_s: shift,
				from: tuneFrom?.clock ?? null
			};
	}

	function tryShift(shift: number) {
		if (!tuned) return;
		trial = {
			owner_id: tuned.owner_id,
			camera: tuned.camera,
			shift_s: shift,
			from: tuneFrom?.clock ?? null
		};
	}

	/** The clock of the camera of the chosen photo set from this photo on: a camera set to
	 * another zone, or reset, in the middle of a journey. */
	function tuneFromPhoto() {
		const at = photo;
		const camera = at ? camerasByKey.get(cameraKey(at)) : null;
		if (!at || !camera || camera.hidden) return;
		if (trial && cameraKey(trial) !== cameraKey(camera)) return;
		tuning = cameraKey(camera);
		clockError = null;
		tuneFrom = at;
		if (trial) trial = { ...trial, from: at.clock };
	}

	function tuneWhole() {
		tuneFrom = null;
		if (trial) trial = { ...trial, from: null };
	}

	async function clockAction(action: () => Promise<unknown>) {
		clockBusy = true;
		clockError = null;
		try {
			await action();
			trial = null;
			load();
			return true;
		} catch (e) {
			clockError = errorMessage(e);
			return false;
		} finally {
			clockBusy = false;
		}
	}

	async function apply(scope: Scope) {
		const camera = tuned;
		if (!camera) return false;
		const shift = tunedShift;
		return clockAction(async () => {
			const whole =
				scope === 'trip'
					? await getTrip(date, camera.owner_id, camera.camera)
					: scopeRange(scope, date, shift);
			const range = tuneFrom ? { ...whole, valid_from: tuneFrom.clock } : whole;
			await setClockPeriod({
				camera: camera.camera,
				owner_id: camera.owner_id,
				...range,
				shift_s: shift,
				source: 'manual'
			});
		});
	}

	function carryOver(camera: DayCamera) {
		const carry = camera.carry;
		if (!carry) return;
		tuning = cameraKey(camera);
		clockAction(() =>
			setClockPeriod({
				camera: camera.camera,
				owner_id: camera.owner_id,
				...carried(carry.period, date),
				source: 'carried'
			})
		);
	}

	const cut = $derived(chosen ? (day?.cuts.find((c) => c.after === chosen) ?? null) : null);

	/** The clock was set back before the chosen photo: a new shift from it on, as far as the
	 * journey goes, that much more. */
	function cutHere() {
		const at = photo;
		const step = cut;
		const camera = at ? camerasByKey.get(cameraKey(at)) : null;
		if (!at || !step || !camera) return;
		tuning = cameraKey(camera);
		clockAction(async () => {
			const journey = await getTrip(date, camera.owner_id, camera.camera);
			await setClockPeriod({
				camera: camera.camera,
				owner_id: camera.owner_id,
				valid_from: at.clock,
				valid_to: journey.valid_to,
				shift_s: at.shift_s - Math.round(step.step_s),
				source: 'manual'
			});
		});
	}

	beforeNavigate(({ cancel, to, type }) => {
		if (!to) return;
		if (trial) {
			cancel();
			leaving = to.url;
			return;
		}
		// Cameras shown or hidden keep the page; another day or page leaves the places.
		if (drafts.size && to.url.pathname !== page.url.pathname) {
			cancel();
			// Closing the tab: the browser asks itself (`onbeforeunload`).
			if (type !== 'leave') leavingDrafts = to.url;
		}
	});

	// The drafts outlive a reload of the page: kept for the tab, by day.
	const DRAFTS_KEY = 'steward.day-drafts.';
	let draftsOf = '';

	function restoreDrafts(of: string) {
		draftsOf = of;
		drafts.clear();
		try {
			const kept = JSON.parse(sessionStorage.getItem(DRAFTS_KEY + of) ?? '[]') as [
				string,
				{ point: LatLon; mark: PlaceMark | null; via?: LocationVia }
			][];
			for (const [id, d] of kept) drafts.set(id, d);
		} catch {
			// Unreadable: none.
		}
	}

	$effect(() => {
		const kept = [...drafts];
		const key = DRAFTS_KEY + untrack(() => draftsOf);
		try {
			if (kept.length) sessionStorage.setItem(key, JSON.stringify(kept));
			else sessionStorage.removeItem(key);
		} catch {
			// Storage full or off: the drafts stay on the page only.
		}
	});

	/** The precision of every place not confirmed yet; undefined when they differ. */
	const draftsMark = $derived.by<PlaceMark | null | undefined>(() => {
		const marks = new Set([...drafts.values()].map((d) => d.mark ?? null));
		return marks.size === 1 ? [...marks][0] : undefined;
	});

	function setDraftsMark(mark: PlaceMark | null | undefined) {
		for (const [id, d] of [...drafts]) drafts.set(id, { ...d, mark: mark ?? null });
	}

	function leaveDrafts(how: 'confirm' | 'discard') {
		const to = leavingDrafts;
		if (how === 'confirm') confirmDrafts([...drafts.keys()]);
		drafts.clear();
		leavingDrafts = null;
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- where the app was going
		if (to) goto(to);
	}

	async function leave(how: 'apply' | 'discard') {
		const to = leaving;
		if (how === 'apply' && !(await apply('day'))) return;
		trial = null;
		leaving = null;
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- where the app was going
		if (to) goto(to);
	}

	const colors = $derived(
		day ? new Map([...cameraColors(day), ...trackColors(day)]) : new Map<string, string>()
	);
	// The map takes no CSS variables: the colors as the theme shows them now.
	const mapColors = $derived.by(() => {
		void theme.resolved;
		return new Map([...colors].map(([key, css]) => [key, resolvedColor(css)]));
	});
	const byId = $derived(
		new Map([...(day?.photos ?? []), ...(day?.rough ?? [])].map((p) => [p.asset_id, p]))
	);
	const photo = $derived(chosen ? (byId.get(chosen) ?? null) : null);
	// The points offered for the photos without a location: the core's, or found here again
	// (the same way) once places are put on the map on this page, confirmed or not.
	// A point on a track (D-329) stays as the core found it: it does not hang on other places.
	const offered = $derived.by(() => {
		if (!day) return [];
		if (!drafts.size && !placedHere.size) return day.suggestions;
		const onTrack = day.suggestions.filter(
			(s) => s.track_id && !drafts.has(s.asset_id) && !placedHere.has(s.asset_id)
		);
		const tracked = new Set(onTrack.map((s) => s.asset_id));
		const along = new Map([...laneGroups(day)].map(([key, group]) => [key, group.keys]));
		return [
			...suggestOn(day.photos, drafts, along).filter((s) => !tracked.has(s.asset_id)),
			...onTrack
		];
	});
	const suggestion = $derived(chosen ? (offered.find((s) => s.asset_id === chosen) ?? null) : null);
	const places = $derived(day ? toPlace(day) : []);
	const everyPhoto = $derived((day?.photos ?? []).filter((p) => !p.overlap));
	const onMap = $derived(everyPhoto.filter(located));
	const listed = $derived(listing === 'place' ? places : listing === 'map' ? onMap : everyPhoto);

	/** A partner's camera: whose; null for the account's own. */
	function partnerOf(camera: DayCamera): string | null {
		return (
			camera.partner ?? day?.photos.find((p) => cameraKey(p) === cameraKey(camera))?.partner ?? null
		);
	}

	function cameraLabel(camera: DayCamera): string {
		const name = camera.label || m.device_unknown();
		const partner = partnerOf(camera);
		return partner ? m.day_partner_camera({ camera: name, name: partner }) : name;
	}

	const scale = $derived.by(() => {
		if (!day) return null;
		const from = timeMs(day.start);
		const to = timeMs(day.end);
		const dayFrom = timeMs(`${day.day}T00:00:00`);
		return {
			from,
			to,
			dayFrom,
			dayTo: dayFrom + 86_400_000,
			light: lightSpans(fixes(day), from, to, day.utc_offset_s)
		};
	});

	/** Where the photo is on the map: its place not confirmed yet, or its location. */
	function where(p: DayPhoto): LatLon | null {
		const draft = drafts.get(p.asset_id);
		if (draft) return draft.point;
		return located(p) ? { lat: p.latitude!, lon: p.longitude! } : null;
	}

	const dots = $derived<MapDot[]>(
		(day?.photos ?? []).flatMap((p) => {
			const at = where(p);
			if (!at) return [];
			return [
				{
					id: p.asset_id,
					lat: at.lat,
					lon: at.lon,
					chosen: p.asset_id === chosen,
					color: mapColors.get(cameraKey(p)),
					placed: placed(p),
					draft: drafts.has(p.asset_id),
					faded: p.overlap
				}
			];
		})
	);
	// The way of the linked cameras as one line too (D-337); kept by the browser.
	const SHARED_WAY_KEY = 'steward.day-shared-way';
	let sharedWay = $state(
		typeof localStorage === 'undefined' || localStorage.getItem(SHARED_WAY_KEY) !== 'off'
	);
	$effect(() => {
		try {
			localStorage.setItem(SHARED_WAY_KEY, sharedWay ? 'on' : 'off');
		} catch {
			// Not kept: for the page.
		}
	});
	const sharedColor = $derived.by(() => {
		void theme.resolved;
		return resolvedColor('var(--color-text)');
	});

	const ways = $derived<MapWay[]>(
		day
			? [
					// Under all: the way of the cameras together.
					...(sharedWay ? sharedWays(day, draftPoints) : []).map((way) => ({
						id: way.key,
						color: sharedColor,
						points: way.points,
						shared: true
					})),
					// The tracks first: under the ways of the photos (D-329).
					...trackWays(day).map((way) => ({
						id: way.key,
						color: mapColors.get(way.key.split('|').slice(0, 2).join('|')) ?? '#888888',
						points: way.points,
						track: true
					})),
					...waysOf(day, draftPoints).map((way) => ({
						id: way.key,
						color: mapColors.get(way.key) ?? '#888888',
						points: way.points
					}))
				]
			: []
	);
	// Set on the way, the way elsewhere now: the clocks changed since (D-328); not those moved
	// on the map meanwhile. Set again only when the user says so.
	const moved = $derived(
		(day?.moved ?? []).filter((s) => byId.has(s.asset_id) && !drafts.has(s.asset_id))
	);
	const rings = $derived<MapRing[]>([
		// Where a photo set on the way would go now.
		...moved.map((s) => ({
			id: s.asset_id,
			lat: s.latitude,
			lon: s.longitude,
			color: mapColors.get(cameraKey(byId.get(s.asset_id)!)) ?? '#888888',
			chosen: s.asset_id === chosen
		})),
		...offered.flatMap((s) => {
			const of = byId.get(s.asset_id);
			if (!of || of.partner !== null || located(of) || drafts.has(s.asset_id)) return [];
			return [
				{
					id: s.asset_id,
					lat: s.latitude,
					lon: s.longitude,
					color: mapColors.get(cameraKey(of)) ?? '#888888',
					chosen: s.asset_id === chosen
				}
			];
		})
	]);

	function fit() {
		if (!day || fitted || !mapView) return;
		mapView.fitTo(viewPoints(day));
		fitted = true;
	}

	$effect(() => {
		if (day && mapView) fit();
	});

	/** The pin of the chosen photo of the account's own, to drag: on its place not confirmed
	 * yet, its location, or the point offered for it. */
	const pin = $derived.by<LatLon | null>(() => {
		if (!photo || photo.partner !== null) return null;
		const at = where(photo);
		if (at) return at;
		return suggestion ? { lat: suggestion.latitude, lon: suggestion.longitude } : null;
	});

	/** Chooses a photo; the map keeps its zoom and moves only when the photo is off it. The list
	 * shows it: on every photo if the tab open has it not. */
	function choose(id: string) {
		chosen = id;
		if (!listed.some((p) => p.asset_id === id) && everyPhoto.some((p) => p.asset_id === id))
			listing = 'all';
		const of = byId.get(id);
		const at = pin ?? (of && located(of) ? { lat: of.latitude!, lon: of.longitude! } : null);
		if (at) mapView?.reveal(at);
	}

	// The suggestions of the chosen photo (its own, without a location), as the card has them:
	// the strong ones, numbered as on the map; a key puts the place there (D-325).
	let suggested = $state<{ id: string; modules: ModuleSuggestions[] } | null>(null);
	let suggesting = $state(false);
	let suggestionLit = $state<Highlight | null>(null);
	$effect(() => {
		const id = chosen;
		const of = id ? byId.get(id) : undefined;
		suggestionLit = null;
		if (!id || !of || of.partner !== null || located(of)) {
			suggested = null;
			return;
		}
		if (untrack(() => suggested?.id) === id) return;
		suggested = null;
		suggesting = true;
		getSuggestions(id)
			.then((modules) => {
				if (chosen === id) suggested = { id, modules };
			})
			.catch(() => {
				// The card says why; here the photo is placed without them.
			})
			.finally(() => {
				if (chosen === id) suggesting = false;
			});
	});
	const strong = $derived(
		suggested
			? visibleSuggestions(
					displayedModules(beyondOwnWay(suggested.modules, day?.photos ?? []), []),
					[]
				)
			: []
	);
	const numberedSuggestions = $derived(numberCandidates(strong));
	// On the map: the markers alone, the ways of the day stand for the neighbors in time.
	const mapSuggestions = $derived(strong.map((module) => ({ ...module, track: [] })));

	/** A suggestion as the place of the chosen photo: a draft, confirmed as any other. */
	function placeSuggested(candidate: Candidate) {
		if (chosen) draft(chosen, { lat: candidate.latitude, lon: candidate.longitude });
	}

	function locateSuggested(candidate: Candidate) {
		mapView?.fitTo([
			{ lat: candidate.latitude, lon: candidate.longitude, radius_m: candidate.radius_m }
		]);
	}

	/** A click on the map: on a suggestion of the chosen photo, its place there; else lets go. */
	function mapClick(point: LatLon) {
		const hit = numberedSuggestions.find(
			(i) => i.candidate.latitude === point.lat && i.candidate.longitude === point.lon
		);
		if (hit) placeSuggested(hit.candidate);
		else chosen = null;
	}

	/** The photo a suggestion rests on, large (as a tile of the list). */
	function peekNeighbor(photo: NeighborEvidence) {
		peek = {
			id: photo.asset_id,
			file_name: photo.file_name,
			type: 'IMAGE',
			version: photo.version ?? null,
			width: null,
			height: null,
			local_taken_at: photo.local_taken_at ?? ''
		} as unknown as AssetItem;
	}

	/** Puts the photo there on the map, not confirmed yet; its precision kept, or this one. */
	function putDraft(id: string, point: LatLon, mark?: PlaceMark | null): boolean {
		const of = byId.get(id);
		if (!of || of.partner !== null) return false;
		const kept = mark === undefined ? (drafts.get(id)?.mark ?? null) : mark;
		drafts.set(id, { point, mark: kept });
		lastPlaced = { id, name: of.file_name, point, mark: kept };
		return true;
	}

	function draft(id: string, point: LatLon, mark?: PlaceMark | null) {
		if (putDraft(id, point, mark)) chosen = id;
	}

	/** A tile dropped on the map: its photo there, and the others checked with it. */
	function dropAt(id: string, point: LatLon) {
		const together = dragging.includes(id) ? dragging : [id];
		for (const other of together) if (other !== id) putDraft(other, point);
		draft(id, point);
		if (together.length > 1) checked.clear();
		dragging = [];
	}

	/** Where the photo placed last went, as it is now (its precision may have changed since). */
	const sameAsLast = $derived.by<{ point: LatLon; mark: PlaceMark | null } | null>(() => {
		if (!lastPlaced) return null;
		const pending = drafts.get(lastPlaced.id);
		if (pending) return pending;
		const of = byId.get(lastPlaced.id);
		if (of && located(of)) {
			return { point: { lat: of.latitude!, lon: of.longitude! }, mark: of.place_mark ?? null };
		}
		return { point: lastPlaced.point, mark: lastPlaced.mark };
	});

	/** The chosen photo where the one placed last went ("Same place"): as a draft. */
	function thereToo(): boolean {
		const from = lastPlaced;
		const to = sameAsLast;
		if (!photo || photo.partner !== null || !from || !to || from.id === photo.asset_id)
			return false;
		draft(photo.asset_id, to.point, to.mark);
		// Placed last stays the one it came from: the next photo goes there too.
		lastPlaced = from;
		return true;
	}

	/** May go with others onto the map: of the account's own, its place not the camera's. */
	const movable = (p: DayPhoto) =>
		p.partner === null && (p.place !== 'camera' || brought.has(p.asset_id));
	// Why some tiles of the list take no check: told under it, only for those it has.
	const cameraPlaced = $derived(listed.some((p) => p.partner === null && p.place === 'camera'));
	const partnerPhotos = $derived(listed.some((p) => p.partner !== null));

	/** Ctrl + click (or the check) on a tile: checked, or not; Shift + click: all the photos in
	 * between too, as the list shows them. */
	function check(p: DayPhoto, range: boolean) {
		if (!movable(p)) return;
		const from = range && checkFrom ? listed.findIndex((q) => q.asset_id === checkFrom) : -1;
		const to = listed.findIndex((q) => q.asset_id === p.asset_id);
		if (from >= 0 && to >= 0) {
			const [a, b] = from < to ? [from, to] : [to, from];
			for (const q of listed.slice(a, b + 1)) if (movable(q)) checked.add(q.asset_id);
		} else if (checked.has(p.asset_id)) checked.delete(p.asset_id);
		else checked.add(p.asset_id);
		checkFrom = p.asset_id;
	}

	/** A click on a tile: with Ctrl or Shift, checked; else chosen, or let go when it is
	 * already, and the checks go. */
	function clickTile(p: DayPhoto, event: MouseEvent) {
		event.preventDefault();
		if (event.ctrlKey || event.metaKey || event.shiftKey) {
			check(p, event.shiftKey);
			return;
		}
		checked.clear();
		if (chosen === p.asset_id) chosen = null;
		else choose(p.asset_id);
	}

	/** N / Shift + N: the next (previous) photo to place, by time. */
	function step(by: 1 | -1): boolean {
		const at = photo ? timeMs(photo.time) : by > 0 ? -Infinity : Infinity;
		const next =
			by > 0
				? places.find((p) => p.asset_id !== chosen && timeMs(p.time) >= at)
				: places.findLast((p) => p.asset_id !== chosen && timeMs(p.time) <= at);
		if (!next) return false;
		choose(next.asset_id);
		return true;
	}

	/** Enter: what the first button under the chosen photo does, confirm or set it here. */
	function enter(): boolean {
		if (!photo || photo.partner !== null) return false;
		if (drafts.has(photo.asset_id)) confirmDrafts([photo.asset_id]);
		else if (!located(photo) && suggestion) placeOffered();
		else return false;
		return true;
	}

	// The circle of the chosen photo on the map: how far its place may be off (D-321), or the
	// point offered for it.
	const area = $derived.by(() => {
		if (!photo) return null;
		const color = mapColors.get(cameraKey(photo)) ?? '#888888';
		const pending = drafts.get(photo.asset_id);
		const circle = (at: LatLon, radius_m: number) =>
			radius_m ? { lat: at.lat, lon: at.lon, radius_m, color } : null;
		if (pending) return circle(pending.point, markRadiusM(pending.mark));
		if (located(photo))
			return circle({ lat: photo.latitude!, lon: photo.longitude! }, markRadiusM(photo.place_mark));
		if (suggestion && photo.partner === null) {
			const at = { lat: suggestion.latitude, lon: suggestion.longitude };
			return circle(at, Math.max(suggestion.radius_m, markRadiusM(offeredMark)));
		}
		return null;
	});

	// How exact the place offered for the chosen photo is (D-321): exact for each photo chosen.
	let offeredMark = $state<PlaceMark | null>(null);
	$effect(() => {
		void chosen;
		offeredMark = null;
	});

	/** Saves the places (a few seconds to cancel, then undone in the history) and shows them at
	 * once as they will be once sent. */
	function write(
		places: { id: string; point: LatLon; mark: PlaceMark | null; via?: LocationVia }[]
	) {
		if (!loaded || !places.length) return;
		for (const { id, point, mark, via } of places) {
			const of = byId.get(id);
			if (!of || of.partner !== null) continue;
			saves.schedule(id, of.file_name, point, null, mark, via ?? null);
			placedHere.add(id);
			lastPlaced = { id, name: of.file_name, point, mark };
		}
		setPlaces(loaded, new Map(places.map((p) => [p.id, p])));
		stashPhotos(stash, loaded);
	}

	/** The day with these places set, as they will be once sent. */
	function setPlaces(
		of: Day,
		by: Map<string, { point: LatLon; mark?: PlaceMark | null; via?: LocationVia | null }>
	) {
		const set = (p: DayPhoto): DayPhoto => {
			const at = by.get(p.asset_id);
			return at
				? {
						...p,
						latitude: at.point.lat,
						longitude: at.point.lon,
						place: 'steward',
						place_source: at.via ?? 'manual',
						place_mark: at.mark ?? null
					}
				: p;
		};
		of.photos = of.photos.map(set);
		of.rough = of.rough.map(set);
		of.suggestions = of.suggestions.filter((s) => !by.has(s.asset_id));
		of.moved = of.moved.filter((s) => !by.has(s.asset_id));
		of.over = of.over?.filter((s) => !by.has(s.asset_id));
	}

	// Coordinates typed or pasted for the chosen photo: a place not confirmed yet, there.
	let coordinatesText = $state('');
	let coordinatesInvalid = $state(false);
	$effect(() => {
		void chosen;
		coordinatesText = '';
		coordinatesInvalid = false;
	});

	function applyCoordinates(input: HTMLInputElement) {
		const point = parseCoordinates(coordinatesText);
		coordinatesInvalid = point === null && coordinatesText.trim() !== '';
		if (!point || !photo) return;
		draft(photo.asset_id, point);
		coordinatesText = formatCoordinates(point);
		mapView?.flyTo(point);
		// Enter next confirms it, as for any place not confirmed yet.
		input.blur();
	}

	/** The window to take locations away (D-356), and what it is about: the photos checked, else
	 * the account's own of the day (those of the cameras hidden left out). */
	let clearing = $state<{ ids: string[]; shown: number; checked: boolean } | null>(null);
	const clearable = $derived(
		[...everyPhoto, ...(day?.rough ?? [])].filter((p) => p.partner === null)
	);
	function openClear() {
		const some = clearable.filter((p) => checked.has(p.asset_id));
		const photos = some.length ? some : clearable;
		clearing = {
			ids: photos.flatMap((p) => [p.asset_id, ...p.copies]),
			shown: photos.length,
			checked: some.length > 0
		};
	}
	function clearedSome() {
		for (const id of clearing?.ids ?? []) placedHere.delete(id);
		checked.clear();
		galleryChanged();
		load();
	}

	let reviewingMoved = $state(false);
	/** The window of who was together on the day (D-337). */
	let linking = $state(false);
	/** The lanes of the scale, each on its own way again (D-337). */
	async function unlink(keys: string[]) {
		if (!day) return;
		const all = members(day, cameraLabel);
		try {
			await setDayGroup(
				day.day,
				'leave',
				all.filter((one) => keys.includes(one.key)).map((one) => one.member)
			);
			load();
		} catch (e) {
			error = errorMessage(e);
		}
	}
	const keptMoved = new SvelteSet<string>();
	function reviewMoved() {
		keptMoved.clear();
		for (const s of moved) keptMoved.add(s.asset_id);
		reviewingMoved = true;
	}
	function placeMoved() {
		write(
			moved
				.filter((s) => keptMoved.has(s.asset_id))
				.map((s) => ({
					id: s.asset_id,
					point: { lat: s.latitude, lon: s.longitude },
					mark: byId.get(s.asset_id)?.place_mark ?? null,
					via: s.track_id ? ('day_track' as const) : ('day_way' as const)
				}))
		);
		reviewingMoved = false;
	}

	function confirmDrafts(ids: string[]) {
		write(
			ids.flatMap((id) => {
				const d = drafts.get(id);
				return d ? [{ id, point: d.point, mark: d.mark, via: d.via }] : [];
			})
		);
		for (const id of ids) drafts.delete(id);
	}

	/** The points a track offers the photos of a camera joined to it, not placed yet: those of
	 * each camera of each track (D-332). */
	const byTrack = $derived(
		(day?.suggestions ?? []).flatMap((s) => {
			if (!s.track_id || drafts.has(s.asset_id) || placedHere.has(s.asset_id)) return [];
			const of = byId.get(s.asset_id);
			return of && of.partner === null ? [{ s, track: s.track_id, camera: of.camera }] : [];
		})
	);
	const trackOffers = (trackId: string, camera: string): DaySuggestion[] =>
		byTrack.filter((o) => o.track === trackId && o.camera === camera).map((o) => o.s);

	/** Where a track has the photos of a camera that already have a location (D-356): taken along
	 * only when the user says so. */
	const overTrack = $derived(
		(day?.over ?? []).flatMap((s) => {
			const of = byId.get(s.asset_id);
			return s.track_id && of && of.partner === null && !drafts.has(s.asset_id)
				? [{ s, track: s.track_id, camera: of.camera, recorded: of.place === 'camera' }]
				: [];
		})
	);
	/** The window of placing photos by a track; `time`: opened for the time of the track. */
	let trackPlacing = $state<{ key: string; time: boolean } | null>(null);
	const placingTrack = $derived(
		day?.tracks?.find((track) => trackKey(track) === trackPlacing?.key) ?? null
	);
	/** The drafts came from a track, many at once: what to do with them is said in full. */
	let draftsByTrack = $state(false);

	/** The photos on the track: pins not confirmed yet, saved with "Confirm all". */
	function placeByTrack(points: { asset_id: string; latitude: number; longitude: number }[]) {
		for (const s of points)
			drafts.set(s.asset_id, {
				point: { lat: s.latitude, lon: s.longitude },
				mark: null,
				via: 'day_track'
			});
		draftsByTrack = true;
		trackPlacing = null;
	}
	$effect(() => {
		if (!drafts.size) draftsByTrack = false;
	});

	/** The point offered for the chosen photo, as it is; the next photo to place is chosen. */
	function placeOffered() {
		if (!photo || !suggestion) return;
		const at = photo;
		write([
			{
				id: at.asset_id,
				point: { lat: suggestion.latitude, lon: suggestion.longitude },
				mark: offeredMark,
				via: suggestion.track_id ? 'day_track' : 'day_way'
			}
		]);
		const next = places.find((p) => p.asset_id !== at.asset_id && timeMs(p.time) > timeMs(at.time));
		if (next) choose(next.asset_id);
		else chosen = null;
	}

	/** A photo of the list taken by the mouse: dropped on the map, put there. It goes as a pin
	 * with the photo in its head, its point where the place will be. */
	function dragTile(event: DragEvent) {
		const tile = (event.target as HTMLElement | null)?.closest<HTMLElement>('[data-asset]');
		const of = tile?.dataset.asset ? byId.get(tile.dataset.asset) : undefined;
		// A partner's photo is only looked at: it is not dragged at all.
		if (of?.partner != null) {
			event.preventDefault();
			return;
		}
		if (!event.dataTransfer || !of) return;
		event.dataTransfer.setData('text/x-steward-asset', of.asset_id);
		event.dataTransfer.effectAllowed = 'move';
		dragging = checked.has(of.asset_id)
			? [...checked].filter((id) => {
					const p = byId.get(id);
					return p !== undefined && movable(p);
				})
			: [of.asset_id];
		const picture = tile?.querySelector('img')?.currentSrc || pictureOf(of);
		const ghost = pinElement('picked', of.file_name, picture);
		ghost.className = 'drag-pin';
		if (dragging.length > 1) {
			const count = document.createElement('span');
			count.className = 'drag-count';
			count.textContent = String(dragging.length);
			ghost.append(count);
		}
		document.body.append(ghost);
		event.dataTransfer.setDragImage(ghost, ghost.offsetWidth / 2, ghost.offsetHeight);
		setTimeout(() => ghost.remove());
	}

	const pictureOf = (p: DayPhoto) => thumbnailUrl(p.asset_id, 'thumbnail', 0, p.version);

	// The photo in the head of the pin on the map, or the plain pin (many photos close
	// together); kept by the browser.
	const PIN_PHOTO_KEY = 'steward.day-pin-photo';
	let pinPhoto = $state(
		typeof localStorage === 'undefined' || localStorage.getItem(PIN_PHOTO_KEY) !== 'off'
	);
	$effect(() => {
		try {
			localStorage.setItem(PIN_PHOTO_KEY, pinPhoto ? 'on' : 'off');
		} catch {
			// Not kept: on for the page.
		}
	});

	// The chosen photo brought into view in the list (chosen on the map or the scale).
	let listElement = $state<HTMLElement>();
	$effect(() => {
		const id = chosen;
		if (!id) return;
		tick().then(() =>
			listElement
				?.querySelector(`[data-asset="${CSS.escape(id)}"]`)
				?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
		);
	});

	/** "UTC+9", "UTC−3:30". */
	function utcText(offsetS: number): string {
		const sign = offsetS < 0 ? '−' : '+';
		const total = Math.abs(offsetS) / 60;
		const minutes = total % 60;
		return `UTC${sign}${Math.floor(total / 60)}${minutes ? `:${String(minutes).padStart(2, '0')}` : ''}`;
	}

	function suggestionText(): string {
		if (!suggestion) return m.day_no_suggestion();
		const track = day ? trackOf(day, suggestion) : null;
		if (track)
			return m.day_on_track({
				track: track.name,
				gap: formatDuration(Math.round(suggestion.gap_s))
			});
		const before = suggestion.before ? byId.get(suggestion.before)?.file_name : null;
		const after = suggestion.after ? byId.get(suggestion.after)?.file_name : null;
		if (before && after) return m.day_suggestion_between({ before, after });
		return m.day_suggestion_near({ photo: before ?? after ?? '' });
	}

	const title = $derived.by(() => {
		const at = Date.parse(`${date}T00:00:00Z`);
		if (Number.isNaN(at)) return date;
		return new Intl.DateTimeFormat(getLocale(), {
			weekday: 'long',
			day: 'numeric',
			month: 'long',
			year: 'numeric',
			timeZone: 'UTC'
		}).format(at);
	});

	function open(to: string | null) {
		if (to) goto(dayHref(to));
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.defaultPrevented || event.altKey) return;
		const target = event.target as HTMLElement | null;
		if (target?.closest('input, textarea, select, .maplibregl-map')) return;
		const ctrl = event.ctrlKey || event.metaKey;
		// Ctrl + Enter: every place not confirmed yet.
		if (ctrl && event.key === 'Enter' && drafts.size) {
			confirmDrafts([...drafts.keys()]);
			event.preventDefault();
			return;
		}
		if (ctrl) return;
		// 1–9: the suggestion of that number as the place of the chosen photo.
		const numbered = /^[1-9]$/.test(event.key)
			? numberedSuggestions.find((i) => i.key === Number(event.key))
			: undefined;
		// Letters by the key itself: the same on any keyboard layout.
		if (numbered) placeSuggested(numbered.candidate);
		else if (event.key === 'Enter') {
			// A button or a link of the page does its own; a tile of the list is the photo.
			if (target?.closest('button, a:not(.st-tile), [role="tab"]') || !enter()) return;
		} else if (event.key === 'Escape') {
			if (checked.size) checked.clear();
			else if (chosen) chosen = null;
			else return;
		} else if (event.code === 'KeyN') {
			if (!step(event.shiftKey ? -1 : 1)) return;
		} else if (event.code === 'KeyS' && !event.shiftKey) {
			if (!thereToo()) return;
		} else if (event.key === 'ArrowLeft')
			open(event.shiftKey ? (day?.previous_unlocated ?? null) : (day?.previous ?? null));
		else if (event.key === 'ArrowRight')
			open(event.shiftKey ? (day?.next_unlocated ?? null) : (day?.next ?? null));
		else return;
		event.preventDefault();
	}

	function whereLabel(where: 'draft' | 'here' | 'steward' | 'camera' | null): string {
		if (where === 'draft') return m.day_where_draft();
		if (where === 'here') return m.day_placed_here();
		if (where === 'steward') return m.day_placed_steward();
		return m.day_placed_camera();
	}

	const time = (photo: DayPhoto) => photo.time.slice(11, 16);
	const clockTime = (photo: DayPhoto) => photo.clock.slice(11, 16);
	const cardHref = (id: string) => resolve(`/photo/[id]?day=${date}`, { id });
</script>

<svelte:window {onkeydown} />

<div class="day">
	<header class="head">
		<nav class="steps" aria-label={m.day_steps()}>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				title={m.day_previous_unlocated()}
				aria-label={m.day_previous_unlocated()}
				disabled={!day?.previous_unlocated}
				onclick={() => open(day?.previous_unlocated ?? null)}
			>
				<Icon name="chevrons-left" size={16} />
			</button>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				title={m.day_previous()}
				aria-label={m.day_previous()}
				disabled={!day?.previous}
				onclick={() => open(day?.previous ?? null)}
			>
				<Icon name="chevron-left" size={16} />
			</button>
			<h1>{title}</h1>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				title={m.day_next()}
				aria-label={m.day_next()}
				disabled={!day?.next}
				onclick={() => open(day?.next ?? null)}
			>
				<Icon name="chevron-right" size={16} />
			</button>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				title={m.day_next_unlocated()}
				aria-label={m.day_next_unlocated()}
				disabled={!day?.next_unlocated}
				onclick={() => open(day?.next_unlocated ?? null)}
			>
				<Icon name="chevrons-right" size={16} />
			</button>
		</nav>
		<DayCalendar
			{date}
			first={day?.first ?? null}
			last={day?.last ?? null}
			{hidden}
			onpick={(to) => open(to)}
		/>
		{#if error}
			<LoadError
				text={error}
				onretry={day
					? undefined
					: () => {
							error = null;
							load();
						}}
			/>
		{/if}
		<label class="st-check st-check--sm pin-photo">
			<input type="checkbox" bind:checked={pinPhoto} />
			{m.day_pin_photo()}
		</label>
		<button
			type="button"
			class="st-btn st-btn--ghost st-btn--sm"
			disabled={!clearable.length}
			onclick={openClear}
		>
			<Icon name="map-pin-off" size={14} />{m.day_clear()}
		</button>
		<a
			class="st-btn st-btn--ghost st-btn--sm"
			href={resolve('/tracks')}
			title={m.day_tracks_hint()}
		>
			<Icon name="route" size={14} />{m.nav_tracks()}
		</a>
	</header>

	<div class="main">
		<div class="map">
			{#if mapConfig && day}
				<MapView
					bind:this={mapView}
					styleUrl={mapConfig.style_url}
					styleUrlDark={mapConfig.style_url_dark}
					sources={mapConfig.sources}
					auto={mapConfig.auto}
					current={photo && located(photo) && (photo.partner !== null || drafts.has(photo.asset_id))
						? { lat: photo.latitude!, lon: photo.longitude! }
						: null}
					picked={pin}
					onpick={mapClick}
					suggestions={mapSuggestions}
					highlight={suggestionLit}
					onhighlight={(h) => (suggestionLit = h)}
					ondragpin={(point) => chosen && draft(chosen, point)}
					ondropasset={dropAt}
					{area}
					pickedPicture={pinPhoto && photo ? pictureOf(photo) : null}
					{dots}
					ondots={(ids) => choose(ids[0])}
					{ways}
					{rings}
					onring={choose}
					pickBesideDots
					streets={streetMarks}
					onstreet={(key) => (streetActive = key)}
					onview={() => fit()}
				/>
			{/if}
		</div>

		<aside class="side" aria-label={m.day_to_place()}>
			{#if day}
				{#if drafts.size || moved.length}
					<div class="notes">
						{#if drafts.size}
							<!-- Places set on the map and not confirmed: written only when confirmed. -->
							<div class="drafts" role="status">
								<span
									>{draftsByTrack
										? m.day_drafts_by_track({ count: String(drafts.size) })
										: m.day_drafts({ count: String(drafts.size) })}</span
								>
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									onclick={() => confirmDrafts([...drafts.keys()])}
								>
									<Icon name="map-pin-check" size={14} />{m.day_drafts_confirm()}<Kbd subtle
										>Ctrl+Enter</Kbd
									>
								</button>
								<!-- One precision for all of them at once. -->
								<PlacePrecision
									bind:mark={() => draftsMark, setDraftsMark}
									mixed={draftsMark === undefined}
									small
									inline
								/>
								<button type="button" class="st-btn st-btn--sm" onclick={() => drafts.clear()}>
									{m.day_drafts_discard()}
								</button>
							</div>
						{/if}
						{#if moved.length}
							<!-- Set on the way, the way elsewhere now (D-328): set again only when asked. -->
							<div class="drafts moved" role="status">
								<span
									>{trial
										? m.day_moved_trial({ count: String(moved.length) })
										: m.day_moved({ count: String(moved.length) })}</span
								>
								{#if !trial}
									<button type="button" class="st-btn st-btn--sm" onclick={reviewMoved}>
										{m.day_moved_review()}
									</button>
								{/if}
							</div>
						{/if}
					</div>
				{/if}
				<div class="st-tabs list-tabs" role="tablist" aria-label={m.day_list()}>
					<button
						type="button"
						role="tab"
						aria-selected={listing === 'all'}
						onclick={() => (listing = 'all')}
					>
						{m.day_list_all()}<span class="st-tabs__count">{everyPhoto.length}</span>
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={listing === 'place'}
						onclick={() => (listing = 'place')}
					>
						{m.day_list_place()}<span class="st-tabs__count">{places.length}</span>
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={listing === 'map'}
						onclick={() => (listing = 'map')}
					>
						{m.day_list_map()}<span class="st-tabs__count">{onMap.length}</span>
					</button>
				</div>
				<!-- Only the photos scroll: the tabs and the chosen photo stay in view. -->
				<div class="list" class:has-chosen={chosen !== null} bind:this={listElement}>
					{#if listed.length}
						<!-- A tile is dragged onto the map to put the photo there. -->
						<div class="tiles" ondragstart={dragTile} role="presentation">
							{#each listed as p (p.asset_id)}
								{@const where = drafts.has(p.asset_id)
									? 'draft'
									: placedHere.has(p.asset_id)
										? 'here'
										: placed(p)
											? 'steward'
											: located(p)
												? 'camera'
												: null}
								{#snippet mark()}
									{#if p.item.locked}
										<!-- From the locked folder, shown while it is open: as in the gallery. -->
										<span
											class="st-tile-marker locked"
											role="img"
											aria-label={m.locked_photo()}
											title={m.locked_photo()}
										>
											<Icon name="lock" size={14} strokeWidth={2.25} />
										</span>
									{/if}
									{#if where}
										<span
											class="st-tile-marker where"
											class:where--set={where !== 'camera' && where !== 'draft'}
											class:where--draft={where === 'draft'}
											role="img"
											aria-label={whereLabel(where)}
											title={whereLabel(where)}
										>
											<Icon
												name={where === 'draft'
													? 'map-pin'
													: where === 'here'
														? 'check'
														: where === 'steward'
															? 'map-pin-check'
															: 'map-pin'}
												size={14}
												strokeWidth={2.25}
											/>
										</span>
									{/if}
								{/snippet}
								{#snippet partnerMark()}
									<span
										class="st-tile-marker partner"
										role="img"
										aria-label={m.day_partner_photo({ name: p.partner ?? '' })}
										title={m.day_partner_photo({ name: p.partner ?? '' })}
									>
										<Icon name="users" size={14} strokeWidth={2.25} />
									</span>
								{/snippet}
								<PhotoTile
									item={p.item}
									side={72}
									href={cardHref(p.asset_id)}
									chosen={p.asset_id === chosen}
									checked={checked.has(p.asset_id)}
									choosing={checked.size > 0}
									checkLabel={m.day_check()}
									oncheck={movable(p) ? (event) => check(p, event.shiftKey) : undefined}
									title={p.partner
										? `${p.file_name} · ${time(p)} · ${m.day_partner_photo({ name: p.partner })}`
										: `${p.file_name} · ${time(p)}`}
									hints={located(p) ? [] : hintsOf(p.item, 15)}
									state={where || p.item.locked ? mark : undefined}
									problem={p.partner ? partnerMark : undefined}
									onpeek={() => (peek = p.item)}
									onclick={(event) => clickTile(p, event)}
								/>
							{/each}
						</div>
					{:else}
						<p class="muted">
							{listing === 'place'
								? m.day_to_place_none()
								: listing === 'map'
									? m.day_on_map_none()
									: day.cameras.length && day.cameras.every((c) => c.hidden)
										? m.day_all_hidden()
										: m.day_empty()}
						</p>
					{/if}
					{#if day.rough.length}
						<!-- Right only to the day (D-320): of the day, at no time of it. -->
						<h3 class="apart" title={m.day_rough_hint()}>
							{m.day_rough({ count: String(day.rough.length) })}
						</h3>
						<div class="tiles">
							{#each day.rough as p (p.asset_id)}
								<PhotoTile
									item={p.item}
									side={72}
									href={cardHref(p.asset_id)}
									chosen={p.asset_id === chosen}
									title={p.file_name}
									onpeek={() => (peek = p.item)}
									onclick={(event) => {
										event.preventDefault();
										checked.clear();
										// The chosen photo again: let it go.
										if (chosen === p.asset_id) chosen = null;
										else choose(p.asset_id);
									}}
								/>
							{/each}
						</div>
					{/if}
					{#if day.undated}
						<p class="muted undated">{m.day_undated({ count: String(day.undated) })}</p>
					{/if}
				</div>
				{#if cameraPlaced || partnerPhotos}
					<!-- Out of the scroll: why some tiles are not checked with the others. -->
					<div class="list-notes">
						{#if cameraPlaced}<p>{m.day_list_camera_note()}</p>{/if}
						{#if partnerPhotos}<p>{m.day_list_partner_note()}</p>{/if}
					</div>
				{/if}

				{#if photo}
					{@const camera = camerasByKey.get(cameraKey(photo))}
					{@const pending = drafts.get(photo.asset_id)}
					<section class="chosen" aria-label={photo.file_name}>
						<div class="chosen-head">
							<div class="thumb">
								<PhotoTile
									item={photo.item}
									side={64}
									href={cardHref(photo.asset_id)}
									title={photo.file_name}
									onpeek={() => (peek = photo.item)}
									onclick={(event) => {
										if (event.ctrlKey || event.metaKey || event.shiftKey) return;
										event.preventDefault();
										peek = photo.item;
									}}
								/>
							</div>
							<h3>{photo.file_name}</h3>
						</div>
						<!-- Its time, and the clock of its camera beside it. -->
						<p class="clock-row">
							<!-- A date set right (D-335) is no clock of the camera. -->
							<span
								>{photo.fixed
									? clockTime(photo)
									: m.day_by_clock({
											time: clockTime(photo),
											camera: camera ? cameraLabel(camera) : ''
										})}</span
							>
							{#if photo.fixed}
								<em class="muted">{m.date_mark_is_exact()}</em>
							{:else if camera && !camera.hidden && tuning !== cameraKey(camera) && (trial === null || cameraKey(trial) === cameraKey(photo))}
								<button
									type="button"
									class="st-btn st-btn--sm"
									title={m.day_clock_open_hint()}
									disabled={clockBusy}
									onclick={() => tune(camera)}
								>
									<Icon name="clock" size={14} />{m.day_clock_open()}
								</button>
							{/if}
							{#if !photo.fixed && !camerasByKey.get(cameraKey(photo))?.hidden && (trial === null || cameraKey(trial) === cameraKey(photo)) && tuneFrom?.asset_id !== photo.asset_id}
								<button
									type="button"
									class="st-btn st-btn--sm"
									title={m.day_clock_from_here_hint()}
									disabled={clockBusy}
									onclick={tuneFromPhoto}
								>
									<Icon name="clock" size={14} />{m.day_clock_from_here()}
								</button>
							{/if}
						</p>
						{#if photo.shift_s}
							<p>{m.day_on_the_day({ time: time(photo), shift: formatDelta(photo.shift_s) })}</p>
						{/if}
						{#if photo.overlap}<p class="muted">{m.day_overlap()}</p>{/if}
						{#if photo.copies.length}
							<p class="muted">{m.day_copies({ count: String(photo.copies.length) })}</p>
						{/if}
						{#if cut}
							<p class="warn">
								{m.day_cut({
									step: formatDuration(Math.abs(cut.step_s)),
									before: byId.get(cut.before)?.file_name ?? ''
								})}
							</p>
						{/if}
						{#if pending}
							<p class="draft-note">{m.day_draft_note()}</p>
							{#if photo.place === 'camera'}
								<!-- The camera's own place is mostly right: moved on purpose? -->
								<p class="warn">{m.day_draft_over_camera()}</p>
							{/if}
						{:else if !located(photo)}
							<p>{suggestionText()}</p>
						{/if}
						{#if photo.partner === null && !pending}
							<p class="muted">{m.day_move_hint()}</p>
						{:else if photo.partner !== null}
							<p class="partner-note">
								<Icon name="users" size={14} />{m.day_partner_photo_hint({ name: photo.partner })}
							</p>
						{/if}
						{#if photo.partner === null && !located(photo)}
							<DaySuggestions
								items={numberedSuggestions}
								loading={suggesting}
								highlight={suggestionLit}
								onhighlight={(h) => (suggestionLit = h)}
								distance={(c) => wayDistanceM({ lat: c.latitude, lon: c.longitude }, ways)}
								onplace={placeSuggested}
								onlocate={locateSuggested}
								onpeek={peekNeighbor}
							/>
						{/if}
						{#if photo.partner === null}
							<label
								class="point st-input st-input--mono"
								data-invalid={coordinatesInvalid}
								title={m.day_coordinates_hint()}
							>
								<Icon name="locate-fixed" size={14} />
								<input
									type="text"
									bind:value={coordinatesText}
									placeholder={m.photo_coordinates()}
									aria-label={m.photo_coordinates()}
									aria-invalid={coordinatesInvalid}
									onkeydown={(e) => {
										if (e.key !== 'Enter') return;
										e.preventDefault();
										applyCoordinates(e.currentTarget);
									}}
									onchange={(e) => coordinatesText.trim() && applyCoordinates(e.currentTarget)}
								/>
							</label>
							{#if coordinatesInvalid}
								<p class="st-field__error">{m.photo_coordinates_invalid()}</p>
							{/if}
						{/if}
						<div class="actions">
							{#if pending}
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									onclick={() => confirmDrafts([photo.asset_id])}
								>
									<Icon name="map-pin-check" size={14} />{m.day_draft_confirm()}<Kbd subtle
										>Enter</Kbd
									>
								</button>
								<PlacePrecision
									bind:mark={
										() => pending.mark,
										(mark) => drafts.set(photo.asset_id, { point: pending.point, mark })
									}
									small
									inline
								/>
								<button
									type="button"
									class="st-btn st-btn--sm"
									onclick={() => drafts.delete(photo.asset_id)}
								>
									{m.day_draft_discard()}
								</button>
							{:else if photo.partner === null && !located(photo) && suggestion}
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									onclick={placeOffered}
								>
									<Icon name="map-pin-check" size={14} />{m.day_place_here()}<Kbd subtle>Enter</Kbd>
								</button>
								<PlacePrecision bind:mark={offeredMark} small inline />
							{/if}
							{#if photo.partner === null && lastPlaced && lastPlaced.id !== photo.asset_id}
								<button
									type="button"
									class="st-btn st-btn--sm"
									title={m.day_there_too_hint({ file: lastPlaced.name })}
									onclick={thereToo}
								>
									<Icon name="map-pin" size={14} />{m.day_there_too()}<Kbd subtle>S</Kbd>
								</button>
							{/if}
							{#if photo.partner === null}
								<a class="st-btn st-btn--sm" href={cardHref(photo.asset_id)}>
									{m.day_open_card()}
								</a>
							{/if}
							{#if cut && trial === null}
								<button
									type="button"
									class="st-btn st-btn--sm"
									disabled={clockBusy}
									onclick={cutHere}
								>
									{m.day_cut_apply()}
								</button>
							{/if}
						</div>
						{#if photo.partner === null}
							<!-- Street-level images and the account's own photos near the pin, as in the
							     card: one picked is a draft there. -->
							<div class="lookups">
								<PlaceLookups
									assetId={photo.asset_id}
									point={pin}
									photo={thumbnailUrl(photo.asset_id, 'preview', 0, photo.version)}
									bind:active={streetActive}
									bind:marks={streetMarks}
									onpick={(point) => {
										draft(photo.asset_id, point);
										mapView?.flyTo(point);
									}}
								/>
							</div>
						{/if}
					</section>
				{:else}
					<!-- On a wide screen the column of the chosen photo stays: it says what to do. -->
					<p class="muted choose-hint" class:spare={!places.length}>
						{m.day_choose_hint()}
						<span class="keys">{m.day_keys_hint()}</span>
					</p>
				{/if}
			{/if}
		</aside>
	</div>

	{#if day && scale}
		<section class="scale" aria-label={m.day_timeline()}>
			{#if tuned}
				<ClockPanel
					label={cameraLabel(tuned)}
					color={colors.get(cameraKey(tuned)) ?? ''}
					shift={tunedShift}
					changed={trial !== null}
					busy={clockBusy}
					error={clockError}
					owner={partnerOf(tuned)}
					onshift={tryShift}
					onapply={apply}
					ondiscard={() => (trial = null)}
					onreset={partnerOf(tuned) && tuned.periods.some((p) => p.mine)
						? () => clockAction(() => resetClock(tuned.owner_id, tuned.camera))
						: null}
					from={tuneFrom ? `${tuneFrom.file_name}, ${tuneFrom.clock.slice(11, 19)}` : null}
					onwhole={tuneWhole}
					timed={tuned.timed ?? false}
					onclose={() => {
						trial = null;
						tuning = null;
					}}
				>
					{#snippet tools()}
						{@const timedPhoto = photo && cameraKey(photo) === cameraKey(tuned) ? photo : tuneFrom}
						{#if timedPhoto}
							<PhotoTime
								name={timedPhoto.file_name}
								clock={timedPhoto.clock}
								shift={tunedShift}
								disabled={clockBusy}
								onshift={tryShift}
							/>
						{/if}
						{#if day.tracks?.length && !tuned.hidden}
							<TrackFit
								day={day.day}
								ownerId={tuned.owner_id}
								camera={tuned.camera}
								disabled={clockBusy}
								ontry={tryShift}
							/>
						{/if}
					{/snippet}
					{#if !partnerOf(tuned) && tunedDay}
						<TimeWrite
							camera={tuned.camera}
							day={tunedDay}
							periods={tunedPeriods}
							disabled={trial !== null}
							ondone={load}
						/>
					{/if}
				</ClockPanel>
			{/if}
			<!-- Kept while a shift is tried (only not offered then): the page does not jump. -->
			{#each day.cameras.filter((c) => c.carry) as camera (cameraKey(camera))}
				{@const carry = camera.carry!}
				<p class="carry" style:--_c={colors.get(cameraKey(camera))}>
					<span class="swatch"></span>
					{m.day_carry({
						camera: cameraLabel(camera),
						days: String(carry.days),
						shift: formatDelta(carry.period.shift_s)
					})}
					{#if carry.idle_days}
						<span class="warn">{m.day_carry_idle({ days: String(carry.idle_days) })}</span>
					{/if}
					<button
						type="button"
						class="st-btn st-btn--sm"
						disabled={clockBusy || trial !== null}
						onclick={() => carryOver(camera)}>{m.day_carry_apply()}</button
					>
					<button
						type="button"
						class="st-btn st-btn--sm"
						disabled={clockBusy || trial !== null}
						onclick={() => tune(camera, carry.period.shift_s)}>{m.day_carry_try()}</button
					>
				</p>
			{/each}
			{#if day.track_offset_rough && day.tracks?.length}
				<p class="muted track-offset">
					{m.day_track_offset_rough({ offset: utcText(day.track_offset_s ?? 0) })}
				</p>
			{/if}
			<!-- With every camera hidden the scale stays: their lanes bring them back (D-327). -->
			{#if day.photos.length || day.cameras.length}
				<DayTimeline
					from={scale.from}
					to={scale.to}
					dayFrom={scale.dayFrom}
					dayTo={scale.dayTo}
					lanes={[
						...trackLanes(day, colors, (track) =>
							m.day_track_lane({ track: track.name, points: String(track.points.length) })
						),
						...lanes(
							day,
							chosen,
							colors,
							// A partner's camera is marked so on the scale, its owner said there.
							(camera) => camera.label || m.device_unknown(),
							(step) => m.day_cut_mark({ step: formatDuration(Math.abs(step)) }),
							new Set(drafts.keys()),
							(camera) =>
								m.day_camera_count({
									photos: String(camera.photos),
									located: String(camera.located)
								})
						)
					]}
					light={scale.light}
					onselect={choose}
					ontoggle={(key, only) => {
						const camera = camerasByKey.get(key);
						if (camera) toggleHidden(camera, only);
					}}
					onshowall={() => goto(dayHref(date, []), { replace: true, reset: false })}
					ontune={(key) => {
						const camera = camerasByKey.get(key);
						if (camera) tune(camera);
					}}
					{tuning}
					locked={trial ? cameraKey(trial) : null}
					ondrag={(key, seconds) => {
						if (tuned && cameraKey(tuned) === key) tryShift(tunedShift + seconds);
					}}
					onlinks={() => (linking = true)}
					ontrack={(key, time) => (trackPlacing = { key, time })}
					linked={day.groups?.length ?? 0}
					groups={laneGroups(day)}
					onunlink={unlink}
				/>
			{:else}
				<p class="muted">{m.day_empty()}</p>
			{/if}
		</section>
	{/if}
</div>

{#if peek}
	<PhotoPeek item={peek} onclose={() => (peek = null)} />
{/if}

{#if linking && day}
	<DayLinks
		{day}
		label={cameraLabel}
		{colors}
		disabled={clockBusy}
		onchange={load}
		onclose={() => (linking = false)}
		bind:shared={sharedWay}
		onplace={(device_id) => {
			linking = false;
			trackPlacing = { key: trackKey({ device_id }), time: false };
		}}
	/>
{/if}

{#if day && trackPlacing && placingTrack}
	{@const id = placingTrack.device_id}
	<TrackPlace
		{day}
		track={placingTrack}
		label={cameraLabel}
		{colors}
		time={trackPlacing.time}
		disabled={clockBusy}
		free={(camera) => trackOffers(id, camera)}
		over={(camera) => overTrack.filter((o) => o.track === id && o.camera === camera)}
		onplace={placeByTrack}
		onlinks={() => {
			trackPlacing = null;
			linking = true;
		}}
		onchange={load}
		onclose={() => (trackPlacing = null)}
	/>
{/if}

{#if clearing}
	<DayClear {date} {...clearing} onchange={clearedSome} onclose={() => (clearing = null)} />
{/if}

{#if leavingDrafts}
	<Dialog
		title={m.day_drafts_leave_title({ count: String(drafts.size) })}
		icon="triangle-alert"
		onclose={() => (leavingDrafts = null)}
	>
		<p>{m.day_drafts_leave()}</p>
		{#snippet footer()}
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (leavingDrafts = null)}>
				{m.day_leave_stay()}
			</button>
			<button type="button" class="st-btn" onclick={() => leaveDrafts('discard')}>
				{m.day_drafts_discard()}
			</button>
			<button type="button" class="st-btn st-btn--primary" onclick={() => leaveDrafts('confirm')}>
				{m.day_drafts_confirm()}
			</button>
		{/snippet}
	</Dialog>
{/if}

{#if reviewingMoved}
	<Dialog
		title={m.day_moved_title({ count: String(moved.length) })}
		icon="route"
		onclose={() => (reviewingMoved = false)}
	>
		<p>{m.day_moved_hint()}</p>
		<ul class="moved-list">
			{#each moved as s (s.asset_id)}
				{@const of = byId.get(s.asset_id)}
				<li>
					<label class="st-check">
						<input
							type="checkbox"
							checked={keptMoved.has(s.asset_id)}
							onchange={(event) =>
								event.currentTarget.checked
									? keptMoved.add(s.asset_id)
									: keptMoved.delete(s.asset_id)}
						/>
						{of?.file_name ?? ''} · {of ? time(of) : ''}
						<span class="far">{m.day_moved_far({ distance: formatDistance(s.distance_m) })}</span>
					</label>
				</li>
			{/each}
		</ul>
		{#snippet footer()}
			<button
				type="button"
				class="st-btn st-btn--secondary"
				onclick={() => (reviewingMoved = false)}
			>
				{m.day_moved_cancel()}
			</button>
			<button
				type="button"
				class="st-btn st-btn--primary"
				disabled={keptMoved.size === 0}
				onclick={placeMoved}
			>
				{m.day_moved_apply({ count: String(keptMoved.size) })}
			</button>
		{/snippet}
	</Dialog>
{/if}

{#if leaving && trial}
	{@const camera = camerasByKey.get(cameraKey(trial))}
	<Dialog
		title={m.day_leave_title({ camera: camera ? cameraLabel(camera) : '' })}
		icon="clock"
		onclose={() => (leaving = null)}
	>
		<p>{m.day_leave_text({ shift: formatDelta(trial.shift_s) })}</p>
		{#if clockError}<p class="error" role="alert">{clockError}</p>{/if}
		{#snippet footer()}
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (leaving = null)}>
				{m.day_leave_stay()}
			</button>
			<button type="button" class="st-btn" disabled={clockBusy} onclick={() => leave('discard')}>
				{m.day_leave_discard()}
			</button>
			<button
				type="button"
				class="st-btn st-btn--primary"
				disabled={clockBusy}
				onclick={() => leave('apply')}
			>
				{m.day_leave_apply()}
			</button>
		{/snippet}
	</Dialog>
{/if}

<style>
	.day {
		display: grid;
		grid-template-rows: auto 1fr auto;
		gap: var(--space-3);
		/* Within the padding of the page: the scale stays in view without scrolling. */
		height: calc(100dvh - var(--header-height) - var(--border-width) - 2 * var(--space-6));
		box-sizing: border-box;
	}
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-4);
	}
	.steps {
		display: flex;
		align-items: center;
		gap: var(--space-1);
	}
	h1 {
		margin: 0 var(--space-2);
		font-size: var(--text-lg);
		white-space: nowrap;
	}
	.apart {
		margin: var(--space-3) 0 var(--space-2);
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
	}
	.undated {
		margin: var(--space-2) 0 0;
		font-size: var(--text-sm);
	}
	.list-tabs {
		margin-bottom: var(--space-2);
	}
	.where {
		color: var(--color-text-muted);
	}
	.st-tile-marker.partner {
		color: var(--color-text-muted);
	}
	.st-tile-marker.locked {
		color: var(--color-warning-text);
	}
	.where--set {
		color: var(--color-success-text);
	}
	.where--draft {
		color: var(--color-warning-text);
		outline: 1.5px dashed currentColor;
		outline-offset: -1px;
	}
	.drafts {
		display: flex;
		flex: none;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		padding: var(--space-2);
		border: 1px dashed var(--color-warning-text);
		border-radius: var(--radius-md, 0.5rem);
		font-size: var(--text-sm);
	}
	.drafts span {
		margin-right: auto;
	}
	.notes {
		display: flex;
		flex: none;
		flex-direction: column;
		gap: var(--space-2);
	}
	/* Not to confirm: to look at. */
	.moved {
		border-style: solid;
		border-color: var(--color-border);
	}
	.moved-list {
		display: grid;
		gap: var(--space-1);
		max-height: 50dvh;
		margin: var(--space-2) 0 0;
		padding: 0;
		overflow: auto;
		list-style: none;
	}
	.moved-list label {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.moved-list .far {
		margin-left: auto;
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	.draft-note {
		color: var(--color-warning-text);
	}
	.list-tabs {
		flex: none;
	}
	/* The chosen photo as on the map: thick, orange; the others dimmed. */
	.list.has-chosen :global(.st-tile-cell.chosen .tile.st-tile::after) {
		box-shadow:
			inset 0 0 0 4px #bc4c00,
			inset 0 0 0 6px #ffffff;
	}
	.list.has-chosen :global(.st-tile-cell:not(.chosen, .checked)) {
		opacity: 0.55;
	}
	.chosen-head {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin-bottom: var(--space-1);
	}
	.chosen-head h3 {
		margin: 0;
	}
	.thumb {
		flex: none;
		width: 64px;
	}
	.pin-photo {
		margin-left: auto;
	}
	/* The pin that goes with a photo dragged from the list: drawn off the page, for the browser
	   to take its picture. */
	:global(.drag-pin) {
		position: fixed;
		top: -200px;
		left: -200px;
		display: inline-block;
	}
	/* How many photos it carries: a badge as the counted markers have. */
	:global(.drag-pin .drag-count) {
		position: absolute;
		top: -4px;
		right: -10px;
		min-width: 20px;
		padding: 0 5px;
		border-radius: 10px;
		background: var(--color-accent);
		color: var(--color-on-accent);
		font-size: var(--text-xs);
		font-weight: 600;
		line-height: 20px;
		text-align: center;
	}
	.keys {
		display: block;
		margin-top: var(--space-2);
		font-size: var(--text-xs);
	}
	.carry {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin: 0 0 var(--space-2);
		font-size: var(--text-sm);
	}
	.warn {
		color: var(--color-warning-text);
	}
	.scale {
		display: grid;
		gap: var(--space-2);
		/* Many cameras scroll inside the scale, under its hours: the map keeps its room. */
		--lanes-height: 30dvh;
	}
	.swatch {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--_c);
	}
	.error {
		margin: 0;
		color: var(--color-danger-text);
	}
	.muted {
		color: var(--color-text-muted);
	}
	.main {
		display: grid;
		grid-template-columns: 1fr minmax(16rem, 22rem);
		gap: var(--space-3);
		min-height: 0;
	}
	.map {
		position: relative;
		min-height: 10rem;
		border-radius: var(--radius-md, 0.5rem);
		overflow: hidden;
	}
	.side {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		min-height: 0;
		overflow: hidden;
	}
	.list {
		flex: 1 1 auto;
		min-height: 4rem;
		overflow: auto;
		/* The room of the scroll bar is kept whether it shows or not: the tiles do not jump. */
		scrollbar-gutter: stable;
	}
	.list-notes {
		flex: none;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.list-notes p {
		margin: 0;
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fill, 72px);
		gap: var(--space-1);
	}
	.chosen {
		flex: 0 0 auto;
		max-height: 60%;
		overflow: auto;
		padding-top: var(--space-3);
		border-top: 1px solid var(--color-border);
	}
	.chosen h3 {
		margin: 0 0 var(--space-1);
		font-size: var(--text-sm);
		word-break: break-all;
	}
	.chosen p {
		margin: 0 0 var(--space-1);
		font-size: var(--text-sm);
	}
	.clock-row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
	}
	.partner-note {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		color: var(--color-text-muted);
	}
	.partner-note :global(svg) {
		flex: none;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin-top: var(--space-2);
	}
	.point {
		margin-top: var(--space-2);
	}
	.lookups {
		margin-top: var(--space-3);
		min-width: 0;
	}
	.spare {
		display: none;
	}
	/* A wide screen: the map and the list (four tiles across, as its tabs), the scale and the
	   clock under both; the chosen photo in a column of its own the whole height on the right, so
	   the clock panel opening under the map leaves it whole (D-332). */
	@media (min-width: 87.5rem) {
		.day {
			/* Four tiles and a scroll bar: as wide as 20px on some systems (Chrome on Windows 17px). */
			grid-template-columns: minmax(0, 1fr) calc(4 * 72px + 3 * var(--space-1) + 20px) 22rem;
			grid-template-rows: auto auto minmax(0, 1fr) auto auto;
			grid-template-areas:
				'head head head'
				'map tabs drafts'
				'map list chosen'
				'map notes-list chosen'
				'scale scale chosen';
		}
		.head {
			grid-area: head;
		}
		.main,
		.side {
			display: contents;
		}
		.map {
			grid-area: map;
		}
		.scale {
			grid-area: scale;
			min-width: 0;
		}
		.list-tabs {
			grid-area: tabs;
			margin-bottom: 0;
		}
		.notes {
			grid-area: drafts;
		}
		.list {
			grid-area: list;
		}
		.list-notes {
			grid-area: notes-list;
		}
		.chosen,
		.choose-hint {
			grid-area: chosen;
			min-height: 0;
			max-height: none;
			padding: 0 0 0 var(--space-3);
			border-top: none;
			border-left: 1px solid var(--color-border);
		}
		.chosen {
			overflow: auto;
		}
		.choose-hint {
			margin: 0;
			font-size: var(--text-sm);
		}
		.spare {
			display: block;
		}
	}
	/* A phone: the map, the scale under it, the photos to place below them. */
	@media (max-width: 50rem) {
		.day {
			display: flex;
			flex-direction: column;
			height: auto;
		}
		h1 {
			margin: 0;
			font-size: var(--text-base);
			white-space: normal;
			text-align: center;
		}
		.main {
			display: contents;
		}
		.map {
			order: 1;
			height: 40dvh;
		}
		.scale {
			order: 2;
		}
		.side {
			order: 3;
			overflow: visible;
		}
		.list,
		.chosen {
			overflow: visible;
			max-height: none;
		}
		.scale {
			max-height: none;
		}
	}
</style>
