<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The filters on a phone (D-276): a button "Filters · N" over the gallery that opens the panel
     as a sheet from the bottom of the screen; the filters apply at once, and the button at the
     bottom of the sheet shows how many photos they leave and goes back to them. -->
<script lang="ts">
	import type { ComponentProps } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';
	import BottomSheet from '#lib/ui/BottomSheet.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { activeFilters } from '../filter.js';
	import FilterPanel from './FilterPanel.svelte';

	let panel: Omit<ComponentProps<typeof FilterPanel>, 'sheet' | 'onclose'> = $props();

	let open = $state(false);
	const count = $derived(activeFilters(panel.filter, panel.mode));
</script>

<button
	type="button"
	class="st-btn st-btn--secondary st-btn--sm"
	class:on={count > 0}
	aria-haspopup="dialog"
	onclick={() => (open = true)}
>
	<Icon name="filter" size={14} />
	{count ? m.filter_button_count({ count }) : m.filter_button()}
</button>

{#if open}
	<BottomSheet label={m.filter_button()} onclose={() => (open = false)}>
		<FilterPanel {...panel} sheet onclose={() => (open = false)} />
	</BottomSheet>
{/if}

<style>
	button {
		min-height: 44px;
	}
	.on {
		border-color: var(--color-accent);
		color: var(--color-accent-text, var(--color-accent));
	}
</style>
