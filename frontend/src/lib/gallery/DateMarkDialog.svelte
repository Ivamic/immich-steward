<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The user's word on the date of a photo, or of the chosen photos (D-320): as recorded, wrong,
     or right only to the day, the month or the year. Kept in Steward only; such a photo is no
     neighbor in time of another. -->
<script lang="ts">
	import type { DateMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Dialog from '#lib/ui/Dialog.svelte';

	let {
		mark,
		count = 1,
		busy = false,
		error = null,
		onsave,
		onclose
	}: {
		/** The mark now (of the one photo); null: as recorded. */
		mark: DateMark | null;
		/** How many photos it is for. */
		count?: number;
		busy?: boolean;
		error?: string | null;
		onsave: (mark: DateMark | null) => void;
		onclose: () => void;
	} = $props();

	type Kind = 'recorded' | 'wrong' | 'rough';
	type Rough = Exclude<DateMark, 'wrong'>;

	// Chosen from the mark it has when the window opens.
	// svelte-ignore state_referenced_locally
	let kind = $state<Kind>(mark === null ? 'recorded' : mark === 'wrong' ? 'wrong' : 'rough');
	// svelte-ignore state_referenced_locally
	let rough = $state<Rough>(mark !== null && mark !== 'wrong' ? mark : 'day');

	const KINDS: { value: Kind; label: () => string }[] = [
		{ value: 'recorded', label: m.date_mark_recorded },
		{ value: 'wrong', label: m.date_mark_wrong },
		{ value: 'rough', label: m.date_mark_rough }
	];
	const ROUGH: { value: Rough; label: () => string }[] = [
		{ value: 'day', label: m.date_mark_to_day },
		{ value: 'month', label: m.date_mark_to_month },
		{ value: 'year', label: m.date_mark_to_year }
	];

	const chosen = $derived<DateMark | null>(
		kind === 'recorded' ? null : kind === 'wrong' ? 'wrong' : rough
	);
</script>

<Dialog
	title={count > 1 ? m.date_mark_title_many({ count }) : m.date_mark_title()}
	icon="calendar"
	{onclose}
>
	<div class="st-seg" role="radiogroup" aria-label={m.date_mark_title()}>
		{#each KINDS as option (option.value)}
			<button
				type="button"
				role="radio"
				aria-checked={kind === option.value}
				onclick={() => (kind = option.value)}
			>
				{option.label()}
			</button>
		{/each}
	</div>
	{#if kind === 'rough'}
		<div class="st-seg rough" role="radiogroup" aria-label={m.date_mark_rough()}>
			{#each ROUGH as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={rough === option.value}
					onclick={() => (rough = option.value)}
				>
					{option.label()}
				</button>
			{/each}
		</div>
	{/if}
	<p class="hint">{m.date_mark_hint()}</p>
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
	.rough {
		margin-top: var(--space-2);
	}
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
