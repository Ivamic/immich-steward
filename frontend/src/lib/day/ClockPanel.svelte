<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The clock of a camera of the Day (D-319, `_dev/34-day-on-map.md` 3.3): its shift moved by
  buttons or typed, tried on the day at once (the photos move on the map and the scale), and set
  ("Take into account") for the day, the journey, from the day on or always, or from a photo on
  over those (D-322: a clock set to another zone from some photo on). Until then nothing is
  saved.
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import type { Snippet } from 'svelte';
	import { parseShift, shiftText, type Scope } from './day.js';

	let {
		label,
		color,
		shift,
		changed,
		busy = false,
		error = null,
		owner = null,
		onshift,
		onapply,
		ondiscard,
		onreset = null,
		from = null,
		onwhole = null,
		timed = false,
		onclose,
		tools,
		children
	}: {
		label: string;
		color: string;
		/** The shift tried (or the one the photos of the day have). */
		shift: number;
		/** Tried and not set yet. */
		changed: boolean;
		busy?: boolean;
		error?: string | null;
		/** A partner's camera: whose. */
		owner?: string | null;
		onshift: (shift: number) => void;
		onapply: (scope: Scope) => void;
		ondiscard: () => void;
		/** A partner's camera the account set its own shift for: back to the owner's. */
		onreset?: (() => void) | null;
		/** The shift starts at this photo (its name and time): the photos before keep theirs. */
		from?: string | null;
		/** Back to the shift of the whole scope, not from the photo. */
		onwhole?: (() => void) | null;
		/** Its photos are laid by the moment they were taken: no shift is needed. */
		timed?: boolean;
		onclose: () => void;
		/** Other ways to the shift, beside its buttons: by a track, by the time of a photo. */
		tools?: Snippet;
		/** More below it: the time written in Immich. */
		children?: Snippet;
	} = $props();

	let scope = $state<Scope>('day');
	let text = $state('');
	let typed = $state(false);
	$effect(() => {
		if (!typed) text = shiftText(shift);
	});
	const bad = $derived(typed && parseShift(text) === null);

	function typedShift() {
		const value = parseShift(text);
		typed = false;
		if (value !== null && value !== shift) onshift(value);
		else text = shiftText(shift);
	}

	const steps: [number, string][] = [
		[-3600, m.day_clock_minus_hour()],
		[-600, m.day_clock_minus_ten()],
		[-60, m.day_clock_minus_minute()],
		[60, m.day_clock_plus_minute()],
		[600, m.day_clock_plus_ten()],
		[3600, m.day_clock_plus_hour()]
	];
</script>

<section class="clock" style:--_c={color} aria-label={m.day_clock_of({ camera: label })}>
	<header>
		<span class="swatch"></span>
		<strong>{m.day_clock_of({ camera: label })}</strong>
		{#if owner}<span class="muted">{m.day_clock_owner({ name: owner })}</span>{/if}
		<button
			type="button"
			class="st-iconbtn st-iconbtn--sm close"
			aria-label={m.day_clock_close()}
			title={m.day_clock_close()}
			onclick={onclose}
		>
			<Icon name="x" size={14} />
		</button>
	</header>
	<!-- The shift: its buttons and the other ways to it; then what it says; then to set it. -->
	<div class="row">
		{#each steps.slice(0, 3) as [by, name] (by)}
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={busy}
				onclick={() => onshift(shift + by)}>{name}</button
			>
		{/each}
		<input
			class="st-input st-input--sm shift"
			class:shift--bad={bad}
			aria-label={m.day_clock_shift()}
			title={m.day_clock_shift_hint()}
			bind:value={text}
			oninput={() => (typed = true)}
			onchange={typedShift}
			onkeydown={(e) => {
				if (e.key === 'Enter') typedShift();
				if (e.key === 'Escape') {
					typed = false;
					text = shiftText(shift);
				}
			}}
		/>
		{#each steps.slice(3) as [by, name] (by)}
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={busy}
				onclick={() => onshift(shift + by)}>{name}</button
			>
		{/each}
		{#if tools}
			<span class="tools">{@render tools()}</span>
		{/if}
	</div>
	<!-- The note of a shift tried keeps its line while none is: the buttons above stay put. -->
	<div class="notes">
		{#if timed}
			<p class="muted">{m.day_clock_timed()}</p>
		{/if}
		{#if from}
			<p class="from">
				<Icon name="clock" size={14} />{m.day_clock_from({ photo: from })}
				{#if onwhole}
					<button type="button" class="st-btn st-btn--sm" disabled={busy} onclick={onwhole}>
						{m.day_clock_from_whole()}
					</button>
				{/if}
			</p>
		{/if}
		<p class="muted" class:off={!changed} aria-hidden={!changed}>{m.day_clock_trying()}</p>
	</div>
	<div class="row">
		<label class="scope">
			{m.day_clock_scope()}
			<span class="st-input st-input--sm st-input--select">
				<select bind:value={scope} disabled={busy}>
					<option value="day">{m.day_clock_scope_day()}</option>
					<option value="trip">{m.day_clock_scope_trip()}</option>
					<option value="onward">{m.day_clock_scope_onward()}</option>
					<option value="always">{m.day_clock_scope_always()}</option>
				</select>
			</span>
		</label>
		<button
			type="button"
			class="st-btn st-btn--primary st-btn--sm"
			disabled={busy}
			onclick={() => onapply(scope)}
		>
			<Icon name="check" size={14} />{m.day_clock_apply()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--sm"
			class:off={!changed}
			tabindex={changed ? undefined : -1}
			aria-hidden={!changed}
			disabled={busy || !changed}
			onclick={ondiscard}
		>
			{m.day_clock_discard()}
		</button>
		{#if onreset}
			<button type="button" class="st-btn st-btn--sm" disabled={busy} onclick={onreset}>
				<Icon name="rotate-ccw" size={14} />{m.day_clock_reset()}
			</button>
		{/if}
	</div>
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{@render children?.()}
</section>

<style>
	.clock {
		display: grid;
		gap: var(--space-2);
		padding: var(--space-2) var(--space-3);
		border: 1px solid var(--color-border);
		border-left: 4px solid var(--_c);
		border-radius: var(--radius-md, 0.5rem);
		background: var(--color-surface);
		font-size: var(--text-sm);
	}
	header {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.close {
		margin-left: auto;
	}
	.swatch {
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--_c);
	}
	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.shift {
		width: 8rem;
		text-align: center;
		font-variant-numeric: tabular-nums;
	}
	.shift--bad {
		border-color: var(--color-danger);
	}
	.tools {
		display: contents;
	}
	.notes {
		display: grid;
		gap: var(--space-1);
	}
	.scope {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}
	p {
		margin: 0;
	}
	.from {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.muted {
		color: var(--color-text-muted);
	}
	.off {
		visibility: hidden;
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
