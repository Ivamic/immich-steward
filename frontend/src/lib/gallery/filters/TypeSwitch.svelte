<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Photos and videos, photos, or videos: over the gallery and the map. `compact` (a phone):
     icons, the words for screen readers and on hover. -->
<script lang="ts">
	import type { GalleryFilter } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import Tooltip from '#lib/ui/Tooltip.svelte';

	let {
		filter,
		compact = false,
		onchange
	}: {
		filter: GalleryFilter;
		compact?: boolean;
		onchange: (filter: GalleryFilter) => void;
	} = $props();

	const types = [
		['all', m.filter_type_all, 'images'],
		['image', m.filter_type_image, 'image'],
		['video', m.filter_type_video, 'video']
	] as const;
</script>

<Tooltip text={m.filter_type_hint()} below>
	<div class="st-seg" class:compact role="radiogroup" aria-label={m.filter_type()}>
		{#each types as [value, label, icon] (value)}
			<button
				type="button"
				role="radio"
				aria-checked={filter.type === value}
				aria-label={compact ? label() : undefined}
				title={compact ? label() : undefined}
				onclick={() => onchange({ ...filter, type: value })}
			>
				{#if compact}<Icon name={icon} size={16} />{:else}{label()}{/if}
			</button>
		{/each}
	</div>
</Tooltip>

<style>
	.compact > button {
		min-width: 44px;
		min-height: 44px;
		justify-content: center;
	}
</style>
