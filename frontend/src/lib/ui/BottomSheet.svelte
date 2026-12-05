<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- A sheet that rises from the bottom of a phone screen over the page (a native modal
     <dialog>: focus stays inside, the back gesture's Esc closes it). Closes also on a tap above
     it. -->
<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		label,
		onclose,
		children
	}: {
		label: string;
		onclose: () => void;
		children: Snippet;
	} = $props();

	let dialog: HTMLDialogElement;

	$effect(() => {
		dialog.showModal();
		return () => dialog.close();
	});
</script>

<dialog
	bind:this={dialog}
	class="sheet"
	aria-label={label}
	oncancel={(e) => {
		e.preventDefault();
		onclose();
	}}
	onclick={(e) => {
		if (e.target === e.currentTarget) onclose();
	}}
>
	<div class="grip" aria-hidden="true"></div>
	{@render children()}
</dialog>

<style>
	.sheet {
		inset: auto 0 0;
		display: flex;
		flex-direction: column;
		width: 100%;
		max-width: none;
		max-height: 88dvh;
		margin: 0;
		padding: 0;
		border: 0;
		border-radius: var(--radius-lg) var(--radius-lg) 0 0;
		background: var(--color-surface);
		color: var(--color-text);
		box-shadow: var(--shadow-lg);
		animation: rise var(--motion-base) var(--ease-out);
	}
	.sheet::backdrop {
		background: var(--color-scrim);
	}
	.grip {
		flex-shrink: 0;
		width: 2.5rem;
		height: 4px;
		margin: var(--space-2) auto 0;
		border-radius: var(--radius-full);
		background: var(--color-border);
	}
	@keyframes rise {
		from {
			transform: translateY(100%);
		}
	}
</style>
