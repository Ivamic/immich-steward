<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The Day on the map (D-319, `_dev/34-day-on-map.md` 3): the photos of every camera of a day on
     one time. The located ones lay the ways of the cameras on the map; a photo without a location
     gets a point on the way by its time, set by hand ("Set here"), never by itself. Below, the
     time scale: a lane per camera, night and twilight by the sun where the photos were. -->
<script lang="ts">
	import {
		getDay,
		getMapConfig,
		getTrip,
		resetClock,
		setClockPeriod,
		type AssetItem,
		type Day,
		type DayCamera,
		type DayPhoto,
		type PlaceMark,
		type MapConfig,
		type TriedShift
	} from '#lib/api.js';
	import type { LatLon } from '#lib/coords.js';
	import ClockPanel from '#lib/day/ClockPanel.svelte';
	import DayCalendar from '#lib/day/DayCalendar.svelte';
	import DayTimeline from '#lib/day/DayTimeline.svelte';
	import {
		cameraColors,
		cameraKey,
		cameraShift,
		carried,
		fixes,
		lanes,
		located,
		placed,
		scopeRange,
		toPlace,
		ways as waysOf,
		type Scope
	} from '#lib/day/day.js';
	import { lightSpans, timeMs } from '#lib/day/sun.js';
	import { errorMessage } from '#lib/errors.js';
	import PhotoPeek from '#lib/gallery/PhotoPeek.svelte';
	import PlacePrecision from '#lib/gallery/PlacePrecision.svelte';
	import PhotoTile from '#lib/gallery/PhotoTile.svelte';
	import { hintsOf } from '#lib/gallery/tile.js';
	import MapView from '#lib/map/MapView.svelte';
	import type { MapDot, MapRing, MapWay } from '#lib/map/markers.js';
	import { resolvedColor } from '#lib/map/modulePalette.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { saves } from '#lib/saves.svelte.js';
	import { formatDelta, formatDuration } from '#lib/suggestions/format.js';
	import { theme } from '#lib/theme.svelte.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';

	const date = $derived(page.params.date ?? '');
	// The cameras left out ("owner id|camera"), in the address: they stay so from day to day.
	const hidden = $derived(page.url.searchParams.getAll('hide'));
	const hiddenKey = $derived(hidden.join('\n'));

	let day = $state<Day | null>(null);
	let error = $state<string | null>(null);
	let mapConfig = $state<MapConfig | null>(null);
	let mapView = $state<MapView>();
	let chosen = $state<string | null>(null);
	let picked = $state<LatLon | null>(null);
	let fitted = $state(false);
	// The camera whose clock is being set, and the shift tried on it (not set until applied).
	let tuning = $state<string | null>(null);
	let trial = $state<TriedShift | null>(null);
	let clockBusy = $state(false);
	let clockError = $state<string | null>(null);
	// Leaving with a shift tried and not set: where to, once the user says what to do with it.
	let leaving = $state<URL | null>(null);
	// The list beside the map: every photo of the day, those to place, or those on the map.
	let listing = $state<'all' | 'place' | 'map'>('all');
	// Placed on this page (on any day of it): marked so in the list.
	const placedHere = new SvelteSet<string>();
	let peek = $state<AssetItem | null>(null);

	$effect(() => {
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch((e) => (error = errorMessage(e)));
	});

	const camerasByKey = $derived(new Map((day?.cameras ?? []).map((c) => [cameraKey(c), c])));

	let asked = 0;
	/** The day again, with the shift tried if any; the chosen photo stays chosen. */
	function load() {
		const which = date;
		const token = ++asked;
		getDay(which, false, trial ? [trial] : [], hidden)
			.then((found) => {
				if (token !== asked) return;
				day = found;
				const offered = found.suggestions.find((s) => s.asset_id === chosen);
				if (offered) picked = { lat: offered.latitude, lon: offered.longitude };
			})
			.catch((e) => {
				if (token === asked) error = errorMessage(e);
			});
	}

	$effect(() => {
		void date;
		day = null;
		error = null;
		chosen = null;
		picked = null;
		fitted = false;
		tuning = null;
		trial = null;
		// The day itself, not the shift tried, starts it again.
		untrack(load);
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
	const tunedShift = $derived(
		trial && tuned && cameraKey(trial) === cameraKey(tuned)
			? trial.shift_s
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

	function toggleHidden(camera: DayCamera) {
		const key = cameraKey(camera);
		const hide = hidden.includes(key) ? hidden.filter((k) => k !== key) : [...hidden, key];
		if (tuning === key) tuning = null;
		goto(dayHref(date, hide), { replace: true, reset: false });
	}

	function tune(camera: DayCamera, shift: number | null = null) {
		if (trial && cameraKey(trial) !== cameraKey(camera)) return;
		if (camera.hidden) return;
		tuning = cameraKey(camera);
		clockError = null;
		if (shift !== null)
			trial = { owner_id: camera.owner_id, camera: camera.camera, shift_s: shift };
	}

	function tryShift(shift: number) {
		if (!tuned) return;
		trial = { owner_id: tuned.owner_id, camera: tuned.camera, shift_s: shift };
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
			const range =
				scope === 'trip'
					? await getTrip(date, camera.owner_id, camera.camera)
					: scopeRange(scope, date, shift);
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

	beforeNavigate(({ cancel, to }) => {
		if (!trial || !to) return;
		cancel();
		leaving = to.url;
	});

	async function leave(how: 'apply' | 'discard') {
		const to = leaving;
		if (how === 'apply' && !(await apply('day'))) return;
		trial = null;
		leaving = null;
		// eslint-disable-next-line svelte/no-navigation-without-resolve -- where the app was going
		if (to) goto(to);
	}

	const colors = $derived(day ? cameraColors(day) : new Map<string, string>());
	// The map takes no CSS variables: the colors as the theme shows them now.
	const mapColors = $derived.by(() => {
		void theme.resolved;
		return new Map([...colors].map(([key, css]) => [key, resolvedColor(css)]));
	});
	const byId = $derived(
		new Map([...(day?.photos ?? []), ...(day?.rough ?? [])].map((p) => [p.asset_id, p]))
	);
	const photo = $derived(chosen ? (byId.get(chosen) ?? null) : null);
	const suggestion = $derived(
		chosen ? (day?.suggestions.find((s) => s.asset_id === chosen) ?? null) : null
	);
	const places = $derived(day ? toPlace(day) : []);
	const everyPhoto = $derived((day?.photos ?? []).filter((p) => !p.overlap));
	const onMap = $derived(everyPhoto.filter(located));
	const listed = $derived(listing === 'place' ? places : listing === 'map' ? onMap : everyPhoto);

	/** A partner's camera: whose; null for the account's own. */
	function partnerOf(camera: DayCamera): string | null {
		return day?.photos.find((p) => cameraKey(p) === cameraKey(camera))?.partner ?? null;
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

	const dots = $derived<MapDot[]>(
		(day?.photos ?? []).filter(located).map((p) => ({
			id: p.asset_id,
			lat: p.latitude!,
			lon: p.longitude!,
			chosen: p.asset_id === chosen,
			color: mapColors.get(cameraKey(p)),
			placed: placed(p)
		}))
	);
	const ways = $derived<MapWay[]>(
		day
			? waysOf(day).map((way) => ({
					id: way.key,
					color: mapColors.get(way.key) ?? '#888888',
					points: way.points
				}))
			: []
	);
	const rings = $derived<MapRing[]>(
		(day?.suggestions ?? []).flatMap((s) => {
			const of = byId.get(s.asset_id);
			if (!of || of.partner !== null || located(of)) return [];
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
	);

	function fit() {
		if (!day || fitted || !mapView) return;
		const points = [
			...day.photos.filter((p) => located(p) && !p.overlap),
			...day.suggestions.map((s) => ({ latitude: s.latitude, longitude: s.longitude }))
		].map((p) => ({ lat: p.latitude!, lon: p.longitude! }));
		const all = points.length
			? points
			: day.photos.filter(located).map((p) => ({ lat: p.latitude!, lon: p.longitude! }));
		mapView.fitTo(all);
		fitted = true;
	}

	$effect(() => {
		if (day && mapView) fit();
	});

	/** Chooses a photo; the map keeps its zoom and moves only when the photo is off it. A photo
	 * of the account's own with a location gets the pin on it, to be dragged elsewhere. */
	function choose(id: string) {
		chosen = id;
		const of = byId.get(id);
		const offered = day?.suggestions.find((s) => s.asset_id === id);
		picked = !of
			? null
			: located(of)
				? of.partner === null
					? { lat: of.latitude!, lon: of.longitude! }
					: null
				: offered
					? { lat: offered.latitude, lon: offered.longitude }
					: null;
		if (picked) mapView?.reveal(picked);
		else if (of && located(of)) mapView?.reveal({ lat: of.latitude!, lon: of.longitude! });
	}

	/** The chosen photo has a location, and the pin is elsewhere now. */
	const moving = $derived(
		photo !== null &&
			located(photo) &&
			picked !== null &&
			(picked.lat !== photo.latitude || picked.lon !== photo.longitude)
	);
	const canPlace = $derived(
		photo !== null && photo.partner === null && picked !== null && (!located(photo) || moving)
	);

	// How exact the place about to be set is (D-321): exact for each photo chosen.
	let placeMark = $state<PlaceMark | null>(null);
	$effect(() => {
		void chosen;
		placeMark = null;
	});

	function placeHere() {
		if (!day || !photo || !picked) return;
		saves.schedule(photo.asset_id, photo.file_name, picked, null, placeMark);
		placedHere.add(photo.asset_id);
		// Shown at once as it will be once sent; the next photo to place is chosen (a photo moved
		// stays chosen).
		const at = picked;
		const moved = located(photo);
		const next = places.find(
			(p) => p.asset_id !== photo.asset_id && timeMs(p.time) > timeMs(photo.time)
		);
		const set = (p: DayPhoto): DayPhoto =>
			p.asset_id === photo.asset_id
				? {
						...p,
						latitude: at.lat,
						longitude: at.lon,
						place: 'steward',
						place_source: 'manual',
						place_mark: placeMark
					}
				: p;
		day.photos = day.photos.map(set);
		day.rough = day.rough.map(set);
		day.suggestions = day.suggestions.filter((s) => s.asset_id !== photo.asset_id);
		if (moved) return;
		if (next) choose(next.asset_id);
		else {
			chosen = null;
			picked = null;
		}
	}

	function suggestionText(): string {
		if (!suggestion) return m.day_no_suggestion();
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
		if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
		const target = event.target as HTMLElement | null;
		if (target?.closest('input, textarea, select, .maplibregl-map')) return;
		if (event.key === 'ArrowLeft')
			open(event.shiftKey ? (day?.previous_unlocated ?? null) : (day?.previous ?? null));
		else if (event.key === 'ArrowRight')
			open(event.shiftKey ? (day?.next_unlocated ?? null) : (day?.next ?? null));
		else return;
		event.preventDefault();
	}

	function whereLabel(where: 'here' | 'steward' | 'camera' | null): string {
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
			onpick={(to) => open(to)}
		/>
		{#if error}
			<p class="error" role="alert">{error}</p>
		{/if}
		{#if day}
			<ul class="cameras" aria-label={m.day_cameras()}>
				{#each day.cameras as camera (cameraKey(camera))}
					<li class="camera-item" class:camera-item--hidden={camera.hidden}>
						<button
							type="button"
							class="eye st-iconbtn st-iconbtn--sm"
							aria-pressed={camera.hidden}
							title={camera.hidden ? m.day_camera_show() : m.day_camera_hide()}
							aria-label={camera.hidden
								? m.day_camera_show_named({ camera: cameraLabel(camera) })
								: m.day_camera_hide_named({ camera: cameraLabel(camera) })}
							disabled={trial !== null && cameraKey(trial) === cameraKey(camera)}
							onclick={() => toggleHidden(camera)}
						>
							<Icon name={camera.hidden ? 'eye-off' : 'eye'} size={14} />
						</button>
						<button
							type="button"
							class="camera"
							style:--_c={colors.get(cameraKey(camera))}
							aria-pressed={tuning === cameraKey(camera)}
							title={camera.hidden ? m.day_camera_hidden() : m.day_clock_tune()}
							disabled={camera.hidden || (trial !== null && cameraKey(trial) !== cameraKey(camera))}
							onclick={() => tune(camera)}
						>
							<span class="swatch"></span>
							<span>{cameraLabel(camera)}</span>
							<span class="count">
								{m.day_camera_count({
									photos: String(camera.photos),
									located: String(camera.located)
								})}
							</span>
							<Icon name="clock" size={12} />
							{#if camera.differs}
								<span class="differs" title={m.day_differs_hint()}>
									<Icon name="triangle-alert" size={12} />{m.day_differs()}
								</span>
							{/if}
						</button>
					</li>
				{/each}
			</ul>
		{/if}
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
					current={photo && located(photo) ? { lat: photo.latitude!, lon: photo.longitude! } : null}
					{picked}
					onpick={(point) => {
						if (photo && photo.partner === null) picked = point;
					}}
					{dots}
					ondots={(ids) => choose(ids[0])}
					{ways}
					{rings}
					onring={choose}
					pickBesideDots
					onview={() => fit()}
				/>
			{/if}
		</div>

		<aside class="side" aria-label={m.day_to_place()}>
			{#if day}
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
				<div class="list">
					{#if listed.length}
						<div class="tiles">
							{#each listed as p (p.asset_id)}
								{@const where = placedHere.has(p.asset_id)
									? 'here'
									: placed(p)
										? 'steward'
										: located(p)
											? 'camera'
											: null}
								{#snippet mark()}
									<span
										class="st-tile-marker where"
										class:where--set={where !== 'camera'}
										role="img"
										aria-label={whereLabel(where)}
										title={whereLabel(where)}
									>
										<Icon
											name={where === 'here'
												? 'check'
												: where === 'steward'
													? 'map-pin-check'
													: 'map-pin'}
											size={14}
											strokeWidth={2.25}
										/>
									</span>
								{/snippet}
								<PhotoTile
									item={p.item}
									side={72}
									href={cardHref(p.asset_id)}
									chosen={p.asset_id === chosen}
									title={`${p.file_name} · ${time(p)}`}
									hints={located(p) ? [] : hintsOf(p.item, 15)}
									state={where ? mark : undefined}
									onpeek={() => (peek = p.item)}
									onclick={(event) => {
										if (event.ctrlKey || event.metaKey || event.shiftKey) return;
										event.preventDefault();
										choose(p.asset_id);
									}}
								/>
							{/each}
						</div>
					{:else}
						<p class="muted">
							{listing === 'place'
								? m.day_to_place_none()
								: listing === 'map'
									? m.day_on_map_none()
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
										if (event.ctrlKey || event.metaKey || event.shiftKey) return;
										event.preventDefault();
										choose(p.asset_id);
									}}
								/>
							{/each}
						</div>
					{/if}
					{#if day.undated}
						<p class="muted undated">{m.day_undated({ count: String(day.undated) })}</p>
					{/if}
				</div>

				{#if photo}
					{@const camera = camerasByKey.get(cameraKey(photo))}
					<section class="chosen" aria-label={photo.file_name}>
						<h3>{photo.file_name}</h3>
						<p>
							{m.day_by_clock({
								time: clockTime(photo),
								camera: camera ? cameraLabel(camera) : ''
							})}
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
						{#if !located(photo)}
							<p>{suggestionText()}</p>
							{#if photo.partner === null}
								<p class="muted">{m.day_pick_hint()}</p>
							{/if}
						{/if}
						{#if located(photo) && photo.partner === null}
							<p class="muted">{m.day_move_hint()}</p>
						{/if}
						{#if photo.partner === null && (!located(photo) || moving)}
							<PlacePrecision bind:mark={placeMark} small />
						{/if}
						<div class="actions">
							{#if photo.partner === null}
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									disabled={!canPlace}
									onclick={placeHere}
								>
									<Icon name="map-pin-check" size={14} />{located(photo)
										? m.day_move_here()
										: m.day_place_here()}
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
					</section>
				{:else if places.length}
					<p class="muted">{m.day_choose_hint()}</p>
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
					onclose={() => {
						trial = null;
						tuning = null;
					}}
				/>
			{/if}
			{#each day.cameras.filter((c) => c.carry && trial === null) as camera (cameraKey(camera))}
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
						disabled={clockBusy}
						onclick={() => carryOver(camera)}>{m.day_carry_apply()}</button
					>
					<button
						type="button"
						class="st-btn st-btn--sm"
						disabled={clockBusy}
						onclick={() => tune(camera, carry.period.shift_s)}>{m.day_carry_try()}</button
					>
				</p>
			{/each}
			{#if day.photos.length}
				<DayTimeline
					from={scale.from}
					to={scale.to}
					dayFrom={scale.dayFrom}
					dayTo={scale.dayTo}
					lanes={lanes(day, chosen, colors, cameraLabel, (step) =>
						m.day_cut_mark({ step: formatDuration(Math.abs(step)) })
					)}
					light={scale.light}
					onselect={choose}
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
	.cameras {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
	}
	.camera {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		padding: 0.15rem 0.5rem;
		border: 1px solid var(--color-border);
		border-radius: 999px;
		background: var(--color-surface);
		color: inherit;
		font: inherit;
		cursor: pointer;
	}
	.camera:hover {
		background: var(--color-surface-hover);
	}
	.camera[aria-pressed='true'] {
		border-color: var(--_c);
		box-shadow: inset 0 0 0 1px var(--_c);
	}
	.camera:disabled {
		cursor: default;
		opacity: 0.6;
	}
	.camera-item {
		display: inline-flex;
		align-items: center;
	}
	.camera-item--hidden .camera {
		opacity: 0.45;
		text-decoration: line-through;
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
	.where--set {
		color: var(--color-success-text);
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
		/* Many cameras: the scale scrolls, the map keeps its room. */
		max-height: 40dvh;
		overflow-x: hidden;
		overflow-y: auto;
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
	.count,
	.muted {
		color: var(--color-text-muted);
	}
	.differs {
		display: inline-flex;
		align-items: center;
		gap: 0.2rem;
		color: var(--color-warning-text);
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
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin-top: var(--space-2);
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
