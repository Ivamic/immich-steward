<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The suggestions of the photo chosen on the Day, small: the strong ones only, as the card has
  them (the weak are left out), numbered as on the map, each with how far it is from the ways of
  the cameras that day, the photo it rests on, and "Here" (a key: its number) to put the place
  there as a draft. The rest of the card (running modules, the weak, the cameras) stays there.
-->
<script lang="ts">
	import { thumbnailUrl, type Candidate, type NeighborEvidence } from '#lib/api.js';
	import { moduleColor, moduleOnColor } from '#lib/map/modulePalette.js';
	import { m } from '#lib/paraglide/messages.js';
	import {
		candidateLabel,
		formatDistance,
		moduleName,
		type Numbered
	} from '#lib/suggestions/format.js';
	import type { Highlight } from '#lib/suggestions/highlight.js';
	import Kbd from '#lib/ui/Kbd.svelte';

	let {
		items,
		loading = false,
		highlight = null,
		onhighlight,
		distance,
		onplace,
		onlocate,
		onpeek
	}: {
		items: Numbered[];
		loading?: boolean;
		highlight?: Highlight | null;
		onhighlight: (highlight: Highlight | null) => void;
		/** From the ways of the cameras, in meters; null without one. */
		distance: (candidate: Candidate) => number | null;
		onplace: (candidate: Candidate) => void;
		onlocate: (candidate: Candidate) => void;
		onpeek: (photo: NeighborEvidence) => void;
	} = $props();

	const SHOWN = 4;
	let all = $state(false);
	const listed = $derived(all ? items : items.slice(0, SHOWN));
	const lit = (item: Numbered) =>
		highlight?.module === item.module.key && highlight.rank === item.candidate.rank;
	const photoOf = (c: Candidate) => c.evidence.neighbors?.find((n) => !n.locked) ?? null;
</script>

{#if loading && !items.length}
	<p class="muted">{m.day_suggestions_loading()}</p>
{:else if items.length}
	<section class="suggestions" aria-label={m.day_suggestions()}>
		<h3>{m.day_suggestions()}</h3>
		<ol>
			{#each listed as item (`${item.module.key}:${item.candidate.rank}`)}
				{@const c = item.candidate}
				{@const away = distance(c)}
				{@const photo = photoOf(c)}
				<li
					class="st-cand"
					style:--_c={moduleColor(item.module.module, item.module.color)}
					data-state={lit(item) ? 'highlight' : undefined}
					onmouseenter={() => onhighlight({ module: item.module.key, rank: c.rank, from: 'list' })}
					onmouseleave={() => onhighlight(null)}
				>
					<span
						class="rank shape-{item.module.shape}"
						style:background={moduleColor(item.module.module, item.module.color)}
						style:color={moduleOnColor(item.module.module)}
						title={moduleName(item.module.module)}>{item.number}</span
					>
					<div class="st-cand__body">
						<button
							type="button"
							class="label"
							title={m.day_suggestion_locate()}
							onclick={() => onlocate(c)}>{candidateLabel(c)}</button
						>
						<span class="meta">
							{#if away !== null}
								<span class:far={away > 20_000}
									>{m.day_suggestion_away({ distance: formatDistance(away) })}</span
								>
							{/if}
							{#if c.radius_m}<span>±{formatDistance(c.radius_m)}</span>{/if}
						</span>
					</div>
					<span class="end">
						{#if photo}
							<button
								type="button"
								class="thumb"
								title={photo.partner
									? `${photo.file_name} — ${m.neighbor_partner({ name: photo.partner })}`
									: photo.file_name}
								aria-label={photo.file_name}
								onclick={() => onpeek(photo)}
							>
								<img
									src={thumbnailUrl(photo.asset_id, 'thumbnail', 0, photo.version ?? null)}
									alt=""
									loading="lazy"
								/>
							</button>
						{/if}
						<button
							type="button"
							class="st-btn st-btn--sm"
							title={m.day_suggestion_here_hint()}
							onclick={() => onplace(c)}
						>
							{m.day_suggestion_here()}{#if item.key}<Kbd>{item.key}</Kbd>{/if}
						</button>
					</span>
				</li>
			{/each}
		</ol>
		{#if items.length > SHOWN}
			<button
				type="button"
				class="st-btn st-btn--sm st-btn--ghost more"
				onclick={() => (all = !all)}
			>
				{all
					? m.day_suggestions_fewer()
					: m.day_suggestions_more({ count: String(items.length - SHOWN) })}
			</button>
		{/if}
	</section>
{/if}

<style>
	.suggestions {
		display: grid;
		gap: var(--space-1);
	}
	h3 {
		margin: 0;
		font-size: var(--text-sm);
		color: var(--color-text-muted);
		font-weight: var(--weight-medium);
	}
	ol {
		display: grid;
		gap: var(--space-1);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.st-cand {
		padding: var(--space-1) var(--space-2);
		gap: var(--space-2);
		cursor: default;
	}
	.label {
		display: block;
		width: 100%;
		padding: 0;
		border: 0;
		background: none;
		color: var(--color-text);
		font: inherit;
		font-size: var(--text-sm);
		text-align: start;
		cursor: pointer;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.label:hover {
		text-decoration: underline;
	}
	.meta {
		display: flex;
		flex-wrap: wrap;
		gap: 0 var(--space-2);
		font-size: var(--text-xs);
		color: var(--color-text-muted);
	}
	.far {
		color: var(--color-warning-text);
	}
	.end {
		display: flex;
		align-items: center;
		gap: var(--space-1);
	}
	.thumb {
		width: 2rem;
		height: 2rem;
		padding: 0;
		border: none;
		border-radius: var(--radius-xs, 3px);
		overflow: hidden;
		background: var(--color-surface-sunken);
		cursor: zoom-in;
	}
	.thumb img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		display: block;
	}
	.rank {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 1.25rem;
		height: 1.25rem;
		border-radius: 50%;
		font-size: var(--text-xs);
		font-weight: var(--weight-bold);
		font-variant-numeric: tabular-nums;
	}
	.rank.shape-square {
		border-radius: var(--radius-xs, 3px);
	}
	.rank.shape-diamond {
		width: 1.5rem;
		height: 1.5rem;
		border-radius: 0;
		clip-path: polygon(50% 0, 100% 50%, 50% 100%, 0 50%);
	}
	.rank.shape-triangle {
		border-radius: 0;
		clip-path: polygon(50% 0, 100% 100%, 0 100%);
		align-items: end;
		width: 1.5rem;
		height: 1.4rem;
	}
	.more {
		justify-self: start;
	}
	.muted {
		margin: 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
</style>
