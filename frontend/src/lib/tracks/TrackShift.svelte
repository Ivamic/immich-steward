<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The shift of the time of a track file (D-334), typed as the shift of a camera's clock: for a
     track whose time is off (a zone taken wrong, a clock off). Its points are moved at once. -->
<script lang="ts">
	import { shiftTrackFile } from '#lib/api.js';
	import { parseShift, shiftText } from '#lib/day/day.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';

	let {
		file,
		named = false,
		disabled = false,
		onchange
	}: {
		file: { id: string; name: string; shift_s: number; added?: number };
		/** With the name of the file before it (a day of several files). */
		named?: boolean;
		disabled?: boolean;
		onchange: () => void;
	} = $props();

	let text = $state('');
	let typed = $state(false);
	let busy = $state(false);
	let error = $state<string | null>(null);
	let lost = $state(0);

	$effect(() => {
		if (!typed) text = shiftText(file.shift_s);
	});
	const bad = $derived(typed && parseShift(text) === null);

	async function apply() {
		const value = parseShift(text);
		typed = false;
		if (value === null || value === file.shift_s) {
			text = shiftText(file.shift_s);
			return;
		}
		busy = true;
		error = null;
		lost = 0;
		try {
			const before = file.added;
			const { added } = await shiftTrackFile(file.id, value);
			if (before !== undefined && added < before) lost = before - added;
			onchange();
		} catch (e) {
			error = errorMessage(e);
			text = shiftText(file.shift_s);
		} finally {
			busy = false;
		}
	}
</script>

<span class="track-shift">
	<label title={m.track_shift_hint()}>
		<span class="label">{named ? m.track_shift_of({ file: file.name }) : m.track_shift()}</span>
		<input
			class="st-input st-input--sm shift"
			class:shift--bad={bad}
			class:shift--set={file.shift_s !== 0}
			aria-label={m.track_shift_of({ file: file.name })}
			disabled={disabled || busy}
			bind:value={text}
			oninput={() => (typed = true)}
			onchange={apply}
			onkeydown={(e) => {
				if (e.key === 'Enter') apply();
				if (e.key === 'Escape') {
					typed = false;
					text = shiftText(file.shift_s);
				}
			}}
		/>
	</label>
	{#if lost}<span class="note" role="status">{m.track_shift_lost({ count: String(lost) })}</span
		>{/if}
	{#if error}<span class="error" role="alert">{error}</span>{/if}
</span>

<style>
	.track-shift {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	label {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}
	.label {
		color: var(--color-text-muted);
	}
	.shift {
		width: 7rem;
		text-align: center;
		font-variant-numeric: tabular-nums;
	}
	.shift--set {
		font-weight: 600;
	}
	.shift--bad {
		border-color: var(--color-danger);
	}
	.note {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
