<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The tracks of the day a camera of the account went with (D-329): checked, its photos of this
     day are set by that track first; on another day the camera may have gone with another. Taken
     off as easily. -->
<script lang="ts">
	import { linkTrackCamera, unlinkTrackCamera, type DayTrack } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';

	let {
		day,
		camera,
		tracks,
		disabled = false,
		onchange
	}: {
		day: string;
		camera: string;
		tracks: DayTrack[];
		disabled?: boolean;
		onchange: () => void;
	} = $props();

	let busy = $state(false);
	let error = $state<string | null>(null);

	async function set(track: DayTrack, on: boolean) {
		busy = true;
		error = null;
		try {
			await (on ? linkTrackCamera : unlinkTrackCamera)(track.device_id, camera, day);
			onchange();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<div class="links" role="group" aria-label={m.day_track_with()}>
	<span class="label" title={m.day_track_with_hint()}>{m.day_track_with()}</span>
	{#each tracks as track (track.device_id)}
		<label class="st-check st-check--sm">
			<input
				type="checkbox"
				checked={track.cameras.includes(camera)}
				disabled={disabled || busy}
				onchange={(e) => set(track, e.currentTarget.checked)}
			/>
			<span>{track.name}</span>
		</label>
	{/each}
	{#if error}<span class="error" role="alert">{error}</span>{/if}
</div>

<style>
	.links {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-3);
		font-size: var(--text-sm);
	}
	.label {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
