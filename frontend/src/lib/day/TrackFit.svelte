<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The shift of the clock of a camera found by a GPS track of the day (D-329): the one that
     lays the photos of the camera with a location nearest the track. Only offered: "Try" tries
     it on the day as a shift typed by hand, nothing is set until the clock is taken into
     account. -->
<script lang="ts">
	import { getTrackFit, type TrackFit } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { formatDistance } from '#lib/suggestions/format.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { shiftText } from './day.js';

	let {
		day,
		ownerId,
		camera,
		disabled = false,
		ontry
	}: {
		day: string;
		ownerId: string;
		camera: string;
		disabled?: boolean;
		ontry: (shift: number) => void;
	} = $props();

	let found = $state<TrackFit | null | undefined>(undefined);
	let busy = $state(false);
	let error = $state<string | null>(null);

	// Another camera or day: asked again.
	$effect(() => {
		void day;
		void ownerId;
		void camera;
		found = undefined;
		error = null;
	});

	async function look() {
		busy = true;
		error = null;
		try {
			found = (await getTrackFit(day, ownerId, camera)).fit;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	// Not clear: a shift an hour off lays the photos not much further.
	const unclear = $derived(
		found ? found.next_m !== null && found.next_m < Math.max(3 * found.median_m, 150) : false
	);
</script>

<div class="fit">
	<button
		type="button"
		class="st-btn st-btn--sm"
		disabled={disabled || busy}
		title={m.day_fit_hint()}
		onclick={look}
	>
		{#if busy}<span class="st-spin"></span>{:else}<Icon name="route" size={14} />{/if}
		{m.day_fit()}
	</button>
	{#if found}
		<span class="found" class:unclear>
			{m.day_fit_found({
				shift: shiftText(found.shift_s),
				device: found.device_name,
				anchors: String(found.anchors),
				median: formatDistance(found.median_m)
			})}
			{#if unclear && found.next_m !== null}
				<span class="warn">{m.day_fit_unclear({ next: formatDistance(found.next_m) })}</span>
			{/if}
		</span>
		<button
			type="button"
			class="st-btn st-btn--sm st-btn--primary"
			{disabled}
			onclick={() => found && ontry(found.shift_s)}>{m.day_fit_try()}</button
		>
	{:else if found === null}
		<span class="none">{m.day_fit_none()}</span>
	{/if}
	{#if error}<span class="error" role="alert">{error}</span>{/if}
</div>

<style>
	.fit {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	.none,
	.warn {
		color: var(--color-text-muted);
	}
	.unclear .warn {
		color: var(--color-warning-text);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
