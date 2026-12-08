<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  A photo in a grid, the same wherever there is one (D-299). The kind of media is told by the
  edge of the tile, not by an icon: a video by a dark strip along the bottom with ▶ and its
  length, a Live Photo by a thin white frame inside, a panorama by dark sides, a 360° photo by
  dark sides with "360°" on the right one.
  The edge belongs to the tile, not to the picture, so it stays put whether the picture fills
  the tile or fits in it.

  Each corner has one job, and a marker is drawn only for the exception, what most photos of
  the view do not have:
    top left      the check that chooses the photo;
    top right     a problem (`problem`);
    bottom left   the hints of the modules, strongest first: up to three, then "+N";
    bottom right  a state (`state`), such as a location in a view where most have none.
  A small tile keeps only what matters: a thinner edge and the strongest hint, as the shape the
  module has on the map.

  The model leaves room for a stack (several photos as one tile) to come: it would be another
  edge and another state, with the same corners.
-->
<script lang="ts">
	import { thumbnailUrl, type AssetItem, type Turn } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import type { IconName } from '#lib/ui/icons.js';
	import type { Snippet } from 'svelte';
	import type { Action } from 'svelte/action';
	import { hoverTip, type Tip } from './hoverTip.js';
	import { longpress } from './longpress.js';
	import { durationLabel, mediaKind } from './media.js';
	import { thumbnail } from './thumbnail.js';
	import { COMPACT_BELOW, shownHints, type HintKind, type TileHint } from './tile.js';

	let {
		item,
		href,
		side = 160,
		chosen = false,
		choosing = false,
		fit = 'cover',
		turn = 0,
		title,
		tip,
		checkLabel,
		checkTitle,
		hints = [],
		onclick,
		oncheck,
		onpeek,
		ondrawn,
		problem,
		state,
		overlay,
		children
	}: {
		item: AssetItem;
		href: string;
		/** The side of the tile in px: a small one shows less. A grid of tiles at least 7 rem wide
		 * may leave it out: they are never small. */
		side?: number;
		chosen?: boolean;
		/** Some photo is chosen: every check shows. */
		choosing?: boolean;
		/** The picture fills the tile, cropped, or fits in it whole. */
		fit?: 'cover' | 'contain';
		/** The picture as it will be once turned clockwise by this many degrees. */
		turn?: Turn;
		/** The tooltip of the tile (none: its own tooltip, `tip`, shows instead). */
		title?: string;
		/** Its own tooltip over the tile (a personal setting). */
		tip?: { enabled: boolean; ontip: (tip: Tip) => void };
		/** The check (none without `oncheck`: the photo is not chosen here). */
		checkLabel?: string;
		checkTitle?: string;
		/** The hints of the modules, strongest first (`hintsOf`). */
		hints?: readonly TileHint[];
		onclick?: (event: MouseEvent) => void;
		oncheck?: (event: MouseEvent) => void;
		/** A long press: show the photo large. */
		onpeek?: () => void;
		/** The picture is drawn. */
		ondrawn?: () => void;
		/** Top right. */
		problem?: Snippet;
		/** Bottom right. */
		state?: Snippet;
		/** Over the tile, outside its link: work in progress on the photo, a button of the page. */
		overlay?: Snippet;
		/** Anything else the page puts on the tile, placed by the page. */
		children?: Snippet;
	} = $props();

	const kind = $derived(mediaKind(item));
	const compact = $derived(side < COMPACT_BELOW);
	const length = $derived(durationLabel(item.duration_s));
	const marks = $derived(shownHints(hints, side));
	const edgeLabel = $derived(
		kind === 'video'
			? length
				? m.tile_video_length({ duration: length })
				: m.asset_video()
			: kind === 'live'
				? m.tile_live()
				: kind === 'panorama'
					? m.tile_panorama()
					: kind === 'spherical'
						? m.tile_spherical()
						: ''
	);

	const ICONS: Record<HintKind, IconName> = {
		details: 'circle-check',
		similar: 'images',
		nearby: 'clock',
		geoclip: 'crosshair',
		'nearby-other': 'clock'
	};

	/** A long press only where the page shows the photo large. */
	const peek: Action<HTMLElement, (() => void) | undefined> = (node, fire) => {
		if (!fire) return;
		const pressed = longpress(node, fire);
		return { destroy: () => pressed?.destroy?.() };
	};
	const tipOff = { enabled: false, ontip: () => {} };
</script>

<div
	class="cell st-tile-cell {kind}"
	class:chosen
	class:choosing
	class:compact
	class:contain={fit === 'contain'}
