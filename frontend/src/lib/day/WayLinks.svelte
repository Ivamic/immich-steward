<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The cameras of the account that went along the way of another camera on the day (D-336): a
     photo without a location is set on the way of its own camera, and of the ways checked here
     only. Several people with cameras walk apart and meet again: each goes on their own way
     unless told otherwise. One whose photos with a location already lie on it is marked so. -->
<script lang="ts">
	import { setWayAlong, type DayWay } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';

	let {
		day,
		way,
		label,
		cameras,
		color,
		disabled = false,
		onchange
	}: {
		day: string;
		way: DayWay;
		/** The name of the camera of the way (with its owner, a partner's). */
		label: string;
		/** The account's own cameras of the day, but the camera of the way. */
		cameras: { camera: string; label: string }[];
		color: string;
		disabled?: boolean;
		onchange: () => void;
	} = $props();

	let busy = $state(false);
	let error = $state<string | null>(null);

	async function set(camera: string, on: boolean) {
		busy = true;
		error = null;
		try {
			await setWayAlong(day, way, camera, on);
			onchange();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<div class="links" role="group" aria-label={m.day_way_with({ camera: label })} style:--_c={color}>
	<span class="label" title={m.day_way_with_hint()}>
		<Icon name="camera" size={14} />{m.day_way_with({ camera: label })}
	</span>
	{#each cameras as one (one.camera)}
		<label class="st-check st-check--sm">
			<input
				type="checkbox"
				checked={way.cameras.includes(one.camera)}
				disabled={disabled || busy}
				onchange={(e) => set(one.camera, e.currentTarget.checked)}
			/>
			<span>{one.label}</span>
			{#if way.likely.includes(one.camera)}
				<span class="st-badge st-badge--info" title={m.day_way_likely_hint()}
					>{m.day_track_likely()}</span
				>
			{/if}
		</label>
	{/each}
	{#if error}<span class="error" role="alert">{error}</span>{/if}
</div>

<style>
	.links {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-3);
		font-size: var(--text-sm);
	}
	.label {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		font-weight: 600;
		color: var(--_c);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
