<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- How exact the location of a photo, or of the chosen photos, is (D-321). Kept in Steward
     only: a rough place leads the photos near it in time with its circle, and is no reference
     for the similar ones. -->
<script lang="ts">
	import type { PlaceMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import { PLACE_MARKS, placeMarkLabel } from './placeMark.js';

	let {
		mark,
		count = 1,
		busy = false,
		error = null,
		onsave,
		onclose
	}: {
		/** The mark now (of the one photo); null: exact. */
		mark: PlaceMark | null;
		/** How many photos it is for. */
		count?: number;
		busy?: boolean;
		error?: string | null;
		onsave: (mark: PlaceMark | null) => void;
		onclose: () => void;
	} = $props();

	// svelte-ignore state_referenced_locally
	let chosen = $state<PlaceMark | null>(mark);
	const OPTIONS: (PlaceMark | null)[] = [null, ...PLACE_MARKS];
</script>

<Dialog
	title={count > 1 ? m.place_mark_title_many({ count }) : m.place_mark_title()}
	icon="map-pin"
	{onclose}
>
	<div class="st-seg" role="radiogroup" aria-label={m.place_mark_title()}>
		{#each OPTIONS as option (option ?? 'exact')}
			<button
				type="button"
				role="radio"
				aria-checked={chosen === option}
				onclick={() => (chosen = option)}
			>
				{placeMarkLabel(option)}
			</button>
		{/each}
	</div>
	<p class="hint">{m.place_mark_hint()}</p>
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" onclick={onclose}>
			{m.date_mark_cancel()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--primary"
			disabled={busy || (count === 1 && chosen === mark)}
			onclick={() => onsave(chosen)}
		>
			{m.date_mark_save()}
		</button>
	{/snippet}
</Dialog>

<style>
	.hint {
		margin: var(--space-3) 0 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.error {
		margin: var(--space-2) 0 0;
		color: var(--color-danger-text);
	}
</style>
