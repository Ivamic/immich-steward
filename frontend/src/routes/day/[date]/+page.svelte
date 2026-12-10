<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The Day on the map (D-319, `_dev/34-day-on-map.md` 3): the photos of every camera of a day on
     one time. The located ones lay the ways of the cameras on the map; a photo without a location
     gets a point on the way by its time, set by hand ("Set here"), never by itself. Below, the
     time scale: a lane per camera, night and twilight by the sun where the photos were. -->
<script lang="ts">
	import {
		getDay,
		getMapConfig,
		type Day,
		type DayCamera,
		type DayPhoto,
		type MapConfig
	} from '#lib/api.js';
	import type { LatLon } from '#lib/coords.js';
	import DayTimeline from '#lib/day/DayTimeline.svelte';
	import {
		cameraColors,
		cameraKey,
		fixes,
		lanes,
		located,
		toPlace,
		ways as waysOf
	} from '#lib/day/day.js';
	import { lightSpans, timeMs } from '#lib/day/sun.js';
	import { errorMessage } from '#lib/errors.js';
	import PhotoTile from '#lib/gallery/PhotoTile.svelte';
	import { hintsOf } from '#lib/gallery/tile.js';
	import MapView from '#lib/map/MapView.svelte';
	import type { MapDot, MapRing, MapWay } from '#lib/map/markers.js';
	import { resolvedColor } from '#lib/map/modulePalette.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { saves } from '#lib/saves.svelte.js';
	import { formatDelta } from '#lib/suggestions/format.js';
	import { theme } from '#lib/theme.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';

	const date = $derived(page.params.date ?? '');

	let day = $state<Day | null>(null);
	let error = $state<string | null>(null);
	let mapConfig = $state<MapConfig | null>(null);
	let mapView = $state<MapView>();
	let chosen = $state<string | null>(null);
	let picked = $state<LatLon | null>(null);
	let fitted = $state(false);

	$effect(() => {
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch((e) => (error = errorMessage(e)));
	});

	$effect(() => {
		const which = date;
		day = null;
		error = null;
		chosen = null;
		picked = null;
		fitted = false;
		getDay(which)
			.then((found) => {
				if (which === date) day = found;
			})
			.catch((e) => (error = errorMessage(e)));
	});

	const colors = $derived(day ? cameraColors(day) : new Map<string, string>());
	// The map takes no CSS variables: the colors as the theme shows them now.
	const mapColors = $derived.by(() => {
		void theme.resolved;
		return new Map([...colors].map(([key, css]) => [key, resolvedColor(css)]));
	});
	const byId = $derived(new Map((day?.photos ?? []).map((p) => [p.asset_id, p])));
	const photo = $derived(chosen ? (byId.get(chosen) ?? null) : null);
	const suggestion = $derived(
		chosen ? (day?.suggestions.find((s) => s.asset_id === chosen) ?? null) : null
	);
	const places = $derived(day ? toPlace(day) : []);
	const camerasByKey = $derived(new Map((day?.cameras ?? []).map((c) => [cameraKey(c), c])));

	function cameraLabel(camera: DayCamera): string {
		const name = camera.label || m.device_unknown();
		const partner = day?.photos.find((p) => cameraKey(p) === cameraKey(camera))?.partner;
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
			color: mapColors.get(cameraKey(p))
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

	function choose(id: string) {
		chosen = id;
		const of = byId.get(id);
		const offered = day?.suggestions.find((s) => s.asset_id === id);
		picked =
			of && !located(of) && offered ? { lat: offered.latitude, lon: offered.longitude } : null;
		if (picked) mapView?.easeTo(picked, 15);
		else if (of && located(of)) mapView?.easeTo({ lat: of.latitude!, lon: of.longitude! }, 15);
	}

	const canPlace = $derived(
		photo !== null && !located(photo) && photo.partner === null && picked !== null
	);

	function placeHere() {
		if (!day || !photo || !picked) return;
		saves.schedule(photo.asset_id, photo.file_name, picked);
		// Shown at once as it will be once sent; the next photo to place is chosen.
		const at = picked;
		const next = places.find(
			(p) => p.asset_id !== photo.asset_id && timeMs(p.time) > timeMs(photo.time)
		);
		day.photos = day.photos.map((p) =>
			p.asset_id === photo.asset_id
				? { ...p, latitude: at.lat, longitude: at.lon, place: 'steward', place_source: 'manual' }
				: p
		);
		day.suggestions = day.suggestions.filter((s) => s.asset_id !== photo.asset_id);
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
		if (to) goto(resolve('/day/[date]', { date: to }));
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
		<input
			class="st-input pick"
			type="date"
			aria-label={m.day_pick_date()}
			title={m.day_pick_date()}
			value={date}
			onchange={(e) => open(e.currentTarget.value || null)}
		/>
		{#if error}
			<p class="error" role="alert">{error}</p>
		{/if}
		{#if day}
			<ul class="cameras" aria-label={m.day_cameras()}>
				{#each day.cameras as camera (cameraKey(camera))}
					<li class="camera" style:--_c={colors.get(cameraKey(camera))}>
						<span class="swatch"></span>
						<span>{cameraLabel(camera)}</span>
						<span class="count">
							{m.day_camera_count({
								photos: String(camera.photos),
								located: String(camera.located)
							})}
						</span>
						{#if camera.differs}
							<span class="differs" title={m.day_differs_hint()}>
								<Icon name="triangle-alert" size={12} />{m.day_differs()}
							</span>
						{/if}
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
						if (photo && !located(photo) && photo.partner === null) picked = point;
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
				<h2>{m.day_to_place_count({ count: String(places.length) })}</h2>
				{#if places.length}
					<div class="tiles">
						{#each places as p (p.asset_id)}
							<PhotoTile
								item={p.item}
								side={72}
								href={cardHref(p.asset_id)}
								chosen={p.asset_id === chosen}
								title={`${p.file_name} · ${time(p)}`}
								hints={hintsOf(p.item, 15)}
								onclick={(event) => {
									if (event.ctrlKey || event.metaKey || event.shiftKey) return;
									event.preventDefault();
									choose(p.asset_id);
								}}
							/>
						{/each}
					</div>
				{:else}
					<p class="muted">{m.day_to_place_none()}</p>
				{/if}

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
						{#if !located(photo)}
							<p>{suggestionText()}</p>
							{#if photo.partner === null}
								<p class="muted">{m.day_pick_hint()}</p>
							{/if}
						{/if}
						<div class="actions">
							{#if !located(photo) && photo.partner === null}
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									disabled={!canPlace}
									onclick={placeHere}
								>
									<Icon name="map-pin-check" size={14} />{m.day_place_here()}
								</button>
							{/if}
							{#if photo.partner === null}
								<a class="st-btn st-btn--sm" href={cardHref(photo.asset_id)}>
									{m.day_open_card()}
								</a>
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
			{#if day.photos.length}
				<DayTimeline
					from={scale.from}
					to={scale.to}
					dayFrom={scale.dayFrom}
					dayTo={scale.dayTo}
					lanes={lanes(day, chosen, colors, cameraLabel)}
					light={scale.light}
					onselect={choose}
				/>
			{:else}
				<p class="muted">{m.day_empty()}</p>
			{/if}
		</section>
	{/if}
</div>

<style>
	.day {
		display: grid;
		grid-template-rows: auto 1fr auto;
		gap: var(--space-3);
		height: calc(100dvh - var(--header-height));
		padding: var(--space-3);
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
	.pick {
		width: auto;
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
		min-height: 16rem;
		border-radius: var(--radius-md, 0.5rem);
		overflow: hidden;
	}
	.side {
		overflow: auto;
		min-height: 0;
	}
	.side h2 {
		margin: 0 0 var(--space-2);
		font-size: var(--text-base);
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fill, 72px);
		gap: var(--space-1);
	}
	.chosen {
		margin-top: var(--space-3);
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
	.scale {
		overflow-x: hidden;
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
	}
</style>
