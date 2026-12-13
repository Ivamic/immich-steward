<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The cameras of the account that went with a track of the day (D-330): only those checked get
     their photos of the day set on it; on another day a camera may have gone with another. One
     whose photos with a location already lie on the track is marked so. -->
<script lang="ts">
	import { linkTrackCamera, unlinkTrackCamera, type DayTrack } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import TrackShift from '#lib/tracks/TrackShift.svelte';

	let {
		day,
		track,
		cameras,
		color,
		disabled = false,
		onchange,
		toPlace,
		onplace
	}: {
		day: string;
		track: DayTrack;
		/** The account's own cameras of the day. */
		cameras: { camera: string; label: string }[];
		color: string;
		disabled?: boolean;
		onchange: () => void;
		/** How many photos of the camera without a location the track gives a point. */
		toPlace: (camera: string) => number;
		/** Those points as pins not confirmed yet. */
		onplace: (camera: string) => void;
	} = $props();

	let busy = $state(false);
	let error = $state<string | null>(null);

	async function set(camera: string, on: boolean) {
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

<div
	class="links"
	role="group"
	aria-label={m.day_track_with({ track: track.name })}
	style:--_c={color}
>
	<span class="label" title={m.day_track_with_hint()}>
		<Icon name="route" size={14} />{m.day_track_with({ track: track.name })}
	</span>
	{#each cameras as one (one.camera)}
		<label class="st-check st-check--sm">
			<input
				type="checkbox"
				checked={track.cameras.includes(one.camera)}
				disabled={disabled || busy}
				onchange={(e) => set(one.camera, e.currentTarget.checked)}
			/>
			<span>{one.label}</span>
			{#if track.likely.includes(one.camera)}
				<span class="st-badge st-badge--info" title={m.day_track_likely_hint()}
					>{m.day_track_likely()}</span
				>
			{/if}
		</label>
		<!-- Always there for a camera joined: it comes and goes with no jump of the page. -->
		{#if track.cameras.includes(one.camera)}
			<button
				type="button"
				class="st-btn st-btn--sm"
				title={m.day_track_place_hint()}
				disabled={disabled || !toPlace(one.camera)}
				onclick={() => onplace(one.camera)}
			>
				<Icon name="map-pin" size={14} />{m.day_track_place({
					count: String(toPlace(one.camera))
				})}
			</button>
		{/if}
	{/each}
	{#if !track.cameras.length}
		<span class="none">{m.day_track_none_joined()}</span>
	{/if}
	{#if error}<span class="error" role="alert">{error}</span>{/if}
	<!-- Its time, if it is off (D-334): the shift of each file it comes from that day. -->
	<span class="shifts">
		{#each track.files as file (file.id)}
			<TrackShift {file} named={track.files.length > 1} {disabled} {onchange} />
		{/each}
	</span>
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
	.shifts {
		display: inline-flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin-left: auto;
	}
	.none {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
