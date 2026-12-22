<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
	import {
		getAsset,
		getFilterOptions,
		getMonths,
		getShowCounts,
		markPhotos,
		type AssetItem,
		type FilterOptions,
		type GalleryFilter,
		type MonthBucket,
		type ShowCounts
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { Latest } from '#lib/latest.js';
	import LoadError from '#lib/ui/LoadError.svelte';
	import ActiveFilters from '#lib/gallery/filters/ActiveFilters.svelte';
	import FilterPanel from '#lib/gallery/filters/FilterPanel.svelte';
	import FilterSheet from '#lib/gallery/filters/FilterSheet.svelte';
	import TypeSwitch from '#lib/gallery/filters/TypeSwitch.svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import type { ComponentProps } from 'svelte';
	import {
		chips,
		hintsContradict,
		resetSection,
		sectionTitle
	} from '#lib/gallery/filters/panel.js';
	import { nearestMonth, nearestPhoto } from '#lib/gallery/anchor.js';
	import { chipNames, NO_OPTIONS, periodLabel } from '#lib/gallery/filters/labels.js';
	import Tooltip from '#lib/ui/Tooltip.svelte';
	import PauseBar from '#lib/PauseBar.svelte';
	import MonthSection from '#lib/gallery/MonthSection.svelte';
	import PhotoPeek from '#lib/gallery/PhotoPeek.svelte';
	import Scrubber from '#lib/gallery/Scrubber.svelte';
	import SelectionBar from '#lib/gallery/SelectionBar.svelte';
	import SelectionLocation from '#lib/gallery/SelectionLocation.svelte';
	import {
		atPhoto,
		defaultFilter,
		defaultFilterOf,
		filterFromUrl,
		filterToUrl
	} from '#lib/gallery/filter.js';
	import { mode } from '#lib/mode.svelte.js';
	import { bulkNotices } from '#lib/gallery/bulk.svelte.js';
	import { galleryChanged, galleryChanges, Selection } from '#lib/gallery/selection.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import Skeleton from '#lib/ui/Skeleton.svelte';
	import { afterNavigate, goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { tick, untrack } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import TileTooltip from '#lib/gallery/TileTooltip.svelte';
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import ViewControls from '#lib/gallery/ViewControls.svelte';
	import { firstInView, putBack, type Held } from '#lib/gallery/hold.js';
	import BottomSheet from '#lib/ui/BottomSheet.svelte';
	import { TILE_SIZES, type TileView } from '#lib/gallery/month.js';

	// How long to wait for the photo to return to, and where to put it on the screen.
	// How long a month is waited for (a large one takes a while on a small server).
	const AT_TIMEOUT_MS = 30000;
	const AT_SCREEN_SHARE = 1 / 3;
	// How long the photo is kept in its place while the months above it load.
	const AT_SETTLE_MS = 2500;

	let months = $state<MonthBucket[] | null>(null);
	let marking = $state(false);
	// The most photos sent at a time: a request is bounded.
	const SENT_MOST = 2000;
	let error = $state<string | null>(null);
	let width = $state(0);
	let timeline = $state<HTMLElement>();
	let filterHeight = $state(0);
	let bars = $state<HTMLElement>();
	// The gallery beside its filter panel: the bar of the chosen photos floats over its middle.
	let gallery = $state<HTMLElement>();
	let options = $state<FilterOptions>(NO_OPTIONS);
	const nearbyMinutes = $derived(options.nearby_minutes);
	let counts = $state<ShowCounts | null>(null);
	// The photo shown large while a tile is pressed long.
	let peek = $state<AssetItem | null>(null);
	// The tile the mouse rests on, for its tooltip.
	let tip = $state<{ item: AssetItem; anchor: DOMRect } | null>(null);
	accountSettings.load();
	// How the gallery shows its photos (D-301), a personal setting kept as it is changed.
	const view = $derived<TileView>({
		size: accountSettings.values.gallery_tile_size,
		shape: accountSettings.values.gallery_tile_shape
	});
	// The sheet with the view on a phone.
	let viewSheet = $state(false);
	// `?at=<photo>` of the last navigation, until the timeline is scrolled to it.
	let pendingAt = $state<string | null>(null);
	// Photos chosen for an action on all of them (D-149), and the photos of the loaded months, in
	// the order of the gallery, for choosing a range with Shift.
	const selection = new Selection();
	const loaded = new SvelteMap<string, AssetItem[]>();
	let locationOpen = $state(false);

	const filter = $derived(filterFromUrl(page.url.searchParams, mode.current));

	$effect(() => {
		getFilterOptions()
			.then((result) => (options = result))
			.catch(() => {});
	});

	// The panel of the mode: folded or not, and its open sections (personal settings, D-289).
	const folded = $derived(
		mode.viewing
			? accountSettings.values.filter_folded_view
			: accountSettings.values.filter_folded_work
	);
	const fold = (value: boolean) => {
		if (performance.now() >= heldUntil) held = holdNow() ?? held;
		heldUntil = performance.now() + 500;
		accountSettings.change(
			mode.viewing ? { filter_folded_view: value } : { filter_folded_work: value }
		);
	};

	const period = $derived(periodLabel(filter));
	const on = $derived(chips(filter, mode.current, chipNames(options, period)));
	const oldest = $derived(filter.order === 'oldest');
	const query = $derived(filterToUrl(filter, mode.current));
	const total = $derived(months?.reduce((sum, b) => sum + b.count, 0) ?? null);
	// Nothing left to do, rather than nothing matching a narrowed filter.
	const allDone = $derived(!mode.viewing && query === filterToUrl(defaultFilter));

	// The mode switched (D-254): the gallery of that mode, at the photo at the top of the screen.
	// That photo is kept as the gallery scrolls: switching to View changes the filter at once and
	// the tiles are gone by the time the switch is seen here.
	let seenMode = mode.current;
	let lastTop: string | null = null;
	$effect(() => {
		let frame = 0;
		const remember = () => {
			cancelAnimationFrame(frame);
			frame = requestAnimationFrame(() => {
				// One look for both: the first photo in view.
				const now = holdNow();
				lastTop = now?.id ?? lastTop;
				if (performance.now() >= heldUntil) held = now ?? held;
			});
		};
		window.addEventListener('scroll', remember, { passive: true });
		return () => {
			window.removeEventListener('scroll', remember);
			cancelAnimationFrame(frame);
		};
	});
	$effect(() => {
		const now = mode.current;
		if (now === seenMode) return;
		seenMode = now;
		const at = untrack(() => topPhoto() ?? lastTop);
		const next = filterToUrl(defaultFilterOf(now), now);
		goto(resolve(`/${at ? atPhoto(next, at) : next}`), { replace: true, reset: false });
	});

	// The gallery rebuilt (D-302): the size or shape of the tiles, the width of the window or of the
	// gallery (the filter panel folded). The first photo in view stays where it was on the screen.
	// It is kept as the gallery scrolls, but not while a rebuild is under way: the browser scrolls
	// by itself then, and the photo at the top is no longer the one the user looked at.
	let held: Held | null = null;
	let heldUntil = 0;
	// The run of putting the photo back: a newer rebuild takes over.
	let putting = 0;
	const holdNow = () => firstInView(timeline, bars?.getBoundingClientRect().bottom ?? 0);

	/** After the rebuild, for a few frames (the months change their height as their tiles are
	 * laid out again), the held photo is put back in its place. */
	function putBackSoon() {
		const run = ++putting;
		heldUntil = Infinity;
		void (async () => {
			for (let frame = 0; frame < 4; frame++) {
				await tick();
				await new Promise((done) => requestAnimationFrame(done));
				if (run !== putting) return;
				if (held) putBack(timeline, held);
			}
			heldUntil = performance.now() + 200;
		})();
	}

	// The tiles change: the photo is taken right before the page is drawn again.
	let seenView = '';
	$effect.pre(() => {
		const next = `${view.size} ${view.shape} ${accountSettings.values.gallery_tile_fit}`;
		if (next === seenView) return;
		const first = !seenView;
		seenView = next;
		if (first) return;
		untrack(() => {
			if (performance.now() >= heldUntil) held = holdNow() ?? held;
			putBackSoon();
		});
	});
	// The width changes: the window was resized, or the panel folded. The browser has laid the page
	// out again by now; the photo is the one kept before.
	let seenWidth = 0;
	$effect(() => {
		const now = width;
		if (now === seenWidth) return;
		const first = !seenWidth;
		seenWidth = now;
		if (!first) untrack(putBackSoon);
	});
	$effect(() => {
		// Before the width is seen to change: the photo is not taken from what the browser does.
		const wait = () => (heldUntil = Math.max(heldUntil, performance.now() + 500));
		window.addEventListener('resize', wait);
		return () => window.removeEventListener('resize', wait);
	});

	/** The first photo whose tile is in view under the filter bar. */
	function topPhoto(): string | null {
		for (const tile of timeline?.querySelectorAll<HTMLElement>('[data-asset]') ?? []) {
			if (tile.getBoundingClientRect().bottom > filterHeight) return tile.dataset.asset ?? null;
		}
		return null;
	}

	// Only a change of the filter reloads the months, not `at` added to the URL.
	/** Marks the chosen photos as showing no sign of a place: other photos get their place from
	 * them no more; the photos themselves can still get one. */
	async function markChosen() {
		marking = true;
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
			marking = false;
		}
	}

	// The answers for the filter of now only: one for a filter left does not replace them.
	const monthsAsked = new Latest();
	const countsAsked = new Latest();
	// The months could not be read: said in place of the photos, with the button to ask again.
	let unread = $state<string | null>(null);

	function readMonths() {
		unread = null;
		monthsAsked
			.run((signal) => getMonths(filter, signal))
			.then((result) => (months = result))
			.catch((e) => (unread = errorMessage(e)));
	}

	$effect(() => {
		void query;
		months = null;
		error = null;
		selection.clear();
		loaded.clear();
		untrack(readMonths);
		counts = null;
		if (!mode.viewing) {
			const current = untrack(() => filter);
			countsAsked
				.run((signal) => getShowCounts(current, signal))
				.then((result) => (counts = result))
				.catch(() => {});
		}
		return () => {
			monthsAsked.cancel();
			countsAsked.cancel();
		};
	});

	// Photos changed (a location saved, photos marked or turned): the month counts too.
	let seenChanges = galleryChanges.count;
	$effect(() => {
		const count = galleryChanges.count;
		if (count === seenChanges) return;
		seenChanges = count;
		untrack(readMonths);
	});

	function pick(item: AssetItem, range: boolean) {
		if (!range || !selection.anchor) {
			selection.toggle(item);
			return;
		}
		const ordered = (months ?? []).flatMap((bucket) => loaded.get(bucket.month) ?? []);
		selection.extend(item, ordered);
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key === 'Escape' && selection.size && !locationOpen) {
			event.preventDefault();
			selection.clear();
		}
	}

	afterNavigate(({ to }) => {
		pendingAt = to?.url.searchParams.get('at') ?? null;
	});

	$effect(() => {
		const id = pendingAt;
		if (!id || !months || !timeline) return;
		pendingAt = null;
		void scrollToPhoto(id);
	});

	/** Scrolls to the month of the photo, then, once its photos are there, to the photo. A large
	 * month takes a while to load, and the months above it change their height as they load: the
	 * month is kept in view meanwhile, until the photo is there or the user scrolls. A photo the
	 * filter leaves out: the photo taken closest to it, in its month or the one after (D-288). */
	async function scrollToPhoto(id: string) {
		let taken: string;
		try {
			taken = (await getAsset(id, filter)).local_taken_at;
		} catch {
			return; // e.g. the photo was deleted: the timeline stays at the top
		}
		const month = nearestMonth(
			(months ?? []).map((bucket) => bucket.month),
			taken.slice(0, 7),
			filter.order === 'oldest'
		);
		if (!month) return;
		await tick();
		const place = (el: Element) =>
			window.scrollBy({
				top: el.getBoundingClientRect().top - window.innerHeight * AT_SCREEN_SHARE
			});
		const section = timeline?.querySelector(`[data-month="${month}"]`);
		if (!section) return;
		await whileStill(async (still) => {
			place(section);
			const deadline = Date.now() + AT_TIMEOUT_MS;
			while (Date.now() < deadline && still()) {
				const tile = timeline?.querySelector(`[data-asset="${CSS.escape(id)}"]`);
				if (tile) {
					place(tile);
					await keepInPlace(tile, place, still);
					return;
				}
				// The month came without the photo (another filter): the photo taken closest to it.
				// Its tiles are drawn a frame after it comes: looked for once more first.
				if (loaded.has(month)) {
					await tick();
					await new Promise((done) => requestAnimationFrame(() => done(null)));
					if (timeline?.querySelector(`[data-asset="${CSS.escape(id)}"]`)) continue;
					const near = nearestPhoto(loaded.get(month) ?? [], taken);
					const tile = near && timeline?.querySelector(`[data-asset="${CSS.escape(near.id)}"]`);
					if (tile) {
						place(tile);
						await keepInPlace(tile, place, still);
					}
					return;
				}
				const off = section.getBoundingClientRect().top - window.innerHeight * AT_SCREEN_SHARE;
				if (Math.abs(off) > 8) place(section);
				await new Promise((done) => setTimeout(done, 100));
			}
		});
	}

	/** Runs `work` with a check that stays true until the user scrolls, clicks or presses a key. */
	async function whileStill(work: (still: () => boolean) => Promise<void>) {
		let moved = false;
		const user = () => (moved = true);
		const events = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const;
		for (const name of events) window.addEventListener(name, user, { passive: true });
		try {
			await work(() => !moved);
		} finally {
			for (const name of events) window.removeEventListener(name, user);
		}
	}

	/** The photo is put back where it belongs for a moment, as the months above it load. */
	async function keepInPlace(tile: Element, place: (el: Element) => void, still: () => boolean) {
		const until = Date.now() + AT_SETTLE_MS;
		while (Date.now() < until && still() && tile.isConnected) {
			await new Promise((done) => setTimeout(done, 100));
			const off = tile.getBoundingClientRect().top - window.innerHeight * AT_SCREEN_SHARE;
			if (still() && Math.abs(off) > 8) place(tile);
		}
	}

	/** A new filter: the gallery stays at the photo on screen (D-288), unless it was at the top. */
	function changeFilter(next: GalleryFilter) {
		const at = window.scrollY > 0 ? (topPhoto() ?? lastTop) : null;
		const query = filterToUrl(next, mode.current);
		goto(resolve(`/${at ? atPhoto(query, at) : query}`), { replace: true, reset: false });
	}

	// The filter panel: beside the photos, or on a phone in a sheet from the bottom (D-276).
	const phone = new MediaQuery('max-width: 40rem');
	const panelProps = $derived<ComponentProps<typeof FilterPanel>>({
		filter,
		mode: mode.current,
		options,
		counts,
		folded,
		open: accountSettings.values.filter_sections,
		periodLabel: period,
		sets: accountSettings.values.filter_sets,
		onsets: (sets) => accountSettings.change({ filter_sets: sets }),
		onchange: changeFilter,
		onfold: fold,
		onopen: (sections) => accountSettings.change({ filter_sections: sections as never })
	});
