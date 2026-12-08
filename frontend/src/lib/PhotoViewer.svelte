<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The photo in full size over the page. A click on the photo switches between "fit the screen"
  and actual size (scrollable); Esc, the close button or a click beside the photo closes it.
  A 360 degree photo (`sphere`) fills the screen as a sphere to look around in instead (D-305).
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import SphereView from '#lib/SphereView.svelte';
	import { tick } from 'svelte';

	let {
		src,
		alt,
		sphere,
		onclose
	}: {
		src: string;
		alt: string;
		/** Show the photo as a sphere: starting from this picture (the preview), then `src`. */
		sphere?: string;
		onclose: () => void;
	} = $props();
	// The sphere failed: the photo is shown flat.
	let flat = $state(false);

	let dialog: HTMLDialogElement;
	let closeButton: HTMLButtonElement;
	let frame: HTMLDivElement;
	let actualSize = $state(false);
	let loaded = $state(false);

	$effect(() => {
		dialog.showModal();
		// Otherwise the photo gets the focus ring.
		closeButton.focus();
		return () => dialog.close();
	});

	/** Switches the size; on zooming in, the clicked spot stays under the pointer. */
	async function toggle(event: MouseEvent) {
		const image = event.currentTarget as HTMLElement;
		const box = image.getBoundingClientRect();
		const x = (event.clientX - box.left) / box.width;
		const y = (event.clientY - box.top) / box.height;
		actualSize = !actualSize;
		if (!actualSize) return;
		await tick();
		const zoomed = image.getBoundingClientRect();
		frame.scrollLeft += zoomed.left + x * zoomed.width - event.clientX;
		frame.scrollTop += zoomed.top + y * zoomed.height - event.clientY;
	}
</script>

<dialog
	bind:this={dialog}
	aria-label={alt}
	oncancel={(e) => {
		e.preventDefault();
		onclose();
	}}
	onclick={(e) => e.target === e.currentTarget && onclose()}
>
	<div
		bind:this={frame}
		class="frame"
		class:actual={actualSize}
		role="presentation"
		onclick={(e) => e.target === e.currentTarget && onclose()}
	>
		{#if sphere && !flat}
			<SphereView src={sphere} full={src} label={alt} onerror={() => (flat = true)} />
		{:else}
			{#if !loaded}<p class="loading">{m.photo_viewer_loading()}</p>{/if}
			<button
				type="button"
				class="image"
				title={actualSize ? m.photo_viewer_fit() : m.photo_viewer_actual()}
				onclick={toggle}
			>
				<img {src} {alt} onload={() => (loaded = true)} />
			</button>
		{/if}
	</div>
	<button
		bind:this={closeButton}
		type="button"
		class="close"
		aria-label={m.save_dismiss()}
		onclick={onclose}>×</button
	>
</dialog>

<style>
	dialog {
		width: 100vw;
		height: 100vh;
		max-width: none;
		max-height: none;
		margin: 0;
		padding: 0;
		border: none;
		background: rgb(0 0 0 / 0.92);
	}
	dialog::backdrop {
		background: transparent;
	}
	.frame {
		position: relative;
		width: 100%;
		height: 100%;
		display: flex;
		overflow: auto;
	}
	.image {
		/* Centers a photo smaller than the screen; a bigger one scrolls from its edge. */
		margin: auto;
		padding: 0;
		border: none;
		background: none;
		cursor: zoom-in;
	}
	.frame.actual .image {
		cursor: zoom-out;
	}
	.frame:not(.actual) img {
		display: block;
		max-width: 100vw;
		max-height: 100vh;
	}
	.frame.actual img {
		display: block;
		max-width: none;
		max-height: none;
	}
	.loading {
		position: absolute;
		color: #fff;
	}
	.close {
		position: fixed;
		top: 0.75rem;
		right: 1rem;
		border: none;
		background: rgb(0 0 0 / 0.5);
		color: #fff;
		font-size: 2rem;
		line-height: 1;
		padding: 0.2rem 0.6rem;
		border-radius: 0.4rem;
		cursor: pointer;
	}
</style>
