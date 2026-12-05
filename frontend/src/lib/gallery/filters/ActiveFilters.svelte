<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The filters on, as chips in one row of a fixed height that scrolls sideways (D-272): the
     gallery under it never moves when a filter is added. Empty, it says so and keeps its place. -->
<script lang="ts">
	import type { GalleryFilter } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import type { Chip } from './panel.js';

	let {
		filter,
		chips,
		onchange,
		onreset
	}: {
		filter: GalleryFilter;
		chips: Chip[];
		onchange: (filter: GalleryFilter) => void;
		onreset: () => void;
	} = $props();
</script>

<div class="active" role="group" aria-label={m.filter_active({ count: chips.length })}>
	<span class="on">{m.filter_active({ count: chips.length })}</span>
	<div class="chips">
		{#each chips as chip (chip.id)}
			<span class="st-chip chip" aria-pressed="true">
				<span class="st-chip__text">{chip.label}</span>
				<button
					type="button"
					class="clear"
					aria-label="{m.filter_clear()}: {chip.label}"
					onclick={() => onchange(chip.clear(filter))}
				>
					<Icon name="x" size={12} />
				</button>
			</span>
		{:else}
			<span class="none">{m.filter_none_active()}</span>
		{/each}
	</div>
	{#if chips.length}
		<button type="button" class="st-btn st-btn--ghost st-btn--sm" onclick={onreset}>
			{m.filter_reset_all()}
		</button>
	{/if}
</div>

<style>
	.active {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		box-sizing: border-box;
		height: 2.5rem;
		font-size: var(--text-sm);
	}
	.on {
		flex-shrink: 0;
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	.chips {
		display: flex;
		flex: 1 1 auto;
		gap: var(--space-1-5);
		min-width: 0;
		overflow-x: auto;
		white-space: nowrap;
		scrollbar-width: thin;
	}
	.chip {
		flex-shrink: 0;
		padding-inline-end: 2px;
		cursor: default;
	}
	.clear {
		display: inline-grid;
		place-items: center;
		width: 1.25rem;
		height: 1.25rem;
		border: 0;
		border-radius: var(--radius-full);
		background: transparent;
		color: inherit;
		cursor: pointer;
	}
	.clear:hover {
		background: var(--color-surface-hover);
	}
	.none {
		color: var(--color-text-muted);
	}
</style>
