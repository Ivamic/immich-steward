<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- How exact a location is (D-321): exact, or right only to the district, the city, the region
     or the country. Given with the place when it is saved, and changed later in its window. -->
<script lang="ts">
	import type { PlaceMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { PLACE_MARKS, placeMarkLabel } from './placeMark.js';

	let {
		mark = $bindable(null),
		small = false
	}: {
		mark?: PlaceMark | null;
		small?: boolean;
	} = $props();
</script>

<label class="precision">
	<span class="name">{m.place_mark_title()}</span>
	<span class="st-input st-input--select" class:st-input--sm={small}
		><select
			value={mark ?? ''}
			onchange={(e) => (mark = (e.currentTarget.value || null) as PlaceMark | null)}
		>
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
	.name {
		color: var(--color-text-muted);
		white-space: nowrap;
	}
</style>