</script>

<svelte:window {onkeydown} />

<div class="gallery">
	{#if !phone.current}<FilterPanel {...panelProps} />{/if}
	<div class="main" bind:this={gallery}>
		<div class="bars" bind:this={bars} bind:offsetHeight={filterHeight}>
			<div class="view">
				{#if phone.current}<FilterSheet {...panelProps} {total} />{/if}
				<TypeSwitch {filter} compact={phone.current} onchange={changeFilter} />
				<span class="grow"></span>
				{#if total !== null && !phone.current}
					<span class="total"
						>{m.gallery_total({ count: new Intl.NumberFormat(getLocale()).format(total) })}</span
					>
				{/if}
				<Tooltip text={oldest ? m.gallery_order_to_newest() : m.gallery_order_to_oldest()} below>
					<button
						type="button"
						class="st-btn st-btn--ghost st-btn--sm order"
						aria-label={phone.current
							? oldest
								? m.gallery_order_oldest()
								: m.gallery_order_newest()
							: undefined}
						onclick={() => changeFilter({ ...filter, order: oldest ? 'newest' : 'oldest' })}
					>
						<Icon name="arrow-down-up" size={14} />
						{#if !phone.current}{oldest ? m.gallery_order_oldest() : m.gallery_order_newest()}{/if}
					</button>
				</Tooltip>
				{#if phone.current}
					<button
						type="button"
						class="st-btn st-btn--ghost st-btn--sm view-button"
						aria-label={m.gallery_view()}
						title={m.gallery_view()}
						aria-haspopup="dialog"
						onclick={() => (viewSheet = true)}
					>
						<Icon name="layout-grid" size={16} />
					</button>
				{:else}
					<ViewControls
						view={accountSettings.values}
						onchange={(change) => accountSettings.change(change)}
					/>
				{/if}
			</div>
			<ActiveFilters
				{filter}
				chips={on}
				onchange={changeFilter}
				onreset={() => changeFilter({ ...defaultFilterOf(mode.current), order: filter.order })}
			/>
		</div>
		<!-- Beside the timeline of years on the right, as the photos are. -->
		<div class="beside-scrubber"><PauseBar /></div>

		{#if unread}
			<LoadError text={unread} onretry={readMonths} />
		{:else if error}
			<p class="error" role="alert">{error}</p>
		{:else if months === null}
			<div class="loading" aria-busy="true" aria-label={m.status_loading()}>
				<Skeleton width="8rem" height="1rem" />
				<div class="skeleton-grid" style:--tile="{TILE_SIZES[view.size] ?? 160}px">
					{#each { length: 18 }, i (i)}
						<Skeleton width="100%" height="var(--tile)" radius="2px" />
					{/each}
				</div>
			</div>
		{:else if months.length === 0}
			{#if allDone}
				<EmptyState
					icon="map-pin-check"
					title={m.gallery_all_done()}
					text={m.gallery_all_done_text()}
				/>
			{:else}
				<EmptyState icon="filter" title={m.gallery_empty()} text={m.gallery_empty_text()}>
					{#if hintsContradict(filter)}
						<p class="contradict">
							<strong>{m.filter_hints_contradict()}</strong>
							{m.filter_hints_contradict_text()}
						</p>
						<button
							type="button"
							class="st-btn st-btn--sm st-btn--primary"
							onclick={() => changeFilter(resetSection('hints', filter, mode.current))}
						>
							{m.filter_reset_section({ section: sectionTitle('hints') })}
						</button>
					{/if}
					<button
						type="button"
						class="st-btn st-btn--sm"
						onclick={() => changeFilter(defaultFilterOf(mode.current))}
					>
						{m.filter_reset()}
					</button>
				</EmptyState>
			{/if}
		{:else}
			<div id="timeline" class="timeline" bind:this={timeline}>
				<div bind:clientWidth={width}>
					<!-- Re-created when the filter changes, so that no month keeps stale items. -->
					{#key query}
						{#each months as bucket (bucket.month)}
							<MonthSection
								{bucket}
								{filter}
								{width}
								{view}
								fit={accountSettings.values.gallery_tile_fit}
								{query}
								{selection}
								{nearbyMinutes}
								hints={!mode.viewing}
								onpeek={(item) => {
									tip = null;
									peek = item;
								}}
								tooltip={accountSettings.values.gallery_tooltip}
								ontip={(next) => (tip = next)}
								onitems={(month, items) => loaded.set(month, items)}
								onpick={pick}
							/>
						{/each}
					{/key}
				</div>
			</div>
			{#if timeline}
				<Scrubber {timeline} top={filterHeight} />
			{/if}
		{/if}
	</div>
</div>

{#if tip && !peek}
	<TileTooltip item={tip.item} anchor={tip.anchor} onclose={() => (tip = null)} />
{/if}

{#if viewSheet}
	<BottomSheet label={m.gallery_view()} onclose={() => (viewSheet = false)}>
		<ViewControls
			view={accountSettings.values}
			stacked
			onchange={(change) => accountSettings.change(change)}
		/>
	</BottomSheet>
{/if}

{#if peek}
	<PhotoPeek item={peek} onclose={() => (peek = null)} />
{/if}

{#if selection.size}
	<SelectionBar
		{selection}
		albumId={filter.album}
		area={gallery}
		onlocation={() => (locationOpen = true)}
	>
		{#snippet work()}
			<button
				type="button"
				class="st-btn st-btn--ghost st-btn--sm"
				title={m.photo_no_sign_mark_hint()}
				disabled={marking}
				onclick={markChosen}
			>
				<Icon name="eye-off" size={14} />
				{m.groups_photos_trash()}
			</button>
		{/snippet}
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

<style>
	/* The panel on the left, the gallery beside it; the margins cover the page padding. */
	.gallery {
		display: flex;
		align-items: flex-start;
		margin: calc(var(--space-6) * -1) calc(var(--space-6) * -1) 0;
	}
	/* The room the panel leaves (basis 0): taken from its content, the width of the thumbnails as
	   Immich sends them asked for several screens and squeezed the panel to a strip. */
	.main {
		/* On the left, room for the circle that chooses a day (in the margin, D-303) and a gap
		   from the filter panel. */
		--gutter-start: calc(var(--space-6) + var(--space-2));
		flex: 1 1 0;
		min-width: 0;
		padding-inline: var(--gutter-start) var(--space-6);
	}
	/* Over the gallery, under the header: the type and the order, then the filters on. */
	.bars {
		position: sticky;
		top: calc(var(--header-height) + var(--border-width));
		z-index: var(--z-sticky);
		margin-inline: calc(var(--gutter-start) * -1) calc(var(--space-6) * -1);
		padding-inline: var(--gutter-start) 4rem;
		border-bottom: var(--border-width) solid var(--color-border);
		background: var(--color-bg);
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
	.total {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.beside-scrubber,
	.timeline {
		/* room for the scrubber on the right */
		padding-right: 3.5rem;
	}
	.timeline {
		/* room for the bar of actions below the last photos */
		padding-bottom: 5rem;
	}
	.loading {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		padding-top: var(--space-2);
	}
	.skeleton-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, var(--tile, 160px));
		gap: 4px;
	}
	.error {
		color: var(--color-danger-text);
	}
	.contradict {
		max-width: 28rem;
		margin: 0;
		color: var(--color-warning-text, var(--color-text));
		text-align: center;
	}
	/* A phone: the filters, the type and the order in one row, the edges narrower (D-276). */
	@media (max-width: 40rem) {
		.main {
			--gutter-start: var(--space-3);
			padding-inline: var(--space-3);
		}
		.bars {
			margin-inline: calc(var(--space-3) * -1);
			padding-inline: var(--space-3);
		}
		.view {
			flex-wrap: nowrap;
		}
		.order,
		.view-button {
			min-width: 44px;
			min-height: 44px;
			justify-content: center;
		}
	}
</style>
