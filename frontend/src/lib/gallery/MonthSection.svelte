<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  One month of the timeline. Its photos are fetched and rendered only while the section is
  near the viewport; otherwise it is an empty block of the estimated height. This keeps the
  page light for libraries with tens of thousands of photos.

  Photos are chosen with the check in their corner; once one is chosen, a click on a photo
  chooses it too (Shift: everything from the photo clicked before), instead of opening it.
-->
<script lang="ts">
	import {
		getMonthAssets,
		type AssetItem,
		type GalleryFilter,
		type MonthBucket
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { Latest } from '#lib/latest.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { dateMarkText } from './dateMark.js';
	import { placeMarkText } from './placeMark.js';
	import { replaceState } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onDestroy, untrack } from 'svelte';
	import { atPhoto, type FilterQuery } from './filter.js';
	import { byDay, dayTitle, gridFor, monthHeight, monthTitle, type TileView } from './month.js';
	import { bulkNotices, photoWork } from './bulk.svelte.js';
	import { galleryChanges, type Selection } from './selection.svelte.js';
	import PhotoTile from './PhotoTile.svelte';
	import { mode } from '#lib/mode.svelte.js';
	import { hintsOf } from './tile.js';
	import { scrubbing } from './scrubbing.svelte.js';

	const NEAR_VIEWPORT = '1500px';

	let {
		bucket,
		filter,
		width,
		view,
		fit = 'cover',
		query,
		selection,
		nearbyMinutes = 15,
		hints = true,
		onitems,
		tooltip = false,
		onpick,
		onpeek,
		ontip = () => {}
	}: {
		bucket: MonthBucket;
		filter: GalleryFilter;
		width: number;
		/** The size and shape of the tiles (D-301). */
		view: TileView;
		/** The photo fills its tile, cropped, or fits in it whole. */
		fit?: 'cover' | 'contain';
		query: FilterQuery;
		/** For the tooltip of the "nearby" marker. */
		nearbyMinutes?: number;
		/** The markers of the hints on the tiles (off in the mode "view", D-254). */
		hints?: boolean;
		selection: Selection;
		/** The photos of the month, once fetched: for choosing a range across months. */
		onitems: (month: string, items: AssetItem[]) => void;
		/** Choose or unchoose the photo; `range`: everything from the photo clicked before. */
		onpick: (item: AssetItem, range: boolean) => void;
		/** Its own tooltip over a tile instead of the file name alone (a personal setting). */
		tooltip?: boolean;
		/** A long press on the tile: show it large. */
		onpeek: (item: AssetItem) => void;
		/** The mouse rests on a tile (with its place on screen), or left it (null). */
		ontip?: (tip: { item: AssetItem; anchor: DOMRect } | null) => void;
	} = $props();

	let section: HTMLElement;
	let near = $state(false);
	// The tiles are drawn: kept while near, even if the scrubber is dragged fast past them.
	let drawn = $state(false);
	let items = $state<AssetItem[] | null>(null);
	// The photos could not be fetched: said in place of them, with a retry; tried again too when
	// the month comes near the screen again.
	let failed = $state<string | null>(null);

	// Each day of the month is a group with its heading (`month.ts` sizes them the same way).
	// A month without its days (an older core) counts as one day.
	const estimatedHeight = $derived(monthHeight(bucket.days ?? [bucket.count], width, view));
	const grid = $derived(gridFor(width, view));
	const title = $derived(monthTitle(bucket.month));
	const days = $derived(items ? byDay(items) : []);
	// A marker is drawn for the exception (D-299): "has a location" only where the photos with one
	// are shown among those without.
	const locationIsRare = $derived(
		filter.show.includes('with') && filter.show.some((show) => show !== 'with')
	);

	$effect(() => {
		const observer = new IntersectionObserver(
			([entry]) => {
				near = entry.isIntersecting;
				if (!near) failed = null;
			},
			{
				rootMargin: `${NEAR_VIEWPORT} 0px`
			}
		);
		observer.observe(section);
		return () => observer.disconnect();
	});

	// Not while the scrubber flies past (D-310): fetched and drawn once it stops or slows down.
	$effect(() => {
		if (!near) drawn = false;
		else if (items && !scrubbing.fast) drawn = true;
	});

	$effect(() => {
		if (!near || items !== null || failed || scrubbing.fast || asking) return;
		fetchItems();
	});

	// Photos changed (e.g. a location saved for the chosen ones): fetch the loaded month again.
	let seenChanges = galleryChanges.count;
	$effect(() => {
		const count = galleryChanges.count;
		if (count === seenChanges) return;
		seenChanges = count;
		if (untrack(() => items) !== null) untrack(fetchItems);
	});

	const asked = new Latest();
	let asking = false;

	function fetchItems() {
		failed = null;
		asking = true;
		asked
			.run((signal) => getMonthAssets(bucket.month, filter, signal))
			.then((result) => {
				items = result;
				onitems(bucket.month, result);
			})
			.catch((error) => (failed = errorMessage(error)))
			.finally(() => (asking = false));
	}

	/** Scrolled past before its photos came: the months in view have the connections. */
	$effect(() => {
		if (near || untrack(() => items) !== null) return;
		asked.cancel();
		asking = false;
	});
	onDestroy(() => asked.cancel());

	/** While photos are being chosen, a click chooses rather than opens. */
	function onclick(event: MouseEvent, item: AssetItem) {
		if (selection.size || event.shiftKey) {
			event.preventDefault();
			onpick(item, event.shiftKey);
			return;
		}
		replaceState(resolve(`/${atPhoto(query, item.id)}`), {});
	}
