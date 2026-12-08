<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  How the gallery shows its photos (D-301): the size of the tiles in five steps, their shape
  (square or 4:3) and how the photo sits in them (fill, cropped, or fit, whole); in the mode
  "View", an Immich stack as one photo or every photo (D-312, a part of the filter). In the row over
  the gallery on a wide screen; `stacked`, one under another with their names, in a sheet on a
  phone.
-->
<script lang="ts">
	import type { AccountSettings } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { TILE_SIZES } from './month.js';

	type View = Pick<
		AccountSettings,
		'gallery_tile_size' | 'gallery_tile_shape' | 'gallery_tile_fit'
	>;

	let {
		view,
		stacked = false,
		stacks,
		onstacks,
		onchange
	}: {
		view: View;
		stacked?: boolean;
		/** Immich stacks as one photo or every photo (D-312); left out where the gallery does not
		 * join them (the mode "Work"). */
		stacks?: 'one' | 'all';
		onstacks?: (stacks: 'one' | 'all') => void;
		onchange: (change: Partial<View>) => void;
	} = $props();
	const stackWays = [
		['one', m.gallery_view_stacks_one, m.gallery_view_stacks_one_hint],
		['all', m.gallery_view_stacks_all, m.gallery_view_stacks_all_hint]
	] as const;

	const shapes = [
		['square', m.gallery_view_square],
		['4:3', m.gallery_view_43]
	] as const;
	const last = TILE_SIZES.length - 1;
	/** A step smaller (-1) or larger (+1), within the steps. */
	const stepBy = (by: number) =>
		onchange({ gallery_tile_size: Math.min(last, Math.max(0, view.gallery_tile_size + by)) });
	const fits = [
		['cover', m.gallery_view_cover, m.gallery_view_cover_hint],
		['contain', m.gallery_view_contain, m.gallery_view_contain_hint]
	] as const;
</script>

<div class="controls" class:stacked>
	<div class="size" title={m.gallery_view_size()}>
		{#if stacked}<span class="name">{m.gallery_view_size()}</span>{/if}
		<!-- The squares at the ends: a step smaller or larger. -->
		<button
			type="button"
			class="end"
			aria-label={m.gallery_view_smaller()}
			title={m.gallery_view_smaller()}
			disabled={view.gallery_tile_size <= 0}
			onclick={() => stepBy(-1)}><span class="small"></span></button
		>
		<input
			type="range"
			min="0"
			max={last}
			step="1"
			value={view.gallery_tile_size}
			aria-label={m.gallery_view_size()}
			oninput={(e) => onchange({ gallery_tile_size: Number(e.currentTarget.value) })}
		/>
		<button
			type="button"
			class="end"
			aria-label={m.gallery_view_larger()}
			title={m.gallery_view_larger()}
			disabled={view.gallery_tile_size >= last}
			onclick={() => stepBy(1)}><span class="large"></span></button
		>
	</div>
	<div class="field">
		{#if stacked}<span class="name" aria-hidden="true">{m.gallery_view_shape()}</span>{/if}
		<div class="st-seg" role="radiogroup" aria-label={m.gallery_view_shape()}>
			{#each shapes as [value, label] (value)}
				<button
					type="button"
					role="radio"
					aria-checked={view.gallery_tile_shape === value}
					onclick={() => onchange({ gallery_tile_shape: value })}>{label()}</button
				>
			{/each}
		</div>
	</div>
	<div class="field">
		{#if stacked}<span class="name" aria-hidden="true">{m.gallery_view_fit()}</span>{/if}
		<div class="st-seg" role="radiogroup" aria-label={m.gallery_view_fit()}>
			{#each fits as [value, label, hint] (value)}
				<button
					type="button"
					role="radio"
					aria-checked={view.gallery_tile_fit === value}
					title={hint()}
					onclick={() => onchange({ gallery_tile_fit: value })}>{label()}</button
				>
			{/each}
		</div>
	</div>
	{#if stacks && onstacks}
		<div class="field">
			{#if stacked}<span class="name" aria-hidden="true">{m.gallery_view_stacks()}</span>{/if}
			<div class="st-seg" role="radiogroup" aria-label={m.gallery_view_stacks()}>
				{#each stackWays as [value, label, hint] (value)}
					<button
						type="button"
						role="radio"
						aria-checked={stacks === value}
						title={hint()}
						onclick={() => onstacks(value)}>{label()}</button
					>
				{/each}
			</div>
		</div>
	{/if}
</div>

<style>
	.controls {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.size,
	.field {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1-5);
		color: var(--color-text-muted);
	}
	.size input {
		width: 6rem;
		accent-color: var(--color-accent);
	}
	/* A small and a large square at the ends of the slider: buttons a step smaller or larger. */
	.end {
		display: inline-grid;
		place-items: center;
		min-width: 24px;
		min-height: 24px;
		padding: 0;
		border: none;
		border-radius: var(--radius-sm);
		background: none;
		color: inherit;
		cursor: pointer;
	}
	.end:hover:not(:disabled) {
		color: var(--color-text);
		background: var(--color-surface-hover);
	}
	.end:disabled {
		opacity: 0.4;
		cursor: default;
	}
	.stacked .end {
		min-width: 44px;
		min-height: 44px;
	}
	.small,
	.large {
		flex-shrink: 0;
		border: 1.5px solid currentColor;
		border-radius: 2px;
	}
	.small {
		width: 9px;
		height: 9px;
	}
	.large {
		width: 15px;
		height: 15px;
	}

	.stacked {
		flex-direction: column;
		align-items: stretch;
		gap: var(--space-4);
		padding: var(--space-2) var(--space-4) var(--space-6);
	}
	.stacked .size,
	.stacked .field {
		flex-wrap: wrap;
		gap: var(--space-2);
		color: var(--color-text);
	}
	.stacked .name {
		flex: 1 0 100%;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
	}
	.stacked .size input {
		flex: 1 1 auto;
		min-height: 44px;
	}
	.stacked .st-seg button {
		min-height: 44px;
		padding-inline: var(--space-4);
	}
</style>
