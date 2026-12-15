<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The account's own photos near the point of the photo card (D-318): those with a location
     within the radius, nearest first, compared with the photo point by point on a worker a
     batch at a time (the radius and the batch are the account's settings).
     The other view of the place beside the street-level images (`StreetStrip`), in the same row
     and strip; nothing leaves the server. A click shows the pair with the points both show, and
     can put the point where the other photo was taken. -->
<script lang="ts">
	import { resolve } from '$app/paths';
	import {
		compareNearby,
		getNearby,
		maskUrl,
		thumbnailUrl,
		type NearbyPhoto,
		type NearbyPhotos
	} from '#lib/api.js';
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import { metersBetween, type LatLon } from '#lib/coords.js';
	import { errorMessage } from '#lib/errors.js';
	import type { StreetMark } from '#lib/map/markers.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import PairView from '#lib/ui/PairView.svelte';
	import type { Snippet } from 'svelte';

	let {
		assetId,
		point,
		photo,
		withoutPartners = false,
		active = $bindable(null),
		// eslint-disable-next-line no-useless-assignment -- bound: the map of the card reads it
		marks = $bindable([]),
		onpick,
		switcher
	}: {
		/** The photo of the card; null: none yet. */
		assetId: string | null;
		/** Where to look: the picked point, else the location of the photo. */
		point: LatLon | null;
		/** The photo of the card as shown there, beside the other photo opened large. */
		photo: string | null;
		/** The photos of partners are left out for this photo (D-269). */
		withoutPartners?: boolean;
		/** The photo picked ("own:<id>"), also on the map. */
		active?: string | null;
		/** The photos as the map shows them. */
		marks?: StreetMark[];
		/** "Put the point here": where the other photo was taken. */
		onpick: (point: LatLon) => void;
		/** What shows or hides the photos, at the start of the row (`PlaceLookups`). */
		switcher: Snippet;
	} = $props();

	// Asked once the point stopped moving for this long.
	const WAIT_MS = 600;
	const POLL_MS = 2500;
	// Points that fit one scene: from the lower number the other photo may show the place; from
	// the setting (`confirmed`) it does.
	const MAYBE = 50;

	accountSettings.load();
	const shown = $derived(accountSettings.values.nearby_shown);
	let found = $state.raw<NearbyPhotos | null>(null);
	let loading = $state(false);
	let error = $state<string | null>(null);
	let opened = $state<NearbyPhoto | null>(null);
	// The latest search: an answer to an older one is dropped.
	let asked = 0;
	// Asked to compare, by the photo and the point: asked once more if the worker was busy with
	// another comparison of the photo and some of these were left.
	let requested = $state<{ ids: string[]; again: boolean } | null>(null);
	const meters = new Intl.NumberFormat(getLocale(), { maximumFractionDigits: 0 });
	const dates = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium' });

	const key = (p: NearbyPhoto) => `own:${p.asset_id}`;
	const pointKey = $derived(point ? `${point.lat},${point.lon}` : '');

	$effect(() => {
		void pointKey;
		const id = assetId;
		const at = point;
		const partnersOut = withoutPartners;
		requested = null;
		if (!shown || !id || !at) {
			found = null;
			loading = false;
			return;
		}
		const search = ++asked;
		loading = true;
		const timer = setTimeout(() => {
			getNearby(id, at, partnersOut)
				.then((answer) => {
					if (search !== asked) return;
					found = answer;
					error = null;
				})
				.catch((e) => {
					if (search === asked) error = errorMessage(e);
				})
				.finally(() => {
					if (search === asked) loading = false;
				});
		}, WAIT_MS);
		return () => clearTimeout(timer);
	});

	// The comparison asked for here, while a worker is at it. One of the photo queued by itself
	// in the background does not hold the button: a press joins it, or follows it.
	const busy = $derived(found?.status === 'queued' || found?.status === 'running');
	const comparing = $derived(requested !== null && busy);

	// Asked again while a worker is at it; each answer starts the next wait.
	$effect(() => {
		const id = assetId;
		const at = point;
		if (!id || !at || !comparing) return;
		void found;
		const search = asked;
		const timer = setTimeout(async () => {
			try {
				const answer = await getNearby(id, at, withoutPartners);
				if (search === asked) found = answer;
			} catch (e) {
				error = errorMessage(e);
			}
		}, POLL_MS);
		return () => clearTimeout(timer);
	});

	const photos = $derived(found?.photos ?? []);
	// Not compared yet, or with other masks than now (shown with the old answer meanwhile).
	const toCompare = (p: NearbyPhoto) => p.details === null || p.recheck;
	const fresh = $derived(photos.filter(toCompare));
	const sure = (p: NearbyPhoto) => p.confirmed;
	const maybe = (p: NearbyPhoto) => !p.confirmed && (p.details ?? 0) >= MAYBE;

	// A comparison already going on for the photo leaves the new ones out: they are asked for
	// once more when it is done.
	$effect(() => {
		const r = requested;
		if (!r || r.again || found?.status !== 'done') return;
		const left = photos.filter((p) => toCompare(p) && r.ids.includes(p.asset_id));
		if (left.length) void startCompare(true);
	});

	async function startCompare(again = false) {
		const id = assetId;
		const at = point;
		if (!id || !at || !fresh.length) return;
		const ids = fresh.map((p) => p.asset_id);
		try {
			const search = asked;
			const answer = await compareNearby(id, at, withoutPartners);
			if (search !== asked) return;
			found = answer;
			requested = { ids, again };
			error = null;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	// Compared: those showing the very place first, then by the points; else as the core gave
	// them (nearest first).
	const ordered = $derived(
		[...photos].sort(
			(a, b) =>
				Number(sure(b)) - Number(sure(a)) ||
				(b.details !== null && b.details >= MAYBE ? b.details : 0) -
					(a.details !== null && a.details >= MAYBE ? a.details : 0)
		)
	);
	const sureCount = $derived(photos.filter(sure).length);
	const maybeCount = $derived(photos.filter(maybe).length);
	const anyCompared = $derived(photos.some((p) => p.details !== null));
	const anyMatch = $derived(sureCount + maybeCount > 0);
	const level = (p: NearbyPhoto): 0 | 1 | 2 => (sure(p) ? 2 : maybe(p) ? 1 : 0);
	// Where the photos not alike by the look begin (after the alike, unless nothing matched
	// among those): marked in the strip.
	const unlikeFrom = $derived(ordered.findIndex((p) => !p.alike && level(p) === 0));

	$effect(() => {
		marks = shown
			? photos.map((p) => ({
					key: key(p),
					lat: p.latitude,
					lon: p.longitude,
					heading: null,
					pano: false,
					active: key(p) === active,
					match: level(p),
					faded: anyMatch && level(p) === 0
				}))
			: [];
	});

	// Picked on the map: the strip scrolls to it.
	$effect(() => {
		if (active) {
			document
				.getElementById(`nearby-${active}`)
				?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
		}
	});

	$effect(() => {
		if (!shown) {
			active = null;
			opened = null;
		}
	});

	function open(p: NearbyPhoto) {
		active = key(p);
		opened = p;
	}

	const openedIndex = $derived(opened ? ordered.findIndex((p) => key(p) === key(opened!)) : -1);

	function step(by: number) {
		if (openedIndex < 0 || !ordered.length) return;
		open(ordered[(openedIndex + by + ordered.length) % ordered.length]);
	}

	function onkeydown(event: KeyboardEvent) {
		if (!opened) return;
		if (event.key === 'ArrowRight') step(1);
		else if (event.key === 'ArrowLeft') step(-1);
		else return;
		event.preventDefault();
	}

	function pickHere(p: NearbyPhoto) {
		onpick({ lat: p.latitude, lon: p.longitude });
		opened = null;
	}

	const distanceOf = (p: NearbyPhoto) =>
		point ? metersBetween(point, { lat: p.latitude, lon: p.longitude }) : p.distance_m;
	const radius = $derived(found?.radius_m ?? 250);
	const describe = (p: NearbyPhoto) =>
		[
			p.file_name,
			dates.format(new Date(p.local_taken_at)),
			m.street_distance({ meters: meters.format(distanceOf(p)) }),
			p.partner ? m.neighbor_partner({ name: p.partner }) : null,
			p.locked ? m.locked_photo() : null
		]
			.filter(Boolean)
			.join(' · ');
</script>

<section class="nearby">
	<div class="head">
		{@render switcher()}
		{#if shown && assetId && photos.length}
			<button
				type="button"
				class="st-btn st-btn--sm st-btn--secondary"
				disabled={comparing || !fresh.length}
				title={fresh.length ? m.nearby_compare_hint() : m.nearby_compare_all_done()}
				onclick={() => startCompare()}
			>
				<Icon name="scan-search" size={14} />
				{anyCompared && fresh.length
					? m.nearby_compare_more({ count: fresh.length })
					: m.nearby_compare()}
			</button>
		{/if}
		{#if shown}
			<span class="status" role="status">
				{#if !point}
					{m.nearby_no_point()}
				{:else if photos.length}
					{m.nearby_found({ count: found?.total ?? photos.length, radius: meters.format(radius) })}
					{#if found?.left}
						<span>{m.nearby_left({ count: found.left })}</span>
					{/if}
				{:else if loading || !found}
					{m.nearby_loading()}
				{:else}
					{m.nearby_none({ radius: meters.format(radius) })}
				{/if}
				{#if comparing}
					<span>{found?.workers ? m.nearby_comparing() : m.nearby_compare_no_worker()}</span>
				{:else if requested && found?.status === 'failed'}
					<span class="problem">{m.nearby_compare_failed()}</span>
				{:else if anyCompared}
					<span>{m.nearby_compare_done({ sure: sureCount, maybe: maybeCount })}</span>
				{/if}
			</span>
		{/if}
	</div>
	{#if error}
		<p class="error" role="alert">{error}</p>
	{/if}
	{#if shown && point}
		<ul class="st-strip" class:loading class:empty={!photos.length}>
			{#each ordered as p, i (key(p))}
				{#if i > 0 && i === unlikeFrom}
					<li class="st-strip-divider">{m.nearby_unlike()}</li>
				{/if}
				<li>
					<button
						type="button"
						id="nearby-{key(p)}"
						class="st-strip-shot"
						class:active={active === key(p)}
						class:sure={sure(p)}
						class:maybe={maybe(p)}
						title={describe(p)}
						onclick={() => open(p)}
						onmouseenter={() => (active = key(p))}
					>
						<img
							src={thumbnailUrl(p.asset_id, 'thumbnail', 0, p.version)}
							alt={p.file_name}
							loading="lazy"
						/>
						{#if sure(p)}
							<span class="st-strip-mark sure"
								>{m.street_match_sure({ count: p.details ?? 0 })}</span
							>
						{:else if maybe(p)}
							<span class="st-strip-mark maybe">{m.street_match_maybe()}</span>
						{/if}
						<span class="st-strip-meta">
							{#if p.partner}<Icon name="users" size={12} />{/if}
							{#if p.locked}<Icon name="lock" size={12} />{/if}
							{m.street_distance({ meters: meters.format(distanceOf(p)) })}
						</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<svelte:window {onkeydown} />

{#if opened}
	{@const p = opened}
	<Dialog title={p.file_name} icon="images" full onclose={() => (opened = null)}>
		{#if photo}
			<PairView
				first={{
					src: assetId ? thumbnailUrl(assetId, 'preview') : photo,
					alt: m.street_your_photo(),
					caption: m.street_your_photo(),
					// Where the people and animals are, however the pair was compared: the note says.
					mask: assetId ? maskUrl(assetId) : null
				}}
				second={{
					src: thumbnailUrl(p.asset_id, 'preview', 0, p.version),
					alt: m.nearby_photo_alt(),
					caption: describe(p),
					mask: maskUrl(p.asset_id)
				}}
				lines={p.details !== null ? p.lines : []}
			>
				{#snippet note()}
					{#if p.details !== null}
						{m.street_match_note({ count: p.details })}
						{#if p.masked}
							{m.details_dialog_masked()}
						{:else if p.masked === null}
							{m.details_dialog_unmasked()}
						{/if}
					{:else if p.similarity !== null}
						{m.street_similarity({ percent: Math.round(Math.max(0, p.similarity) * 100) })}
					{/if}
				{/snippet}
			</PairView>
		{/if}
		{#snippet footer()}
			<span class="stepper">
				<button
					type="button"
					class="st-iconbtn"
					aria-label={m.nearby_previous()}
					title={m.nearby_previous()}
					disabled={ordered.length < 2}
					onclick={() => step(-1)}
				>
					<Icon name="chevron-left" />
				</button>
				<span class="count">{openedIndex + 1} / {ordered.length}</span>
				<button
					type="button"
					class="st-iconbtn"
					aria-label={m.nearby_next()}
					title={m.nearby_next()}
					disabled={ordered.length < 2}
					onclick={() => step(1)}
				>
					<Icon name="chevron-right" />
				</button>
			</span>
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (opened = null)}>
				{m.street_close()}
			</button>
			{#if !p.partner}
				<a
					class="st-btn st-btn--secondary"
					href={resolve('/photo/[id]', { id: p.asset_id })}
					onclick={() => (opened = null)}
				>
					<Icon name="image" size={16} />
					{m.nearby_open()}
				</a>
			{/if}
			<button type="button" class="st-btn st-btn--primary" onclick={() => pickHere(p)}>
				<Icon name="map-pin" size={16} />
				{m.street_pick_here()}
			</button>
		{/snippet}
	</Dialog>
{/if}

<style>
	.nearby {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		margin-top: var(--space-2);
	}
	.head {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.status {
		display: inline-flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	.problem {
		color: var(--color-warning-text, var(--color-text-muted));
	}
	.error {
		margin: 0;
		color: var(--color-danger-text);
	}
	.stepper {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		margin-right: auto;
	}
	.count {
		font-size: var(--text-sm);
		font-variant-numeric: tabular-nums;
		color: var(--color-text-muted);
	}
</style>
