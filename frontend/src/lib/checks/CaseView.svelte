<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- A camera that seems to have jumped between two places (D-361): both on the map, the photos in
     the order of time with the letter of their place. Which one is wrong is not said (D-218): the
     user puts photos at the other place, looks at them on the Day, or says that all is right. -->
<script lang="ts">
	import {
		getPlaceCase,
		movePlaces,
		setPlacesOk,
		undoSelectionLocation,
		type AssetItem,
		type CasePhoto,
		type MapConfig,
		type PlaceCase
	} from '#lib/api.js';
	import { fromQuery } from '#lib/backTo.js';
	import { handOver } from '#lib/day/handover.js';
	import { errorMessage } from '#lib/errors.js';
	import { bulkNotices } from '#lib/gallery/bulk.svelte.js';
	import PhotoPeek from '#lib/gallery/PhotoPeek.svelte';
	import PhotoTile from '#lib/gallery/PhotoTile.svelte';
	import SelectionBar from '#lib/gallery/SelectionBar.svelte';
	import SelectionLocation from '#lib/gallery/SelectionLocation.svelte';
	import { galleryChanged, Selection } from '#lib/gallery/selection.svelte.js';
	import MapView from '#lib/map/MapView.svelte';
	import { resolvedColor } from '#lib/map/modulePalette.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { formatDistance } from '#lib/suggestions/format.js';
	import { theme } from '#lib/theme.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import CaseScale from './CaseScale.svelte';
	import { placeName, reason, SIDES, targets } from './checks.js';

	let {
		of,
		mapConfig,
		onchange
	}: {
		of: PlaceCase;
		mapConfig: MapConfig | null;
		/** The case was answered: the list again. */
		onchange: () => void;
	} = $props();

	let photos = $state.raw<CasePhoto[]>([]);
	let error = $state<string | null>(null);
	let busy = $state(false);
	let locating = $state(false);
	let peek = $state<AssetItem | null>(null);
	let mapView = $state<MapView>();
	const selection = new Selection();
	const chosen = $derived(new Set(selection.ids));
	const items = $derived(photos.map((p) => p.item));
	const day = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'long', timeZone: 'UTC' });
	const time = new Intl.DateTimeFormat(getLocale(), { timeStyle: 'medium', timeZone: 'UTC' });
	const local = (at: string) => new Date(`${at.slice(0, 19)}Z`);

	function load() {
		error = null;
		getPlaceCase(of.id)
			.then((found) => {
				photos = found.photos;
				// Those no longer here are not chosen either.
				const here = new Set(found.photos.map((p) => p.item.id));
				for (const id of selection.ids) if (!here.has(id)) selection.items.delete(id);
			})
			.catch((e) => (error = errorMessage(e)));
	}
	// Read again with the list: `of` is a new object then.
	$effect(() => {
		void of;
		load();
	});

	const places = $derived(
		of.sides.map((side, i) => ({
			lat: side.latitude,
			lon: side.longitude,
			letter: SIDES[i].letter(),
			label: `${m.checks_place({ side: SIDES[i].letter() })}: ${placeName(side)}`,
			color: SIDES[i].color,
			on: SIDES[i].on
		}))
	);
	const ways = $derived.by(() => {
		void theme.resolved;
		return [{ id: of.id, color: resolvedColor('var(--color-danger)'), points: places }];
	});
	let shown = false;
	function fit() {
		if (shown || !mapView) return;
		shown = true;
		mapView.fitTo(places);
	}

	async function act(work: () => Promise<void>) {
		if (busy) return;
		busy = true;
		error = null;
		try {
			await work();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	const answer = (ok: boolean) =>
		act(async () => {
			const ids = items.map((i) => i.id);
			await setPlacesOk(ids, ok);
			bulkNotices.undoable(ok ? m.checks_ok_done() : m.checks_ok_undone(), [], async () => {
				await setPlacesOk(ids, !ok);
				onchange();
				return ok ? m.checks_ok_undone() : m.checks_ok_done();
			});
			onchange();
		});

	const put = (side: number) =>
		act(async () => {
			const moved = photos.filter((p) => chosen.has(p.item.id) && p.side !== side);
			const there = photos.filter((p) => p.side === side);
			try {
				const written = await movePlaces(
					moved.map((p) => p.item.id),
					there.map((p) => p.item.id)
				);
				const batch = written.batch_id;
				selection.clear();
				if (batch)
					bulkNotices.undoable(
						m.checks_put_done({ side: SIDES[side].letter(), count: written.written }),
						[],
						async () => {
							const { undone, changed } = await undoSelectionLocation([batch]);
							galleryChanged();
							return changed
								? m.save_kept({ count: changed })
								: m.checks_put_undone({ count: undone });
						}
					);
			} finally {
				// The page reads the list again; some may be written also when it stopped half way.
				galleryChanged();
			}
		});

	/** The chosen photos on the Day, checked there: with what else was taken that day. */
	function toDay() {
		const first = items.find((i) => chosen.has(i.id));
		if (!first) return;
		const date = first.local_taken_at.slice(0, 10);
		handOver(date, selection.ids);
		goto(resolve('/day/[date]', { date }));
	}

	function clickTile(event: MouseEvent, item: AssetItem) {
		if (event.shiftKey && selection.anchor) {
			event.preventDefault();
			selection.extend(item, items);
		} else if (selection.size > 0 || event.ctrlKey || event.metaKey) {
			event.preventDefault();
			selection.toggle(item);
		}
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape' || !selection.size || locating || peek) return;
		event.preventDefault();
		selection.clear();
	}
</script>

<svelte:window {onkeydown} />

<div class="head">
	<div>
		<h2>{day.format(local(of.first_at))} · {of.camera}</h2>
		<p class="muted">{reason(of)}. {m.checks_you_decide()}</p>
	</div>
	<button
		type="button"
		class="st-btn st-btn--secondary"
		disabled={busy || !photos.length}
		title={of.ok ? undefined : m.checks_ok_hint()}
		onclick={() => answer(!of.ok)}
	>
		<Icon name={of.ok ? 'undo-2' : 'check'} size={16} />
		{of.ok ? m.checks_ok_undo() : m.checks_ok()}
	</button>
</div>

{#if error}<LoadError text={error} onretry={load} />{/if}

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
			scrollingPage
			{places}
			{ways}
			onview={fit}
		/>
	{/if}
</div>

<div class="sides">
	{#each of.sides as side, i (i)}
		<div class="side">
			<span class="letter" style:background={SIDES[i].color} style:color={SIDES[i].on}
				>{SIDES[i].letter()}</span
			>
			<div>
				<strong>{placeName(side)}</strong>
				<p class="muted">{m.groups_photos({ count: side.photos })}</p>
			</div>
			<button
				type="button"
				class="st-btn st-btn--secondary st-btn--sm"
				disabled={!photos.length}
				onclick={() => {
					selection.clear();
					selection.setAll(
						photos.filter((p) => p.side === i).map((p) => p.item),
						true
					);
				}}
			>
				{m.checks_choose_side({ side: SIDES[i].letter() })}
			</button>
		</div>
	{/each}
</div>

{#if photos.length}
	<CaseScale {photos} {chosen} label={`${reason(of)}, ${formatDistance(of.distance_m)}`} />
	<div class="st-tile-grid" class:choosing={selection.size}>
		{#each photos as photo (photo.item.id)}
			{@const letter = SIDES[photo.side].letter()}
			<PhotoTile
				item={photo.item}
				href={resolve(`/photo/[id]${fromQuery(`checks:${of.id}`)}`, { id: photo.item.id })}
				chosen={chosen.has(photo.item.id)}
				choosing={selection.size > 0}
				title={photo.item.file_name}
				checkLabel={m.groups_choose_photo()}
				onclick={(event) => clickTile(event, photo.item)}
				oncheck={() => selection.toggle(photo.item)}
				onpeek={() => (peek = photo.item)}
			>
				{#snippet problem()}
					<span
						class="letter"
						role="img"
						aria-label={m.checks_place({ side: letter })}
						style:background={SIDES[photo.side].color}
						style:color={SIDES[photo.side].on}>{letter}</span
					>
				{/snippet}
				{#snippet state()}
					<time datetime={photo.item.local_taken_at}
						>{time.format(local(photo.item.local_taken_at))}</time
					>
				{/snippet}
			</PhotoTile>
		{/each}
	</div>
{/if}

{#if peek}<PhotoPeek item={peek} onclose={() => (peek = null)} />{/if}

{#if selection.size}
	<SelectionBar {selection} rotation={false} onlocation={() => (locating = true)}>
		{#snippet main()}
			{#each targets(photos, chosen) as side (side)}
				<button
					type="button"
					class="st-btn st-btn--primary st-btn--sm"
					disabled={busy}
					title={m.checks_put_hint({ side: SIDES[side].letter() })}
					onclick={() => put(side)}
				>
					<Icon name="map-pin-check" size={14} />
					{m.checks_put({ side: SIDES[side].letter() })}
				</button>
			{/each}
			<button type="button" class="st-btn st-btn--ghost st-btn--sm" disabled={busy} onclick={toDay}>
				<Icon name="calendar" size={14} />
				{m.checks_to_day()}
			</button>
		{/snippet}
	</SelectionBar>
{/if}
{#if locating}
	<SelectionLocation
		items={[...selection.items.values()]}
		onsaved={() => {
			locating = false;
			selection.clear();
		}}
		onclose={() => (locating = false)}
	/>
{/if}

<style>
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-2) var(--space-4);
	}
	h2 {
		margin: 0;
		font-size: var(--text-lg);
	}
	p {
		margin: 0;
	}
	.muted {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.map {
		position: relative;
		height: 20rem;
		overflow: hidden;
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
	}
	/* The map is lower here than anywhere else: within its frame, under its own bar. */
	.map :global(.map) {
		min-height: 0;
	}
	.sides {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr));
		gap: var(--space-3);
	}
	.side {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	.side > div {
		flex: 1;
		min-width: 0;
	}
	.side .st-btn {
		flex: none;
	}
	.letter {
		display: inline-grid;
		flex: none;
		place-items: center;
		width: 1.375rem;
		height: 1.375rem;
		border-radius: 50%;
		font-size: var(--text-xs);
		font-weight: var(--weight-bold);
	}
	time {
		padding: 1px var(--space-1-5);
		border-radius: var(--radius-xs);
		background: oklch(0 0 0 / 0.62);
		color: var(--gray-0);
		font-size: var(--text-xs);
		font-variant-numeric: tabular-nums;
	}
	/* Room for the bar of the chosen photos at the bottom. */
	.choosing {
		margin-bottom: var(--space-16);
	}
	@media (max-width: 40rem) {
		.map {
			height: 14rem;
		}
		.sides {
			grid-template-columns: minmax(0, 1fr);
		}
	}
</style>
