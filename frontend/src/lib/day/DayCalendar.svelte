<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The calendar of the Day: a month at a time, from the first day with photos to the last. The
     days without photos are not offered; a dot marks those with photos without a location. -->
<script lang="ts">
	import { getMonth, type CalendarDay } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import { firstWeekday, monthGrid, monthOf, shiftMonth } from './calendar.js';

	let {
		date,
		first,
		last,
		hidden = [],
		onpick
	}: {
		/** The day shown ("2024-05-14"). */
		date: string;
		/** The first and the last day with photos; null: unknown yet. */
		first: string | null;
		last: string | null;
		/** The cameras left out of the Day ("owner id|camera"): not counted either. */
		hidden?: string[];
		onpick: (day: string) => void;
	} = $props();

	let open = $state(false);
	// The month shown ("2024-05"): the month of the day whenever it opens.
	let month = $state('');
	let error = $state<string | null>(null);
	let root = $state<HTMLElement>();
	// The months asked for, kept while the page lives.
	const months = new SvelteMap<string, Map<string, CalendarDay>>();

	const locale = $derived(getLocale());
	const weekStart = $derived(firstWeekday(locale));
	const firstMonth = $derived(first ? monthOf(first) : null);
	const lastMonth = $derived(last ? monthOf(last) : null);
	const days = $derived(months.get(month) ?? null);
	const grid = $derived(month ? monthGrid(month, weekStart) : []);

	const label = $derived(
		new Intl.DateTimeFormat(locale, {
			day: 'numeric',
			month: 'short',
			year: 'numeric',
			timeZone: 'UTC'
		}).format(Date.parse(`${date}T00:00:00Z`) || 0)
	);
	const weekdays = $derived.by(() => {
		const format = new Intl.DateTimeFormat(locale, { weekday: 'short', timeZone: 'UTC' });
		// 2024-01-01 was a Monday (weekday 1).
		return Array.from({ length: 7 }, (_, i) => {
			const weekday = ((weekStart - 1 + i) % 7) + 1;
			return format.format(Date.UTC(2024, 0, weekday));
		});
	});
	const monthNames = $derived(
		Array.from({ length: 12 }, (_, i) =>
			new Intl.DateTimeFormat(locale, { month: 'long', timeZone: 'UTC' }).format(
				Date.UTC(2024, i, 1)
			)
		)
	);
	const years = $derived.by(() => {
		const from = Number((first ?? date).slice(0, 4));
		const to = Number((last ?? date).slice(0, 4));
		return Array.from({ length: Math.max(to - from + 1, 1) }, (_, i) => from + i);
	});

	// Other cameras left out: the months counted again.
	const hiddenKey = $derived(hidden.join('\n'));
	$effect(() => {
		void hiddenKey;
		months.clear();
	});

	$effect(() => {
		const wanted = month;
		if (!open || !wanted || months.has(wanted)) return;
		error = null;
		getMonth(wanted, hidden)
			.then((found) => months.set(wanted, new Map(found.days.map((d) => [d.day, d]))))
			.catch((e) => (error = errorMessage(e)));
	});

	// Opened to the left of the button where the window has no room on the right.
	let leftward = $state(false);

	function toggle() {
		if (!open) {
			month = monthOf(date);
			const box = root?.getBoundingClientRect();
			// The width of the panel (17rem) and a margin.
			leftward = !!box && box.left + 18 * 16 > window.innerWidth;
		}
		open = !open;
	}

	function go(to: string) {
		if (firstMonth && to < firstMonth) to = firstMonth;
		if (lastMonth && to > lastMonth) to = lastMonth;
		month = to;
	}

	function pick(day: string) {
		open = false;
		onpick(day);
	}

	function onpointerdown(event: PointerEvent) {
		if (open && root && !root.contains(event.target as Node)) open = false;
	}

	function onkeydown(event: KeyboardEvent) {
		if (open && event.key === 'Escape') {
			event.stopPropagation();
			open = false;
		}
	}

	const dayTitle = (found: CalendarDay | undefined) =>
		found
			? found.unlocated
				? m.day_calendar_day_unlocated({
						photos: String(found.photos),
						unlocated: String(found.unlocated)
					})
				: m.day_calendar_day({ photos: String(found.photos) })
			: m.day_calendar_empty();
</script>

