<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The large preview of a long press on a tile: over the gallery, until the pointer is let go
     (or Esc). The thumbnail, already loaded, stands in until the preview arrives. A video plays at
     once, in a loop: muted, or with its sound when so set and the browser lets it. A 360 degree
     photo turns slowly as a sphere (D-305); flat, as it is, if the sphere cannot be shown. A Live
     Photo plays its moving part once, muted, then stays still (D-311). -->
<script lang="ts">
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import { thumbnailUrl, videoUrl, type AssetItem, type Turn } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import SphereView from '#lib/SphereView.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { takenTitle } from './month.js';

	let {
		item,
		turn = 0,
		onclose
	}: {
		item: AssetItem;
		/** Show the photo turned this many degrees clockwise (as the page turns it). */
		turn?: Turn;
		onclose: () => void;
	} = $props();

	let loaded = $state(false);
	let player = $state<HTMLVideoElement>();
	// Why a video plays without its sound: turned off in the settings, or refused by the browser.
	let silent = $state<'setting' | 'browser' | null>(null);

	// Not the autoplay attribute: a browser that refuses the sound would not start it at all.
	$effect(() => {
		if (!player) return;
		const video = player;
		const sound = accountSettings.values.video_sound;
		video.muted = !sound;
		silent = sound ? null : 'setting';
		video.play().catch(() => {
			video.muted = true;
			silent = 'browser';
			video.play().catch(() => {});
		});
	});
	// A Live Photo moves once: shown while it plays, over the still photo.
	let moving = $state(false);
	const live = $derived(item.live === true && item.type === 'IMAGE' && turn === 0);
	// A 360 degree photo is shown as a sphere, unless that failed.
	let flat = $state(false);
	const sphere = $derived(item.spherical === true && item.type === 'IMAGE' && !flat);
	// Width over height; 4:3 while unknown; a sphere is looked at through a wide window.
	const ratio = $derived.by(() => {
		if (sphere) return 16 / 9;
		const shown = item.width && item.height ? item.width / item.height : 4 / 3;
		return turn === 90 || turn === 270 ? 1 / shown : shown;
	});
</script>

<svelte:window
	onpointerup={onclose}
	onpointercancel={onclose}
	onkeydown={(e) => {
		if (e.key === 'Escape') {
			e.preventDefault();
			onclose();
		}
	}}
	onwheel={onclose}
/>

<div class="peek" role="dialog" aria-modal="true" aria-label={item.file_name}>
	<figure>
		<div class="frame" style:--ratio={ratio}>
			<img class="small" src={thumbnailUrl(item.id, 'thumbnail', turn, item.version)} alt="" />
			{#if item.type === 'VIDEO'}
				<!-- Videos of a library have no captions to offer. -->
				<!-- svelte-ignore a11y_media_has_caption -->
				<video
					bind:this={player}
					class="large"
					class:loaded
					src={videoUrl(item.id)}
					poster={thumbnailUrl(item.id, 'preview', 0, item.version)}
					loop
					playsinline
					aria-label={item.file_name}
					onloadeddata={() => (loaded = true)}
				></video>
				{#if silent}
					<span class="silent">
						<Icon name="volume-x" size={14} />
						{silent === 'setting' ? m.peek_sound_off_setting() : m.peek_sound_off_browser()}
					</span>
				{/if}
			{:else}
				<img
					class="large"
					class:loaded
					src={thumbnailUrl(item.id, 'preview', turn, item.version)}
					alt={item.file_name}
					onload={() => (loaded = true)}
				/>
				{#if live}
					<video
						class="large motion"
						class:loaded={moving}
						src={videoUrl(item.id)}
						autoplay
						muted
						playsinline
						aria-hidden="true"
						onplaying={() => (moving = true)}
						onended={() => (moving = false)}
					></video>
				{/if}
				{#if sphere}
					<SphereView
						src={thumbnailUrl(item.id, 'preview', 0, item.version)}
						label={item.file_name}
						spin
						still
						onerror={() => (flat = true)}
					/>
				{/if}
			{/if}
		</div>
		<figcaption>
			<span>{takenTitle(item.local_taken_at)}</span>
			<span class="name">{item.file_name}</span>
		</figcaption>
	</figure>
</div>

<style>
	.peek {
		position: fixed;
		inset: 0;
		z-index: var(--z-dialog);
		display: grid;
		place-items: center;
		padding: 5vmin;
		background: oklch(0 0 0 / 0.72);
		user-select: none;
		-webkit-touch-callout: none;
		animation: peek-in var(--motion-fast) var(--ease-out);
	}
	figure {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: var(--space-2);
		max-width: 100%;
		max-height: 100%;
		margin: 0;
	}
	.frame {
		position: relative;
		/* As large as fits: 90 % of the width, or of the height less the caption. */
		width: min(90vw, calc((90vh - 3rem) * var(--ratio)));
		aspect-ratio: var(--ratio);
		border-radius: var(--radius-md);
		overflow: hidden;
		background: var(--gray-900);
		box-shadow: var(--shadow-lg);
	}
	img,
	video {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: contain;
		pointer-events: none;
	}
	/* Why there is no sound: over the corner of the video. */
	.silent {
		position: absolute;
		right: var(--space-2);
		bottom: var(--space-2);
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		padding: 2px var(--space-2);
		border-radius: var(--radius-full);
		background: oklch(0 0 0 / 0.6);
		color: var(--gray-0);
		font-size: var(--text-xs);
	}
	.small {
		filter: blur(6px);
	}
	.large {
		opacity: 0;
		transition: opacity var(--motion-fast);
	}
	.large.loaded {
		opacity: 1;
	}
	figcaption {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: var(--space-1) var(--space-3);
		color: var(--gray-0);
		font-size: var(--text-sm);
	}
	.name {
		opacity: 0.75;
	}
	@keyframes peek-in {
		from {
			opacity: 0;
		}
	}
</style>
