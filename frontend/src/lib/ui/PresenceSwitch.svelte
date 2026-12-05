<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- "Without / with / only" of a filter, all three in view (D-271): leave the photos out, show
     them with the others, or show only them. -->
<script lang="ts">
	import type { Presence } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';

	let {
		value,
		label,
		onchange
	}: {
		value: Presence;
		/** What the switch filters, for screen readers. */
		label: string;
		onchange: (value: Presence) => void;
	} = $props();

	const STATES = [
		['without', m.filter_without],
		['with', m.filter_with],
		['only', m.filter_only_short]
	] as const;
</script>

<div class="st-seg st-seg--xs" role="radiogroup" aria-label={label}>
	{#each STATES as [state, word] (state)}
		<button
			type="button"
			role="radio"
			aria-checked={value === state}
			onclick={() => value !== state && onchange(state)}
		>
			{word()}
		</button>
	{/each}
</div>