<svelte:window {onpointerdown} />

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="calendar" bind:this={root} {onkeydown}>
	<button
		type="button"
		class="st-btn st-btn--sm"
		aria-haspopup="dialog"
		aria-expanded={open}
		title={m.day_pick_date()}
		onclick={toggle}
	>
		<Icon name="calendar" size={14} />{label}
	</button>
	{#if open}
		<div class="st-menu panel" class:leftward role="dialog" aria-label={m.day_pick_date()}>
			<div class="head">
				<button
					type="button"
					class="st-iconbtn st-iconbtn--sm"
					aria-label={m.day_calendar_previous()}
					title={m.day_calendar_previous()}
					disabled={!!firstMonth && month <= firstMonth}
					onclick={() => go(shiftMonth(month, -1))}
				>
					<Icon name="chevron-left" size={16} />
				</button>
				<span class="st-input st-input--sm st-input--select"
					><select
						aria-label={m.day_calendar_month()}
						value={Number(month.slice(5, 7))}
						onchange={(e) => go(`${month.slice(0, 4)}-${e.currentTarget.value.padStart(2, '0')}`)}
					>
						{#each monthNames as name, i (i)}
							<option value={i + 1}>{name}</option>
						{/each}
					</select><span class="st-select__chev"><Icon name="chevron-down" size={14} /></span></span
				>
				<span class="st-input st-input--sm st-input--select"
					><select
						aria-label={m.day_calendar_year()}
						value={Number(month.slice(0, 4))}
						onchange={(e) => go(`${e.currentTarget.value}-${month.slice(5, 7)}`)}
					>
						{#each years as year (year)}
							<option value={year}>{year}</option>
						{/each}
					</select><span class="st-select__chev"><Icon name="chevron-down" size={14} /></span></span
				>
				<button
					type="button"
					class="st-iconbtn st-iconbtn--sm"
					aria-label={m.day_calendar_next()}
					title={m.day_calendar_next()}
					disabled={!!lastMonth && month >= lastMonth}
					onclick={() => go(shiftMonth(month, 1))}
				>
					<Icon name="chevron-right" size={16} />
				</button>
			</div>
			<div class="grid" role="grid" aria-busy={days === null}>
				{#each weekdays as weekday (weekday)}
					<span class="weekday" role="columnheader">{weekday}</span>
				{/each}
				{#each grid as cell, i (cell ?? `blank-${i}`)}
					{#if cell === null}
						<span></span>
					{:else}
						{@const found = days?.get(cell)}
						<button
							type="button"
							role="gridcell"
							class="cell"
							class:cell--chosen={cell === date}
							aria-selected={cell === date}
							disabled={!found}
							title={days ? dayTitle(found) : undefined}
							onclick={() => pick(cell)}
						>
							{Number(cell.slice(8))}
							{#if found?.unlocated}<span class="dot" aria-hidden="true"></span>{/if}
						</button>
					{/if}
				{/each}
			</div>
			{#if error}<p class="error" role="alert">{error}</p>{/if}
			<p class="legend"><span class="dot"></span>{m.day_calendar_legend()}</p>
		</div>
	{/if}
</div>

<style>
	.calendar {
		position: relative;
	}
	.panel.leftward {
		right: 0;
		left: auto;
	}
	.panel {
		position: absolute;
		top: calc(100% + var(--space-1));
		left: 0;
		z-index: 10;
		width: 17rem;
		max-width: calc(100vw - 2rem);
		max-height: none;
		padding: var(--space-2);
	}
	.head {
		display: grid;
		grid-template-columns: auto 1fr auto auto;
		align-items: center;
		gap: var(--space-1);
		margin-bottom: var(--space-2);
	}
	.head .st-input {
		min-width: 0;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(7, 1fr);
		gap: 2px;
	}
	.weekday {
		padding-bottom: var(--space-1);
		color: var(--color-text-muted);
		font-size: var(--text-xs);
		text-align: center;
	}
	.cell {
		position: relative;
		height: 2rem;
		border: 0;
		border-radius: var(--radius-sm);
		background: none;
		color: var(--color-text);
		font: inherit;
		font-size: var(--text-sm);
		font-variant-numeric: tabular-nums;
		cursor: pointer;
	}
	.cell:hover:not(:disabled) {
		background: var(--color-surface-hover);
	}
	.cell:disabled {
		color: var(--color-text-disabled);
		cursor: default;
	}
	.cell--chosen {
		background: var(--color-accent);
		color: var(--color-on-accent);
	}
	.cell--chosen:hover:not(:disabled) {
		background: var(--color-accent);
	}
	.cell .dot {
		position: absolute;
		left: 50%;
		bottom: 3px;
		translate: -50% 0;
	}
	.dot {
		display: inline-block;
		width: 5px;
		height: 5px;
		border-radius: 50%;
		background: var(--color-warning);
	}
	.legend {
		display: flex;
		align-items: center;
		gap: var(--space-1-5);
		margin: var(--space-2) 0 0;
		color: var(--color-text-muted);
		font-size: var(--text-xs);
	}
	.error {
		margin: var(--space-2) 0 0;
		color: var(--color-danger-text);
		font-size: var(--text-sm);
	}
</style>
