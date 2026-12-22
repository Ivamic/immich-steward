<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The page "Map" (D-207): the photos with a location, gathered on the server into circles with
     their number as the zoom asks. A click zooms in; close up it shows the photos of the place,
     to open or to choose as in the gallery. The filters are those of the gallery that mean
     something here, in the panel of the gallery; where the map is lives in the address, so the way back from a photo leads to
     the same place. -->
<script lang="ts">
	import { thumbnail } from '#lib/gallery/thumbnail.js';
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import {
		getFilterOptions,
		getMapCells,
		getMapConfig,
		getMapPhotos,
		markPhotos,
		thumbnailUrl,
		type AssetItem,
		type FilterOptions,
		type GalleryFilter,
		type MapConfig
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { Latest } from '#lib/latest.js';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { bulkNotices } from '#lib/gallery/bulk.svelte.js';
	import { defaultFilter, filterFromUrl, filterToUrl } from '#lib/gallery/filter.js';
	import ActiveFilters from '#lib/gallery/filters/ActiveFilters.svelte';
	import FilterPanel from '#lib/gallery/filters/FilterPanel.svelte';
	import FilterSheet from '#lib/gallery/filters/FilterSheet.svelte';
	import TypeSwitch from '#lib/gallery/filters/TypeSwitch.svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import type { ComponentProps } from 'svelte';
	import { chipNames, NO_OPTIONS, periodLabel } from '#lib/gallery/filters/labels.js';
	import { chips } from '#lib/gallery/filters/panel.js';
	import { nearScreen } from '#lib/gallery/nearScreen.js';
	import SelectionBar from '#lib/gallery/SelectionBar.svelte';
	import SelectionLocation from '#lib/gallery/SelectionLocation.svelte';
	import { galleryChanged, galleryChanges, Selection } from '#lib/gallery/selection.svelte.js';
	import MapView from '#lib/map/MapView.svelte';
	import type { MapBounds, MapCell, MapViewState } from '#lib/map/markers.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { mode } from '#lib/mode.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { goto, replaceState } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { onDestroy, untrack } from 'svelte';

	// From this zoom a click on a circle shows its photos instead of zooming in.
	const PLACE_ZOOM = 15;
	// From this zoom the photos in view are listed beside the map.
	const LIST_ZOOM = 5;
	// From this zoom, with no more places than this in view, the places are pictures of a photo.
	const PICTURE_ZOOM = 12;
	const PICTURES_MOST = 200;
	// How far a click zooms in.
	const ZOOM_STEP = 3;
	const PART = 120;
	const SENT_MOST = 2000;
	// Requests for the cells wait for the map to stop.
	const VIEW_DELAY_MS = 200;

	const filter = $derived(filterFromUrl(page.url.searchParams, 'map'));
	let options = $state<FilterOptions>(NO_OPTIONS);
	const period = $derived(periodLabel(filter));
	const on = $derived(chips(filter, 'map', chipNames(options, period)));
	accountSettings.load();

	// The panel folds and opens its sections as in the gallery of the mode (D-289).
	const folded = $derived(
		mode.viewing
			? accountSettings.values.filter_folded_view
			: accountSettings.values.filter_folded_work
	);
	const fold = (value: boolean) =>
		accountSettings.change(
			mode.viewing ? { filter_folded_view: value } : { filter_folded_work: value }
		);
	const numbers = new Intl.NumberFormat(getLocale());
	const count = (n: number) => numbers.format(n);

	/** "lat,lon,zoom" and, with a place open, ",south,west,north,east". */
	function readState(value: string | null): { at: MapViewState | null; place: MapBounds | null } {
		const parts = (value ?? '').split(',').map(Number);
		if (parts.length < 3 || parts.some((n) => Number.isNaN(n))) return { at: null, place: null };
		const [lat, lon, zoom, south, west, north, east] = parts;
		const at = { lat, lon, zoom, south: lat, west: lon, north: lat, east: lon };
		const place = parts.length >= 7 ? { south, west, north, east } : null;
		return { at, place };
	}

	const opened = readState(page.url.searchParams.get('map'));
	let view = $state<MapViewState | null>(null);
	let cells = $state.raw<MapCell[]>([]);
	let photosInView = $state<number | null>(null);
	let mapConfig = $state<MapConfig | null>(null);
	let error = $state<string | null>(null);
	// The error is of something not read, which can be asked for again.
	let unread = $state(false);
	let loaded = $state(false);
	let place = $state<MapBounds | null>(opened.place);
	let placePhotos = $state.raw<AssetItem[]>([]);
	let placeTotal = $state(0);
	const placeAsked = new Latest();
	let loadingPlace = false;
	let loadingMore = false;
	let busy = $state(false);
	let locationOpen = $state(false);
	let filterHeight = $state(0);
	let mapView = $state<MapView>();
	const selection = new Selection();
	const chosenIds = $derived(new Set(selection.ids));
	const pictures = $derived(
		view !== null && view.zoom >= PICTURE_ZOOM && cells.length > 0 && cells.length <= PICTURES_MOST
	);
	// What the list beside the map shows: the place chosen, or all that is in view close enough.
	const inView = $derived(view !== null && view.zoom >= LIST_ZOOM);
	const listed = $derived<MapBounds | null>(place ?? (inView && view ? boundsOf(view) : null));

	function boundsOf(at: MapViewState): MapBounds {
		return { south: at.south, west: at.west, north: at.north, east: at.east };
	}
	const cellsAsked = new Latest();
	let fittedOnce = opened.at !== null;

	const round = (n: number, digits: number) => Number(n.toFixed(digits));
	const stateText = $derived.by(() => {
		if (!view) return page.url.searchParams.get('map') ?? '';
		const at = [round(view.lat, 5), round(view.lon, 5), round(view.zoom, 2)];
		const open = place
			? [place.south, place.west, place.north, place.east].map((n) => round(n, 6))
			: [];
		return [...at, ...open].join(',');
	});
	const photoQuery = $derived<`?${string}`>(
		`${filterToUrl(filter)}&map=${encodeURIComponent(stateText)}`
	);

	$effect(() => {
		getFilterOptions()
			.then((result) => (options = result))
			.catch(() => {});
	});

	function readConfig() {
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch((e) => {
				error = errorMessage(e);
				unread = true;
			});
	}
	$effect(readConfig);

	// The address follows the map, without a new entry in the history.
	$effect(() => {
		const text = stateText;
		if (!text) return;
		untrack(() => {
			const others = page.url.search
				.slice(1)
				.split('&')
				.filter((part) => part && !part.startsWith('map='));
			const search = [...others, `map=${encodeURIComponent(text)}`].join('&');
			if (`?${search}` !== page.url.search) replaceState(resolve(`/map?${search}`), {});
		});
	});

	async function loadCells(at: MapViewState, current: GalleryFilter) {
		try {
			const answer = await cellsAsked.run((signal) => getMapCells(at, at.zoom, current, signal));
			cells = answer.cells.map((cell) => ({
				lat: cell.latitude,
				lon: cell.longitude,
				photos: cell.photos,
				bounds: cell.bounds,
				asset_id: cell.asset_id,
				cover_id: cell.cover_id,
				cover_version: cell.cover_version,
				cover_lat: cell.cover_latitude,
				cover_lon: cell.cover_longitude
			}));
			photosInView = answer.photos;
			loaded = true;
			error = null;
			unread = false;
			// The first look without a place to go to: all the photos in view.
			if (!fittedOnce && cells.length) {
				fittedOnce = true;
				mapView?.fitTo(cells);
			}
		} catch (e) {
			error = errorMessage(e);
			unread = true;
		}
	}

	// The cells of what the map shows now, once it stops; again with a new filter, and when photos
	// got a place elsewhere (the location dialog).
	$effect(() => {
		const at = view;
		const current = filter;
		void galleryChanges.count;
		if (!at) return;
		const timer = setTimeout(() => loadCells(at, current), VIEW_DELAY_MS);
		return () => clearTimeout(timer);
	});

	async function loadPlace(bounds: MapBounds, upTo = PART) {
		loadingPlace = true;
		try {
			const answer = await placeAsked.run((signal) =>
				getMapPhotos(bounds, 0, upTo, filter, signal)
			);
			placePhotos = answer.photos;
			placeTotal = answer.total;
		} catch (e) {
			error = errorMessage(e);
			unread = true;
		} finally {
			loadingPlace = false;
		}
	}

	async function morePlace() {
		const bounds = listed;
		if (!bounds || loadingPlace || loadingMore) return;
		loadingMore = true;
		try {
			const answer = await placeAsked.run((signal) =>
				getMapPhotos(bounds, placePhotos.length, PART, filter, signal)
			);
			const known = new Set(placePhotos.map((photo) => photo.id));
			placePhotos = [...placePhotos, ...answer.photos.filter((photo) => !known.has(photo.id))];
			placeTotal = answer.total;
		} catch (e) {
			error = errorMessage(e);
			unread = true;
		} finally {
			loadingMore = false;
		}
	}

	onDestroy(() => {
		cellsAsked.cancel();
		placeAsked.cancel();
	});

	/** Asks again for what could not be read. */
	function readAgain() {
		error = null;
		unread = false;
		if (view) loadCells(view, filter);
		if (listed) loadPlace(listed, Math.max(placePhotos.length, PART));
		if (!mapConfig) readConfig();
	}

	// The place open in the address (back from a photo) or chosen, else what is in view, with the
	// filter of now; in view, once the map stops.
	$effect(() => {
		const bounds = listed;
		void filter;
		void galleryChanges.count;
		// The list of the place or of the filter before is not waited for.
		placeAsked.cancel();
		loadingPlace = false;
		loadingMore = false;
		if (!bounds) {
			placePhotos = [];
			return;
		}
		const timer = setTimeout(
			() => untrack(() => loadPlace(bounds, Math.max(placePhotos.length, PART))),
			place ? 0 : VIEW_DELAY_MS
		);
		return () => clearTimeout(timer);
	});

	function openCell(cell: MapCell) {
		// A picture of one photo: the photo itself.
		if (pictures && cell.asset_id) {
			goto(resolve(`/photo/[id]${photoQuery}`, { id: cell.asset_id }));
			return;
		}
		if (!pictures && cell.photos > 1 && view && view.zoom < PLACE_ZOOM) {
			mapView?.easeTo(cell, Math.min(view.zoom + ZOOM_STEP, 19));
			return;
		}
		selection.clear();
		placePhotos = [];
		placeTotal = cell.photos;
		place = cell.bounds;
	}

	function closePlace() {
		selection.clear();
		place = null;
		placePhotos = [];
	}

	function changeFilter(next: GalleryFilter) {
		selection.clear();
		goto(resolve(`/map${filterToUrl(next)}&map=${encodeURIComponent(stateText)}`), {
			replace: true,
			reset: false
		});
	}

	async function mark() {
		busy = true;
		try {
			const ids = selection.ids;
			for (let start = 0; start < ids.length; start += SENT_MOST) {
				await markPhotos(ids.slice(start, start + SENT_MOST));
			}
			selection.clear();
			galleryChanged();
			bulkNotices.done(m.candidates_marked({ count: ids.length }));
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	function clickTile(event: MouseEvent, photo: AssetItem) {
		if (event.shiftKey && selection.anchor) {
			event.preventDefault();
			selection.extend(photo, placePhotos);
		} else if (selection.size > 0 || event.ctrlKey || event.metaKey) {
			event.preventDefault();
			selection.toggle(photo);
		}
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape' || locationOpen) return;
		if (selection.size) {
			event.preventDefault();
			selection.clear();
		} else if (place) {
			event.preventDefault();
			closePlace();
		}
	}

	// The filter panel: beside the photos, or on a phone in a sheet from the bottom (D-276).
	const phone = new MediaQuery('max-width: 40rem');
	const panelProps = $derived<ComponentProps<typeof FilterPanel>>({
		filter,
		mode: 'map',
		options,
		counts: null,
		folded,
		open: accountSettings.values.filter_sections,
		periodLabel: period,
		sets: [],
		onsets: () => {},
		onchange: changeFilter,
		onfold: fold,
		onopen: (sections) => accountSettings.change({ filter_sections: sections as never })
	});
</script>

<svelte:window {onkeydown} />

<div class="page">
	{#if !phone.current}<FilterPanel {...panelProps} />{/if}
	<div class="main">
		<div class="bars" bind:offsetHeight={filterHeight}>
			<div class="view">
				{#if phone.current}<FilterSheet {...panelProps} total={photosInView} />{/if}
				<TypeSwitch {filter} compact={phone.current} onchange={changeFilter} />
				<span class="grow"></span>
				{#if photosInView !== null && !phone.current}
					<span class="total">{m.gallery_total({ count: count(photosInView) })}</span>
				{/if}
			</div>
			<ActiveFilters
				{filter}
				chips={on}
				onchange={changeFilter}
				onreset={() => changeFilter({ ...defaultFilter, show: filter.show, order: filter.order })}
			/>
		</div>

		{#if error}
			<LoadError text={error} onretry={unread ? readAgain : undefined} />
		{/if}

		<div class="layout" class:with-place={listed !== null} style:--_filter="{filterHeight}px">
			<div class="map">
				{#if mapConfig}
					<MapView
						bind:this={mapView}
						styleUrl={mapConfig.style_url}
						styleUrlDark={mapConfig.style_url_dark}
						sources={mapConfig.sources}
						auto={mapConfig.auto}
						current={null}
						picked={null}
						onpick={() => {}}
						{cells}
						oncell={openCell}
						onview={(next) => (view = next)}
						startView={opened.at}
						{pictures}
						scrollingPage
					/>
				{/if}
				{#if loaded && cells.length === 0}
					<p class="empty">{m.map_empty()}</p>
				{/if}
			</div>

			{#if listed}
				<section
					class="place"
					aria-label={place
						? m.map_place_photos({ count: count(placeTotal) })
						: m.map_view_photos({ count: count(placeTotal) })}
				>
					<header>
						<!-- What the list shows: all that is in view, or the place chosen on the map. -->
						<div class="st-seg" role="radiogroup" aria-label={m.map_list_mode()}>
							<button
								type="button"
								role="radio"
								aria-checked={place === null}
								disabled={!inView}
								title={inView ? undefined : m.map_all_in_view_hint()}
								onclick={closePlace}
							>
								{m.map_all_in_view()}
							</button>
							<button
								type="button"
								role="radio"
								aria-checked={place !== null}
								disabled={place === null}
								title={place ? undefined : m.map_chosen_place_hint()}
							>
								{m.map_chosen_place()}
							</button>
						</div>
						<span class="total">{m.groups_photos({ count: count(placeTotal) })}</span>
						{#if placePhotos.length > 1}
							<button
								type="button"
								class="st-btn st-btn--ghost st-btn--sm"
								onclick={() => selection.setAll(placePhotos, true)}
							>
								{m.candidates_choose_all()}
							</button>
						{/if}
					</header>
					<div class="st-tile-grid">
						{#each placePhotos as photo (photo.id)}
							{@const chosen = chosenIds.has(photo.id)}
							<div class="st-tile-cell" class:chosen class:choosing={selection.size > 0}>
								<a
									class="st-tile"
									href={resolve(`/photo/[id]${photoQuery}`, { id: photo.id })}
									title={photo.file_name}
									onclick={(event) => clickTile(event, photo)}
								>
									<img
										use:thumbnail={thumbnailUrl(photo.id, 'thumbnail', 0, photo.version)}
										alt={photo.file_name}
										decoding="async"
									/>
								</a>
								<button
									type="button"
									class="st-tile-check"
									aria-pressed={chosen}
									aria-label={m.groups_choose_photo()}
									title={m.groups_choose_photo()}
									onclick={() => selection.toggle(photo)}
								>
									<Icon name="check" size={12} strokeWidth={3} />
								</button>
							</div>
						{/each}
					</div>
					{#if placePhotos.length < placeTotal}
						<div class="more" use:nearScreen={{ at: placePhotos.length, onnear: morePlace }}></div>
					{/if}
				</section>
			{:else}
				<p class="hint">{m.map_hint()}</p>
			{/if}
		</div>

		{#if selection.size}
			<SelectionBar {selection} onlocation={() => (locationOpen = true)}>
				<button
					type="button"
					class="st-btn st-btn--ghost st-btn--sm"
					disabled={busy}
					onclick={mark}
				>
					<Icon name="eye-off" size={14} />
					{m.groups_photos_trash()}
				</button>
			</SelectionBar>
		{/if}
		{#if locationOpen}
			<SelectionLocation
				items={[...selection.items.values()]}
				onsaved={() => {
					locationOpen = false;
					selection.clear();
				}}
				onclose={() => (locationOpen = false)}
			/>
		{/if}
	</div>
</div>

<style>
	/* The panel on the left, the map beside it; the margins cover the page padding. */
	.page {
		display: flex;
		align-items: flex-start;
		margin: calc(var(--space-6) * -1) calc(var(--space-6) * -1) 0;
	}
	.main {
		flex: 1 1 auto;
		min-width: 0;
		padding-inline: var(--space-6);
	}
	.bars {
		margin-inline: calc(var(--space-6) * -1);
		margin-bottom: var(--space-3);
		padding-inline: var(--space-6);
		border-bottom: var(--border-width) solid var(--color-border);
	}
	.view {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		padding-block: var(--space-2);
	}
	.grow {
		flex-grow: 1;
	}
	/* A phone: the filters and the type in one row, the edges narrower (D-276). */
	@media (max-width: 40rem) {
		.main {
			padding-inline: var(--space-3);
		}
		.bars {
			margin-inline: calc(var(--space-3) * -1);
			padding-inline: var(--space-3);
		}
	}
	.layout {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-3);
	}
	/* The map takes the window under the header and the filters. */
	.map {
		position: relative;
		height: calc(100dvh - var(--header-height) - var(--_filter) - var(--space-8));
		min-height: 20rem;
		overflow: hidden;
		border-radius: var(--radius-md);
	}
	.empty {
		position: absolute;
		top: var(--space-3);
		left: 50%;
		z-index: 1;
		margin: 0;
		padding: var(--space-1) var(--space-3);
		border-radius: var(--radius-full);
		background: var(--color-surface);
		box-shadow: var(--shadow-sm);
		font-size: var(--text-sm);
		transform: translateX(-50%);
	}
	.hint {
		margin: 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	/* The photos of a place beside the map on a wide screen, under it on a narrow one. */
	@media (min-width: 60rem) {
		.layout.with-place {
			grid-template-columns: minmax(0, 1fr) 26rem;
		}
		.with-place .place {
			height: calc(100dvh - var(--header-height) - var(--_filter) - var(--space-8));
			overflow-y: auto;
		}
	}
	@media (max-width: 59.99rem) {
		.with-place .map {
			height: 50dvh;
		}
	}
	.place header {
		position: sticky;
		top: 0;
		/* Over the marks of the tiles (z-index 1) scrolling under it. */
		z-index: var(--z-sticky);
		display: flex;
		align-items: center;
		gap: var(--space-2);
		padding: var(--space-1) 0 var(--space-2);
		background: var(--color-bg);
	}
	.place header {
		flex-wrap: wrap;
	}
	.total {
		flex: 1;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.place .st-tile-grid {
		grid-template-columns: repeat(auto-fill, minmax(6rem, 1fr));
		margin-bottom: var(--space-16);
	}
	.more {
		height: 1px;
	}
</style>