>
	<!-- eslint-disable svelte/no-navigation-without-resolve -- resolved by the page -->
	<a
		class="tile st-tile"
		{href}
		{title}
		data-asset={item.id}
		data-media={kind}
		use:hoverTip={{ item, ...(tip ?? tipOff) }}
		use:peek={onpeek}
		{onclick}
	>
		<!-- eslint-enable svelte/no-navigation-without-resolve -->
		<!-- Fetched through the queue: on screen first, dropped when scrolled past (D-299). -->
		<img
			use:thumbnail={thumbnailUrl(item.id, 'thumbnail', turn, item.version)}
			alt={item.file_name}
			decoding="async"
			onload={() => ondrawn?.()}
		/>
		{#if kind !== 'photo'}
			<span class="edge" role="img" aria-label={edgeLabel}>
				{#if kind === 'video'}
					<Icon name="play" size={compact ? 7 : 10} strokeWidth={0} />
					{#if !compact && length}<span class="length">{length}</span>{/if}
				{:else if kind === 'spherical' && !compact}
					<!-- A tab on the right side, between the corners: tells it from a panorama. -->
					<span class="tab" aria-hidden="true">360°</span>
				{/if}
			</span>
		{/if}
		{#if problem}
			<span class="corner top-end">{@render problem()}</span>
		{/if}
		{#if marks.shown.length}
			<span class="corner bottom-start hints">
				{#each marks.shown as hint (hint.kind)}
					{#if compact}
						<svg
							class="shape {hint.kind}"
							viewBox="0 0 28 28"
							width="10"
							height="10"
							role="img"
							aria-label={hint.label}
						>
							<title>{hint.label}</title>
							{#if hint.kind === 'details'}
								<path d="M14 1.5 27 25.5H1Z" />
							{:else if hint.kind === 'similar'}
								<path d="M14 0.8 27.2 14 14 27.2 0.8 14Z" />
							{:else if hint.kind === 'geoclip'}
								<rect x="2.5" y="2.5" width="23" height="23" rx="5" />
							{:else}
								<circle cx="14" cy="14" r="11" />
							{/if}
						</svg>
					{:else}
						<span
							class="st-tile-marker hint {hint.kind}"
							role="img"
							aria-label={hint.label}
							title={hint.label}
						>
							<Icon name={ICONS[hint.kind]} size={14} strokeWidth={2.25} />
						</span>
					{/if}
				{/each}
				{#if marks.more}
					<span
						class="st-tile-marker more"
						role="img"
						aria-label={m.tile_more_hints({ count: marks.more })}
						title={m.tile_more_hints({ count: marks.more })}>+{marks.more}</span
					>
				{/if}
			</span>
		{/if}
		{#if state}
			<span class="corner bottom-end">{@render state()}</span>
		{/if}
		{@render children?.()}
		<span class="frame" aria-hidden="true"></span>
	</a>
	{@render overlay?.()}
	{#if oncheck}
		<button
			type="button"
			class="st-tile-check"
			aria-pressed={chosen}
			aria-label={checkLabel}
			title={checkTitle ?? checkLabel}
			onclick={oncheck}
		>
			<Icon name="check" size={14} strokeWidth={3} />
		</button>
	{/if}
</div>

<style>
	.cell {
		/* The grid sets the width; the shape of the tile is the view's (square for now). */
		aspect-ratio: var(--tile-aspect, 1);
		/* The height of the edge along the bottom, which the markers there stand above. */
		--edge: 0px;
		--edge-dark: oklch(0.2 0 0);
	}
	.cell.video {
		--edge: 20px;
	}
	.cell.video.compact {
		--edge: 9px;
	}
	.tile {
		position: relative;
		display: block;
		/* A long press shows the photo large: no system menu or text selection on touch screens. */
		-webkit-touch-callout: none;
		user-select: none;
		width: 100%;
		height: 100%;
		overflow: hidden;
		border-radius: 2px;
		background: var(--color-skeleton);
		outline: none;
	}
	img {
		display: block;
		width: 100%;
		height: 100%;
		object-fit: cover;
		opacity: 0;
		transition:
			opacity var(--motion-base) var(--ease-out),
			transform var(--motion-fast) var(--ease-out);
	}
	.contain img {
		object-fit: contain;
	}
	img:global(.loaded) {
		opacity: 1;
	}
	.tile:hover img {
		transform: scale(1.02);
	}

	/* The edge: over the picture, at the sides of the tile. */
	.edge {
		position: absolute;
		pointer-events: none;
	}
	.video .edge {
		inset: auto 0 0 0;
		display: flex;
		align-items: center;
		justify-content: space-between;
		height: var(--edge);
		padding: 0 7px;
		background: var(--edge-dark);
		color: var(--gray-0);
		font-family: var(--font-mono);
		font-size: var(--text-xs);
		font-variant-numeric: tabular-nums;
		line-height: 1;
	}
	.video.compact .edge {
		padding: 0 3px;
	}
	.video .edge :global(svg) {
		fill: currentColor;
	}
	/* White inside, a dark line around it: seen on snow as on night photos. */
	.live .edge {
		inset: 0;
		border-radius: inherit;
		box-shadow:
			inset 0 0 0 2px var(--gray-0),
			inset 0 0 0 3px oklch(0 0 0 / 0.35);
	}
	.compact.live .edge {
		box-shadow:
			inset 0 0 0 1.5px var(--gray-0),
			inset 0 0 0 2.5px oklch(0 0 0 / 0.35);
	}
	.panorama .edge,
	.spherical .edge {
		inset: 0;
		border-inline: 4px solid var(--edge-dark);
	}
	.spherical .tab {
		position: absolute;
		top: 50%;
		right: -4px;
		padding: 2px 4px 2px 5px;
		border-radius: 4px 0 0 4px;
		background: var(--edge-dark);
		color: var(--gray-0);
		font-family: var(--font-mono);
		font-size: 10px;
		line-height: 1;
		transform: translateY(-50%);
	}
	.compact.panorama .edge,
	.compact.spherical .edge {
		border-inline-width: 3px;
	}

	.corner {
		position: absolute;
		display: flex;
		gap: 3px;
	}
	.top-end {
		top: 6px;
		right: 6px;
	}
	.bottom-start {
		left: 6px;
		bottom: calc(var(--edge) + 6px);
	}
	.bottom-end {
		right: 6px;
		bottom: calc(var(--edge) + 6px);
	}
	.compact .corner {
		gap: 2px;
	}
	.compact .top-end {
		top: 3px;
		right: 3px;
	}
	.compact .bottom-start {
		left: 3px;
		bottom: calc(var(--edge) + 3px);
	}
	.compact .bottom-end {
		right: 3px;
		bottom: calc(var(--edge) + 3px);
	}

	/* The colors of the hints, as on the map (`st-tile-marker`, tile.css). */
	.hint.geoclip {
		background: var(--module-2);
		color: var(--module-2-on);
	}
	.hint.similar {
		background: var(--module-3);
		color: var(--module-3-on);
	}
	.hint.details {
		background: var(--module-5);
		color: var(--module-5-on);
	}
	.hint.nearby {
		background: var(--module-1);
		color: var(--module-1-on);
	}
	/* Another camera: the weaker hint, outlined. */
	.hint.nearby-other {
		background: var(--gray-0);
		color: var(--module-1);
		box-shadow:
			inset 0 0 0 1.5px var(--module-1),
			var(--shadow-badge);
	}
	.more {
		width: auto;
		min-width: 22px;
		padding: 0 5px;
		border-radius: var(--radius-full);
		background: oklch(0.2 0 0 / 0.72);
		color: var(--gray-0);
		font-size: var(--text-xs);
		font-weight: var(--weight-semibold);
		font-variant-numeric: tabular-nums;
	}
	.shape {
		display: block;
		overflow: visible;
		stroke: var(--gray-0);
		stroke-width: 4;
		stroke-linejoin: round;
		filter: drop-shadow(0 1px 1px oklch(0 0 0 / 0.5));
	}
	.shape.geoclip {
		fill: var(--module-2);
	}
	.shape.similar {
		fill: var(--module-3);
	}
	.shape.details {
		fill: var(--module-5);
	}
	.shape.nearby {
		fill: var(--module-1);
	}
	.shape.nearby-other {
		fill: var(--gray-0);
		stroke: var(--module-1);
		stroke-width: 6;
	}

	/* On top of the edge and the markers: the focus ring and the frame of a chosen photo. */
	.frame {
		position: absolute;
		inset: 0;
		border-radius: inherit;
		pointer-events: none;
	}
	.tile:focus-visible .frame {
		box-shadow:
			inset 0 0 0 3px var(--color-focus),
			inset 0 0 0 5px var(--color-bg);
	}
	.chosen .frame {
		box-shadow: inset 0 0 0 3px var(--color-accent);
	}
	.compact :global(.st-tile-check) {
		top: 3px;
		left: 3px;
		width: 18px;
		height: 18px;
	}
</style>
