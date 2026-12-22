<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- A hat on the logo for the winter holidays: beside the link of the logo, not in it, so that the
     logo still leads to the gallery. Only an ornament: nothing for a screen reader or the Tab key. -->
<script lang="ts">
	import { page } from '$app/state';
	import type { Snippet } from 'svelte';
	import { isFestive, snow } from './festive.js';

	let { children }: { children: Snippet } = $props();

	// Asked again on every page: a tab may stay open past the last day.
	const festive = $derived(Boolean(page.url) && isFestive(new Date()));
	let snowing = $state(false);

	function shake() {
		if (!matchMedia('(prefers-reduced-motion: reduce)').matches) snowing = true;
	}
	function fall(canvas: HTMLCanvasElement) {
		return { destroy: snow(canvas, () => (snowing = false)) };
	}
</script>

<span class="hatted">
	{@render children()}
	{#if festive}
		<button type="button" class="hat" tabindex="-1" aria-hidden="true" onclick={shake}>
			<svg viewBox="0 0 24 20">
				<path
					d="M3 15C4.5 7 9 2.5 14.5 3c3 .3 5 2.5 6 5.5l-3-.8c1 2.3 1.5 4.6 1.5 7.3z"
					fill="#d42f3a"
				/>
				<rect
					x="1.5"
					y="13.5"
					width="19"
					height="5"
					rx="2.5"
					fill="#fff"
					stroke="#b9c4d0"
					stroke-width=".8"
				/>
				<circle cx="20.5" cy="9.5" r="2.6" fill="#fff" stroke="#b9c4d0" stroke-width=".8" />
			</svg>
		</button>
	{/if}
</span>
{#if snowing}
	<canvas class="snow" aria-hidden="true" use:fall></canvas>
{/if}

<style>
	.hatted {
		position: relative;
		display: inline-flex;
		flex-shrink: 0;
	}
	/* On the top left corner of the mark, a little askew. */
	.hat {
		position: absolute;
		top: -9px;
		left: -7px;
		width: 24px;
		height: 20px;
		min-height: 0;
		padding: 0;
		border: 0;
		background: none;
		cursor: pointer;
		transform: rotate(-14deg);
	}
	.hat svg {
		display: block;
		width: 100%;
		height: 100%;
	}
	.snow {
		position: fixed;
		inset: 0;
		z-index: calc(var(--z-tooltip) + 1);
		width: 100%;
		height: 100%;
		pointer-events: none;
	}
</style>