</script>

<section
	bind:this={section}
	data-month={bucket.month}
	style:--columns={grid.columns}
	style:--tile-aspect={view.shape === '4:3' ? '4 / 3' : '1'}
>
	<h2>{title} <span class="count">{bucket.count}</span></h2>
	{#if drawn && items}
		<div class="days">
			{#each days as { day, items: dayItems } (day)}
				{@const chosenOfDay = dayItems.filter((item) => selection.has(item.id)).length}
				{@const allChosen = chosenOfDay === dayItems.length}
				<div class="day">
					<h3>
						<button
							type="button"
							class="day-check"
							class:choosing={selection.size > 0}
							aria-pressed={allChosen ? 'true' : chosenOfDay ? 'mixed' : 'false'}
							aria-label={m.select_day({ day: dayTitle(day) })}
							title={m.select_day_hint()}
							onclick={() => selection.setAll(dayItems, !allChosen)}
						>
							<Icon
								name={chosenOfDay && !allChosen ? 'minus' : 'check'}
								size={12}
								strokeWidth={3}
							/>
						</button>
						{dayTitle(day)} <span class="count">{dayItems.length}</span>
						{#if !mode.viewing}
							<!-- The Day on the map (D-319): an icon of its own beside the date, not the date
							     itself, which is near the check that chooses the day. -->
							<a
								class="day-open"
								href={resolve('/day/[date]', { date: day })}
								aria-label={m.day_open({ day: dayTitle(day) })}
								title={m.day_open({ day: dayTitle(day) })}
							>
								<Icon name="route" size={14} />
							</a>
						{/if}
					</h3>
					<div class="grid">
						{#each dayItems as item (item.id)}
							{@const work = photoWork(item.id)}
							{@const stack = item.stack_count && item.stack_count > 1 ? item.stack_count : 0}
							{@const marked =
								item.locked ||
								(item.has_location && locationIsRare) ||
								item.stacked ||
								!!item.date_mark ||
								!!item.place_mark}
							<!-- Bottom right, on the tiles that have something to show there. -->
							{#snippet marks()}
								{#if item.date_mark}
									<!-- Its date marked wrong or rough (D-320): no neighbor in time. -->
									<span
										class="st-tile-marker date"
										role="img"
										aria-label={dateMarkText(item.date_mark)}
										title={dateMarkText(item.date_mark)}
									>
										<Icon name="calendar" size={14} strokeWidth={2.25} />
									</span>
								{/if}
								{#if item.place_mark}
									<!-- Its place marked approximate (D-321): no reference for others. -->
									<span
										class="st-tile-marker place"
										role="img"
										aria-label={placeMarkText(item.place_mark)}
										title={placeMarkText(item.place_mark)}
									>
										<Icon name="map-pin" size={14} strokeWidth={2.25} />
									</span>
								{/if}
								{#if item.stacked}
									<!-- An Immich stack (D-312): as one photo, with how many it stands for;
									     photo by photo, each marked. -->
									{@const label = stack ? m.tile_stack({ count: stack }) : m.tile_stacked()}
									<span
										class="st-tile-marker stack"
										class:counted={stack > 0}
										role="img"
										aria-label={label}
										title={label}
									>
										<Icon name="layers" size={14} strokeWidth={2.25} />
										{#if stack}<span class="stack-count">{stack}</span>{/if}
									</span>
								{/if}
								{#if item.locked}
									<span
										class="st-tile-marker locked"
										role="img"
										aria-label={m.locked_photo()}
										title={m.locked_photo()}
									>
										<Icon name="lock" size={14} strokeWidth={2.25} />
									</span>
								{/if}
								{#if item.has_location && locationIsRare}
									<span
										class="st-tile-marker location"
										role="img"
										aria-label={m.asset_has_location()}
										title={m.asset_has_location()}
									>
										<Icon name="map-pin" size={14} strokeWidth={2.25} />
									</span>
								{/if}
							{/snippet}
							<PhotoTile
								{item}
								side={grid.tile}
								{fit}
								href={resolve(`/photo/[id]${query}`, { id: item.id })}
								chosen={selection.has(item.id)}
								choosing={selection.size > 0}
								title={tooltip ? undefined : item.file_name}
								tip={{ enabled: tooltip, ontip }}
								hints={hints ? hintsOf(item, nearbyMinutes) : []}
								checkLabel={m.select_photo({ file: item.file_name })}
								checkTitle={m.select_photo_hint()}
								onclick={(e) => onclick(e, item)}
								oncheck={(e) => onpick(item, e.shiftKey)}
								onpeek={() => onpeek(item)}
								ondrawn={() => bulkNotices.drawn(item.id)}
								state={marked ? marks : undefined}
							>
								{#snippet overlay()}
									{#if work}
										<!-- Saved with others or being turned: shown on the photo itself. -->
										<span
											class="work"
											role="img"
											aria-label={work === 'waiting'
												? m.photo_work_waiting()
												: m.photo_work_working()}
											title={work === 'waiting' ? m.photo_work_waiting() : m.photo_work_working()}
										>
											{#if work === 'waiting'}
												<Icon name="clock" size={22} />
											{:else}
												<span class="st-spin"><Icon name="loader-circle" size={22} /></span>
											{/if}
										</span>
									{/if}
								{/snippet}
							</PhotoTile>
						{/each}
					</div>
				</div>
			{/each}
		</div>
	{:else}
		<div class="placeholder" style:height="{estimatedHeight}px">
			{#if failed}
				<p class="failed" role="alert">
					{m.gallery_month_failed({ error: failed })}
					<button type="button" class="st-btn st-btn--sm" onclick={fetchItems}>
						<Icon name="refresh-cw" size={14} />
						{m.gallery_month_retry()}
					</button>
				</p>
			{/if}
		</div>
	{/if}
</section>

<style>
	section {
		margin-bottom: var(--space-6);
	}
	h2 {
		display: flex;
		align-items: baseline;
		gap: var(--space-2);
		margin: 0 0 var(--space-2);
		font-size: var(--text-md);
		font-weight: var(--weight-semibold);
	}
	.count {
		font-size: var(--text-sm);
		font-weight: var(--weight-regular);
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	/* Sizes kept in sync with `month.ts` (DAY_HEAD, DAY_GAP, GAP, `gridFor`). */
	.days {
		display: flex;
		flex-direction: column;
		gap: 12px;
	}
	.day h3 {
		position: relative;
		display: flex;
		align-items: center;
		gap: var(--space-2);
		height: 28px;
		margin: 0 0 4px;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--color-text-muted);
	}
	.day h3 .count {
		font-size: var(--text-xs);
	}
	.day-open {
		display: inline-flex;
		padding: 2px;
		border-radius: var(--radius-sm, 4px);
		color: var(--color-text-subtle);
		opacity: 0.6;
	}
	.day:hover .day-open,
	.day-open:focus-visible {
		opacity: 1;
	}
	.day-open:hover {
		color: var(--color-accent);
		background: var(--color-surface-hover);
	}
	/* Chooses the whole day (D-303): in the margin left of the heading, so that the date and the tiles
	   keep one edge; on hovering the day, and always while photos are chosen. Some of the day
	   chosen: "–"; all of it: ✓, and a click unchooses them. */
	.day-check {
		position: absolute;
		left: calc(-20px - var(--space-1));
		display: grid;
		place-items: center;
		width: 20px;
		height: 20px;
		min-height: 0;
		padding: 0;
		border: 1.5px solid var(--color-border-input);
		border-radius: 50%;
		background: var(--color-surface);
		color: transparent;
		opacity: 0;
		cursor: pointer;
		transition: opacity var(--motion-fast);
	}
	.day:hover .day-check,
	.day-check.choosing,
	.day-check:focus-visible {
		opacity: 1;
	}
	.day-check[aria-pressed='true'] {
		border-color: var(--color-accent);
		background: var(--color-accent);
		color: var(--gray-0);
	}
	.day-check[aria-pressed='mixed'] {
		border-color: var(--color-accent);
		background: var(--color-accent-subtle, var(--color-surface));
		color: var(--color-accent);
	}
	/* A phone has no margin to spare: the circle stands before the date. */
	@media (max-width: 40rem) {
		.day-check {
			position: static;
		}
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(var(--columns), minmax(0, 1fr));
		gap: 4px;
	}
	/* Over the picture of a photo being saved with others or turned. */
	.work {
		position: absolute;
		inset: 0;
		display: grid;
		place-items: center;
		border-radius: 2px;
		background: oklch(0 0 0 / 0.45);
		color: var(--gray-0);
		pointer-events: none;
	}
	.work .st-spin {
		display: inline-flex;
	}
	.location {
		color: var(--moss-600);
	}
	.date,
	.place {
		color: var(--color-warning-text);
	}
	/* An Immich stack: dark, as the count of hints ("+N"), not a hint itself. */
	.stack {
		color: var(--gray-0);
		background: oklch(0.2 0 0 / 0.72);
	}
	.stack.counted {
		display: inline-flex;
		gap: 3px;
		width: auto;
		padding: 0 6px 0 5px;
		border-radius: var(--radius-full);
		font-size: var(--text-xs);
		font-weight: var(--weight-semibold);
		font-variant-numeric: tabular-nums;
	}
	.placeholder {
		position: relative;
		border-radius: 2px;
		background: color-mix(in oklch, var(--color-skeleton) 50%, transparent);
	}
	.failed {
		position: sticky;
		top: calc(var(--header-height) + var(--space-16));
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: center;
		gap: var(--space-2);
		margin: 0;
		padding: var(--space-4);
		color: var(--color-text);
		font-size: var(--text-sm);
	}
	.locked {
		color: var(--color-warning-text);
	}
</style>
