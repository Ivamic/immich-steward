<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Actions on the photos chosen in the gallery (D-149), in a bar floating at the bottom, over the
     middle of the gallery (D-303). In the mode "work": their own location first (a location for all
     of them, the map opens; skip; "location not applicable"; `work` of the page), then putting
     them into an album (D-233), turning them in Immich (videos are left as they are), then the
     actions of the page and "⋯". In the mode "view" an album is the main action, then downloading
     the originals and opening the photo in Immich (D-311); turning and the rest are under "⋯",
     where in the mode "work" downloading and opening in Immich are too. -->
<script lang="ts">
	import AlbumPicker from '#lib/albums/AlbumPicker.svelte';
	import DateMarkDialog from './DateMarkDialog.svelte';
	import PlaceMarkDialog from './PlaceMarkDialog.svelte';
	import { takeOutOfAlbum } from '#lib/albums/albums.js';
	import {
		askDownload,
		getAlbums,
		getDownloadAllowed,
		inImmichUrl,
		originalUrl,
		rotateSelection,
		setSelectionDateMark,
		setSelectionPlaceMark,
		setSelectionReview,
		type Album,
		type AlbumList,
		type DateMark,
		type PlaceMark,
		type ReviewStatus
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { shortcutKey } from '#lib/keys.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import Tooltip from '#lib/ui/Tooltip.svelte';
	import type { Snippet } from 'svelte';
	import { bulkNotices } from './bulk.svelte.js';
	import { galleryChanged, type Selection } from './selection.svelte.js';
	import { mode } from '#lib/mode.svelte.js';

	let {
		selection,
		onlocation,
		albumId = null,
		rotation = true,
		area,
		main,
		work,
		children
	}: {
		selection: Selection;
		onlocation: () => void;
		/** The gallery shows this album: the photos can be taken out of it. */
		albumId?: string | null;
		/** The buttons that turn the photos; off where the page turns them its own way. */
		rotation?: boolean;
		/** The bar floats over the middle of this (the gallery beside its filter panel); none: the
		 * window. */
		area?: HTMLElement;
		/** The page has its own work on the locations: its actions instead of those of the gallery;
		 * a location for all and an album go under "⋯". */
		main?: Snippet;
		/** Actions of the page on the photos' own location, after "location not applicable". */
		work?: Snippet;
		/** Actions of the page, in a group of their own at the end. */
		children?: Snippet;
	} = $props();

	let busy = $state(false);
	let picking = $state(false);
	// The album the gallery shows, when the photos can be taken out of it.
	let albums = $state<AlbumList | null>(null);
	const shownAlbum = $derived<Album | null>(
		albums?.albums.find((a) => a.id === albumId && a.can_change_photos) ?? null
	);

	$effect(() => {
		if (!albumId) return;
		getAlbums()
			.then((result) => (albums = result))
			.catch(() => (albums = null));
	});
	let error = $state<string | null>(null);
	const photos = $derived(selection.size - selection.videos);
	const viewing = $derived(mode.viewing);
	// "⋯": the rest of the actions, in a list over the bar.
	let more = $state(false);
	let moreRoot: HTMLElement | undefined = $state();
	const hasMore = $derived(!viewing || rotation || !!shownAlbum);

	// Whether the key may download originals: asked once, when the bar first shows.
	let downloadable = $state<{ allowed: boolean; permission: string } | null>(null);
	$effect(() => {
		getDownloadAllowed()
			.then((answer) => (downloadable = answer))
			.catch(() => (downloadable = null));
	});
	const downloadTitle = $derived(
		downloadable && !downloadable.allowed
			? m.selection_download_not_allowed({ permission: downloadable.permission })
			: m.selection_download_hint()
	);

	/** Saved by the browser itself: a link followed, nothing held in the page. */
	function save(url: string) {
		const link = document.createElement('a');
		link.href = url;
		link.download = '';
		document.body.append(link);
		link.click();
		link.remove();
	}

	async function download() {
		more = false;
		const ids = selection.ids;
		if (ids.length === 1) return save(originalUrl(ids[0]));
		busy = true;
		error = null;
		try {
			save((await askDownload(ids)).url);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	function openInImmich() {
		more = false;
		if (selection.size === 1) window.open(inImmichUrl(selection.ids[0]), '_blank', 'noopener');
	}

	// How far the middle of the area is from the middle of the window, as it moves (the panel beside
	// it folded, the window resized). The bar stays as wide as the window lets it and moves by that.
	let shift = $state(0);
	$effect(() => {
		const element = area;
		if (!element) return;
		const place = () => {
			const box = element.getBoundingClientRect();
			shift = Math.round(box.left + box.width / 2 - document.documentElement.clientWidth / 2);
		};
		place();
		const observer = new ResizeObserver(place);
		observer.observe(element);
		window.addEventListener('resize', place);
		return () => {
			observer.disconnect();
			window.removeEventListener('resize', place);
		};
	});

	function closeMore(event: PointerEvent) {
		if (more && moreRoot && !moreRoot.contains(event.target as Node)) more = false;
	}

	async function rotate(turn: 90 | 180 | 270) {
		await act(async () => {
			// Videos go too: the core counts them, and leaves them as they are.
			const jobs = await rotateSelection(selection.ids, turn);
			const images = [...selection.items.values()].filter((item) => item.type !== 'VIDEO');
			bulkNotices.followRotation(
				jobs,
				images.map((item) => item.id),
				photos
			);
		});
	}

	/** A: the chosen photos into an album, unless a field or a window has the keys. */
	function onkeydown(event: KeyboardEvent) {
		if (more && event.key === 'Escape') {
			event.preventDefault();
			event.stopPropagation();
			more = false;
			return;
		}
		if (event.ctrlKey || event.metaKey || event.altKey || picking || busy) return;
		if ((event.target as HTMLElement).closest('input, textarea, select, dialog')) return;
		if (document.querySelector('dialog[open]')) return;
		if (shortcutKey(event) !== 'a') return;
		event.preventDefault();
		picking = true;
	}

	async function takeOut(album: Album) {
		await act(() => takeOutOfAlbum(album, selection.ids));
	}

	async function review(status: ReviewStatus) {
		await act(async () => {
			const { changed } = await setSelectionReview(selection.ids, status);
			galleryChanged();
			bulkNotices.done(
				status === 'skipped'
					? m.review_done_skipped({ count: changed })
					: m.review_done_not_applicable({ count: changed })
			);
		});
	}

	let dating = $state(false);

	async function markDate(mark: DateMark | null, fixedAt: string | null) {
		await act(async () => {
			const { changed } = await setSelectionDateMark(selection.ids, mark, fixedAt);
			galleryChanged();
			bulkNotices.done(m.date_mark_done({ count: changed }));
		});
		dating = false;
	}

	let placing = $state(false);

	async function markPlace(mark: PlaceMark | null) {
		await act(async () => {
			const { changed } = await setSelectionPlaceMark(selection.ids, mark);
			galleryChanged();
			bulkNotices.done(m.place_mark_done({ count: changed }));
		});
		placing = false;
	}

	async function act(work: () => Promise<void>) {
		busy = true;
		error = null;
		try {
			await work();
			selection.clear();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<svelte:window {onkeydown} onpointerdown={closeMore} />

{#snippet album(primary: boolean)}
	<Tooltip text={m.album_add()} keys="A">
		<button
			type="button"
			class="st-btn st-btn--sm"
			class:st-btn--primary={primary}
			class:st-btn--ghost={!primary}
			disabled={busy}
			onclick={() => (picking = true)}
		>
			<Icon name="folder-plus" size={14} />
			{m.album_add()}
		</button>
	</Tooltip>
{/snippet}

{#snippet outward(inMenu: boolean)}
	<Tooltip text={downloadTitle}>
		<button
			type="button"
			role={inMenu ? 'menuitem' : undefined}
			class="st-btn st-btn--ghost st-btn--sm"
			disabled={busy || !downloadable?.allowed}
			onclick={download}
		>
			<Icon name="download" size={14} />
			{m.selection_download()}
		</button>
	</Tooltip>
	<Tooltip text={selection.size === 1 ? m.photo_open_in_immich() : m.selection_open_one()}>
		<button
			type="button"
			role={inMenu ? 'menuitem' : undefined}
			class="st-btn st-btn--ghost st-btn--sm"
			disabled={selection.size !== 1}
			onclick={openInImmich}
		>
			<Icon name="external-link" size={14} />
			{m.photo_open_in_immich()}
		</button>
	</Tooltip>
{/snippet}

{#snippet turns()}
	<span class="turns" title={photos ? undefined : m.selection_rotate_videos_only()}>
		<Tooltip text={m.photo_turn_left()}>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				aria-label={m.photo_turn_left()}
				disabled={busy || !photos}
				onclick={() => rotate(270)}
			>
				<Icon name="rotate-ccw" />
			</button>
		</Tooltip>
		<Tooltip text={m.photo_turn_right()}>
			<button
				type="button"
				class="st-iconbtn st-iconbtn--sm"
				aria-label={m.photo_turn_right()}
				disabled={busy || !photos}
				onclick={() => rotate(90)}
			>
				<Icon name="rotate-cw" />
			</button>
		</Tooltip>
		<Tooltip text={m.selection_turn_180()}>
			<button
				type="button"
				class="st-btn st-btn--ghost st-btn--sm"
				aria-label={m.selection_turn_180()}
				disabled={busy || !photos}
				onclick={() => rotate(180)}>180°</button
			>
		</Tooltip>
	</span>
{/snippet}

<div
	class="bar"
	role="toolbar"
	aria-label={m.selection_actions()}
	style:translate={shift ? `${shift}px 0` : undefined}
	style:--shift="{Math.abs(shift)}px"
>
	<Tooltip text={m.selection_clear()} keys="Esc">
		<button
			type="button"
			class="st-iconbtn st-iconbtn--sm"
			aria-label={m.selection_clear()}
			onclick={() => selection.clear()}
		>
			<Icon name="x" />
		</button>
	</Tooltip>
	<span class="count">
		<strong>{m.selection_count({ count: selection.size })}</strong>
		{#if selection.located}<span class="meta"
				>{m.selection_located({ count: selection.located })}</span
			>{/if}
		{#if selection.videos}<span class="meta">{m.selection_videos({ count: selection.videos })}</span
			>{/if}
	</span>

	{#if viewing}
		<span class="group">{@render album(true)}{@render outward(false)}</span>
	{:else}
		{#if main}
			<span class="group">{@render main()}</span>
		{:else}
			<span class="group">
				<button
					type="button"
					class="st-btn st-btn--primary st-btn--sm"
					disabled={busy}
					onclick={onlocation}
				>
					<Icon name="map-pin" size={14} />
					{m.selection_location()}
				</button>
				<button
					type="button"
					class="st-btn st-btn--ghost st-btn--sm"
					disabled={busy}
					onclick={() => review('skipped')}
				>
					<Icon name="skip-forward" size={14} />
					{m.photo_skip()}
				</button>
				<button
					type="button"
					class="st-btn st-btn--ghost st-btn--sm"
					disabled={busy}
					onclick={() => review('not_applicable')}
				>
					<Icon name="ban" size={14} />
					{m.photo_not_applicable()}
				</button>
				{@render work?.()}
			</span>
			<span class="group">{@render album(false)}</span>
		{/if}
		{#if rotation}<span class="group">{@render turns()}</span>{/if}
	{/if}

	<!-- Actions of the page: what the photos are to other photos, to their group. -->
	{#if children}
		<span class="group">{@render children()}</span>
	{/if}
	{#if hasMore}
		<span class="group more" bind:this={moreRoot}>
			<Tooltip text={m.selection_more()}>
				<button
					type="button"
					class="st-iconbtn st-iconbtn--sm"
					aria-label={m.selection_more()}
					aria-haspopup="menu"
					aria-expanded={more}
					onclick={() => (more = !more)}
				>
					<Icon name="ellipsis" />
				</button>
			</Tooltip>
			{#if more}
				<div class="more-list" role="menu" aria-label={m.selection_more()}>
					{#if viewing && rotation}{@render turns()}{/if}
					{#if main && !viewing}
						<button
							type="button"
							role="menuitem"
							class="st-btn st-btn--ghost st-btn--sm"
							disabled={busy}
							onclick={() => {
								more = false;
								onlocation();
							}}
						>
							<Icon name="map-pin" size={14} />
							{m.selection_location()}
						</button>
						<button
							type="button"
							role="menuitem"
							class="st-btn st-btn--ghost st-btn--sm"
							disabled={busy}
							onclick={() => {
								more = false;
								picking = true;
							}}
						>
							<Icon name="folder-plus" size={14} />
							{m.album_add()}
						</button>
					{/if}
					{#if !viewing}{@render outward(true)}{/if}
					{#if !viewing}
						<button
							type="button"
							role="menuitem"
							class="st-btn st-btn--ghost st-btn--sm"
							disabled={busy}
							onclick={() => {
								more = false;
								dating = true;
							}}
						>
							<Icon name="calendar" size={14} />
							{m.date_mark_open()}
						</button>
						<button
							type="button"
							role="menuitem"
							class="st-btn st-btn--ghost st-btn--sm"
							disabled={busy}
							onclick={() => {
								more = false;
								placing = true;
							}}
						>
							<Icon name="map-pin" size={14} />
							{m.place_mark_open()}
						</button>
					{/if}
					{#if shownAlbum && albums}
						<button
							type="button"
							role="menuitem"
							class="st-btn st-btn--ghost st-btn--sm"
							disabled={busy || !albums.allowed.remove}
							title={albums.allowed.remove
								? undefined
								: m.album_cannot_remove({ permission: albums.permissions.remove })}
							onclick={() => {
								more = false;
								if (shownAlbum) takeOut(shownAlbum);
							}}
						>
							<Icon name="minus" size={14} />
							{m.album_remove({ album: shownAlbum.name })}
						</button>
					{/if}
				</div>
			{/if}
		</span>
	{/if}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
</div>

{#if dating}
	<DateMarkDialog
		mark={null}
		count={selection.size}
		{busy}
		{error}
		onsave={markDate}
		onclose={() => (dating = false)}
	/>
{/if}

{#if placing}
	<PlaceMarkDialog
		mark={null}
		count={selection.size}
		{busy}
		{error}
		onsave={markPlace}
		onclose={() => (placing = false)}
	/>
{/if}

{#if picking}
	<AlbumPicker
		ids={selection.ids}
		onclose={() => (picking = false)}
		ondone={() => selection.clear()}
	/>
{/if}

<style>
	.bar {
		position: fixed;
		inset-inline: 0;
		bottom: var(--space-4);
		z-index: var(--z-toast);
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: center;
		gap: var(--space-2) var(--space-3);
		width: fit-content;
		/* Within the window, also when moved over the middle of the gallery. */
		max-width: calc(100vw - 2rem - 2 * var(--shift, 0px));
		margin-inline: auto;
		padding: var(--space-2) var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-lg);
		background: var(--color-surface);
		box-shadow: var(--shadow-lg);
		font-size: var(--text-sm);
	}
	.more {
		position: relative;
	}
	.more-list {
		position: absolute;
		right: 0;
		bottom: calc(100% + var(--space-3));
		display: flex;
		flex-direction: column;
		align-items: stretch;
		gap: var(--space-1);
		min-width: max-content;
		padding: var(--space-2);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
		box-shadow: var(--shadow-lg);
	}
	.turns {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}
	.count {
		display: inline-flex;
		align-items: baseline;
		gap: var(--space-2);
		font-variant-numeric: tabular-nums;
	}
	.meta {
		color: var(--color-text-muted);
	}
	.group {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: center;
		gap: var(--space-1);
		max-width: 100%;
		padding-inline-start: var(--space-3);
		border-inline-start: var(--border-width) solid var(--color-border);
	}
	.error {
		flex-basis: 100%;
		margin: 0;
		text-align: center;
		color: var(--color-danger-text);
	}
</style>
