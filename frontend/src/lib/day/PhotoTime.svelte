<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The time a photo was really taken, in the clock panel of its camera (D-332): the time of its
     clock with the shift tried. Typed, it gives the shift (the time shown on a photo of the
     phone's clock, say); a shift moved by the buttons moves it. Both ways, tried at once. -->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { shiftByTime, timeWithShift } from './day.js';

	let {
		name,
		clock,
		shift,
		disabled = false,
		onshift
	}: {
		name: string;
		/** The time of the photo by the clock of its camera (YYYY-MM-DDTHH:MM:SS). */
		clock: string;
		shift: number;
		disabled?: boolean;
		onshift: (shift: number) => void;
	} = $props();

	const shown = $derived(timeWithShift(clock, shift));
</script>

<label class="time" title={m.day_photo_time_hint()}>
	{m.day_photo_time({ photo: name })}
	<input
		class="st-input st-input--sm"
		type="time"
		step="1"
		value={shown}
		{disabled}
		onchange={(e) => {
			const next = shiftByTime(clock, shift, e.currentTarget.value);
			if (next !== null && next !== shift) onshift(next);
		}}
	/>
</label>

<style>
	.time {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		white-space: nowrap;
	}
	input {
		width: 8rem;
		font-variant-numeric: tabular-nums;
	}
</style>
