<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- How exact a location is (D-321): exact, or right only to the district, the city, the region
     or the country. Given with the place when it is saved, and changed later in its window. -->
<script lang="ts">
	import type { PlaceMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { PLACE_MARKS, placeMarkLabel } from './placeMark.js';

	const MIXED = 'mixed';

	let {
		mark = $bindable(null),
		small = false,
		inline = false,
		disabled = false,
		mixed = false
	}: {
		mark?: PlaceMark | null;
		small?: boolean;
		/** Beside the button that saves the place: no name of its own, the same height. */
		inline?: boolean;
		disabled?: boolean;
		/** For several places of different precision: none chosen, until one is. */
		mixed?: boolean;
	} = $props();
</script>

<label class="precision" class:inline title={inline ? m.place_mark_title() : undefined}>
	{#if !inline}<span class="name">{m.place_mark_title()}</span>{/if}
	<span class="st-input st-input--select" class:st-input--sm={small}
		><select
			value={mixed ? MIXED : (mark ?? '')}
			{disabled}
			aria-label={inline ? m.place_mark_title() : undefined}
			onchange={(e) => (mark = (e.currentTarget.value || null) as PlaceMark | null)}
		>
			{#if mixed}<option value={MIXED} disabled hidden>{m.place_mark_mixed()}</option>{/if}
			<option value="">{placeMarkLabel(null)}</option>
			{#each PLACE_MARKS as value (value)}
				<option {value}>{placeMarkLabel(value)}</option>
			{/each}
		</select><span class="st-select__chev"><Icon name="chevron-down" size={14} /></span></span
	>
</label>

<style>
	.precision {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	.inline {
		flex: none;
		align-self: stretch;
	}
	.inline .st-input {
		height: 100%;
	}
	.name {
		color: var(--color-text-muted);
		white-space: nowrap;
	}
</style>
