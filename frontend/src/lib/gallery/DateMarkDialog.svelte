<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The date of a photo, or of the chosen photos, and the user's word on it (D-320, D-335): the
     date always shown on top with where it comes from, the pencil beside it to set it right in
     place, and below how right it is. Kept in Steward only. -->
<script lang="ts">
	import type { DateMark } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { FIELD, fieldValue, sentAt, withTyped, type FixedMark } from './dateMark.js';

	let {
		mark,
		taken = null,
		fixedFrom = null,
		camera = '',
		immichShows = null,
		count = 1,
		busy = false,
		error = null,
		onsave,
		onclose
	}: {
		/** The mark now (of the one photo); null: as recorded. */
		mark: DateMark | null;
		/** The date of the photo now (YYYY-MM-DDTHH:MM:SS); null for several photos. */
		taken?: string | null;
		/** Its date was set right: the clock it had before. */
		fixedFrom?: string | null;
		/** The camera whose clock the date is. */
		camera?: string;
		/** The time Immich shows, when it is another. */
		immichShows?: string | null;
		/** How many photos it is for. */
		count?: number;
		busy?: boolean;
		error?: string | null;
		onsave: (mark: DateMark | null, fixedAt: string | null) => void;
		onclose: () => void;
	} = $props();

	type Exactness = FixedMark | 'unknown';

	// From the photo as it is when the window opens.
	// svelte-ignore state_referenced_locally
	const start = {
		edited: fixedFrom !== null,
		at: (taken ?? new Date().toISOString()).slice(0, 19),
		exactness: (mark === null ? 'exact' : mark === 'wrong' ? 'unknown' : mark) as Exactness
	};
	let edited = $state(start.edited);
	let editing = $state(false);
	let at = $state(start.at);
	let exactness = $state<Exactness>(start.exactness);

	const EXACTNESS: { value: Exactness; label: () => string }[] = [
		{ value: 'exact', label: m.date_mark_exact },
		{ value: 'hour', label: m.date_mark_to_hour },
		{ value: 'day', label: m.date_mark_to_day },
		{ value: 'month', label: m.date_mark_to_month },
		{ value: 'year', label: m.date_mark_to_year },
		{ value: 'unknown', label: m.date_mark_unknown }
	];

	const many = $derived(count > 1);
	// The date set right is dropped with an unknown one.
	const setting = $derived(edited && exactness !== 'unknown');
	const known = $derived<FixedMark>(exactness === 'unknown' ? 'exact' : exactness);
	const field = $derived(FIELD[known]);

	const locale = getLocale();
	const FORMATS: Record<FixedMark, Intl.DateTimeFormatOptions> = {
		exact: { dateStyle: 'long', timeStyle: 'medium' },
		hour: { year: 'numeric', month: 'long', day: 'numeric', hour: 'numeric' },
		day: { dateStyle: 'long' },
		month: { month: 'long', year: 'numeric' },
		year: { year: 'numeric' }
	};
	const format = (value: string, of: FixedMark) =>
		new Intl.DateTimeFormat(locale, { ...FORMATS[of], timeZone: 'UTC' }).format(
			new Date(value + 'Z')
		);
	const full = (value: string) => format(value, 'exact');

	/** The date shown: the one typed, or the camera's again once put back. */
	const shown = $derived(edited ? at : (fixedFrom ?? taken ?? at));

	const chosen = $derived<DateMark | null>(
		exactness === 'unknown'
			? 'wrong'
			: setting
				? exactness
				: exactness === 'exact'
					? null
					: exactness
	);
	const same = $derived(
		!many && chosen === mark && setting === start.edited && (!setting || at === start.at)
	);

	function typed(value: string) {
		const next = withTyped(at, value);
		if (!next) return;
		if (!edited) edited = true;
		at = next;
	}

	function edit() {
		if (!edited) at = (fixedFrom ?? taken ?? at).slice(0, 19);
		editing = true;
		if (exactness === 'unknown') exactness = 'exact';
	}

	function back() {
		edited = false;
		editing = false;
	}

	const hint = $derived(
		exactness === 'unknown'
			? m.date_mark_hint_unknown()
			: exactness === 'exact'
				? m.date_mark_hint_exact()
				: m.date_mark_hint_rough()
	);
</script>

<Dialog
	title={many ? m.date_mark_title_many({ count }) : m.date_mark_title()}
	icon="calendar"
	{onclose}
>
	<div class="date">
		<div class="value">
			{#if editing}
				{#key known}
					<input
						class="st-input"
						type={field.type}
						aria-label={m.date_mark_edit()}
						step={known === 'exact' ? 1 : undefined}
						min={field.type === 'number' ? 1800 : undefined}
						max={field.type === 'number' ? 2200 : undefined}
						value={fieldValue(at, known)}
						oninput={(e) => typed(e.currentTarget.value)}
					/>
				{/key}
			{:else}
				<strong class:unknown={exactness === 'unknown'}>
					{many && !edited ? m.date_mark_many({ count: String(count) }) : format(shown, known)}
				</strong>
				{#if exactness !== 'unknown'}
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm"
						title={m.date_mark_edit()}
						aria-label={m.date_mark_edit()}
						onclick={edit}
					>
						<Icon name="pencil" size={14} />
					</button>
				{/if}
			{/if}
		</div>
		<p class="source">
			{#if edited && fixedFrom}
				<Icon name="pencil" size={12} />{m.date_mark_fixed_was({ time: full(fixedFrom) })}
			{:else if edited && many}
				<Icon name="pencil" size={12} />{m.date_mark_one_for_all()}
			{:else if edited}
				<Icon name="pencil" size={12} />{m.date_mark_fixed_was({ time: full(taken ?? at) })}
			{:else if !many}
				{camera ? m.date_mark_by_camera({ camera }) : m.date_mark_as_recorded()}
			{/if}
			{#if edited}
				<button type="button" class="st-btn st-btn--ghost st-btn--sm" onclick={back}>
					<Icon name="rotate-ccw" size={14} />{m.date_mark_back()}
				</button>
			{/if}
		</p>
		{#if immichShows && !edited}
			<p class="source">{m.date_mark_in_immich({ time: full(immichShows) })}</p>
		{/if}
	</div>

	<p class="label">{m.date_mark_how()}</p>
	<div class="st-seg" role="radiogroup" aria-label={m.date_mark_how()}>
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
	<p class="hint">{hint}</p>
	{#if setting}<p class="hint">{m.date_mark_fixed_hint()}</p>{/if}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" onclick={onclose}>
			{m.date_mark_cancel()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--primary"
			disabled={busy || same}
			onclick={() => onsave(chosen, setting ? sentAt(at, known) : null)}
		>
			{m.date_mark_save()}
		</button>
	{/snippet}
</Dialog>

<style>
	.date {
		margin-bottom: var(--space-3);
	}
	.value {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		min-height: 2.25rem;
	}
	.value strong {
		font-size: var(--text-lg);
	}
	.value .unknown {
		color: var(--color-text-muted);
		text-decoration: line-through;
	}
	.value input {
		width: auto;
	}
	.source {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		margin: var(--space-1) 0 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.label {
		margin: 0 0 var(--space-1);
		font-size: var(--text-sm);
		font-weight: 600;
	}
	.st-seg {
		flex-wrap: wrap;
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
