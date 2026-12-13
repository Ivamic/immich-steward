<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The user's word on the date of a photo, or of the chosen photos (D-320): as recorded, wrong,
     or right only to the day, the month or the year; or the date set right (D-335), as exactly as
     it is known. Kept in Steward only; a photo with a rough date is no neighbor in time. -->
<script lang="ts">
	import type { DateMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import { FIELD, fieldValue, sentAt, withTyped, type FixedMark } from './dateMark.js';

	let {
		mark,
		taken = null,
		fixed = false,
		count = 1,
		busy = false,
		error = null,
		onsave,
		onclose
	}: {
		/** The mark now (of the one photo); null: as recorded. */
		mark: DateMark | null;
		/** The date of the photo now (YYYY-MM-DDTHH:MM:SS), to start from. */
		taken?: string | null;
		/** Its date was set right already. */
		fixed?: boolean;
		/** How many photos it is for. */
		count?: number;
		busy?: boolean;
		error?: string | null;
		onsave: (mark: DateMark | null, fixedAt: string | null) => void;
		onclose: () => void;
	} = $props();

	type Kind = 'recorded' | 'wrong' | 'rough' | 'fixed';
	type Rough = 'day' | 'month' | 'year';

	// Chosen from the mark it has when the window opens.
	// svelte-ignore state_referenced_locally
	let kind = $state<Kind>(
		fixed ? 'fixed' : mark === null ? 'recorded' : mark === 'wrong' ? 'wrong' : 'rough'
	);
	// svelte-ignore state_referenced_locally
	let rough = $state<Rough>(mark === 'month' || mark === 'year' ? mark : 'day');
	// svelte-ignore state_referenced_locally
	let exactness = $state<FixedMark>(fixed && mark && mark !== 'wrong' ? mark : 'exact');
	// svelte-ignore state_referenced_locally
	let at = $state((taken ?? new Date().toISOString()).slice(0, 19));

	const KINDS: { value: Kind; label: () => string }[] = [
		{ value: 'recorded', label: m.date_mark_recorded },
		{ value: 'wrong', label: m.date_mark_wrong },
		{ value: 'rough', label: m.date_mark_rough },
		{ value: 'fixed', label: m.date_mark_fixed }
	];
	const ROUGH: { value: Rough; label: () => string }[] = [
		{ value: 'day', label: m.date_mark_to_day },
		{ value: 'month', label: m.date_mark_to_month },
		{ value: 'year', label: m.date_mark_to_year }
	];
	const EXACTNESS: { value: FixedMark; label: () => string }[] = [
		{ value: 'exact', label: m.date_mark_exact },
		{ value: 'hour', label: m.date_mark_to_hour },
		...ROUGH
	];

	const chosen = $derived<DateMark | null>(
		kind === 'recorded' ? null : kind === 'wrong' ? 'wrong' : kind === 'rough' ? rough : exactness
	);
	const field = $derived(FIELD[exactness]);
	// Nothing to save: the same mark, the date not set right before nor now.
	const same = $derived(count === 1 && chosen === mark && kind !== 'fixed' && !fixed);

	function typed(value: string) {
		const next = withTyped(at, value);
		if (next) at = next;
	}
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
		<div class="st-seg more" role="radiogroup" aria-label={m.date_mark_rough()}>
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
	{:else if kind === 'fixed'}
		<div class="st-seg more" role="radiogroup" aria-label={m.date_mark_fixed()}>
			{#each EXACTNESS as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={exactness === option.value}
					onclick={() => (exactness = option.value)}
				>
					{option.label()}
				</button>
			{/each}
		</div>
		<label class="fixed-at">
			<span>{m.date_mark_fixed_at()}</span>
			{#key exactness}
				<input
					class="st-input"
					type={field.type}
					step={exactness === 'exact' ? 1 : undefined}
					min={field.type === 'number' ? 1800 : undefined}
					max={field.type === 'number' ? 2200 : undefined}
					value={fieldValue(at, exactness)}
					oninput={(e) => typed(e.currentTarget.value)}
				/>
			{/key}
		</label>
	{/if}
	<p class="hint">{kind === 'fixed' ? m.date_mark_fixed_hint() : m.date_mark_hint()}</p>
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" onclick={onclose}>
			{m.date_mark_cancel()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--primary"
			disabled={busy || same}
			onclick={() => onsave(chosen, kind === 'fixed' ? sentAt(at, exactness) : null)}
		>
			{m.date_mark_save()}
		</button>
	{/snippet}
</Dialog>

<style>
	.more {
		margin-top: var(--space-2);
	}
	.fixed-at {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		margin-top: var(--space-3);
	}
	.fixed-at input {
		width: auto;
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
