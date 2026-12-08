<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The account at the end of the header (D-303): the first letter in a circle and the name, cut
     with "…" past about 180 px; in a narrower header the letter alone. Opens a small menu with
     signing out. Closes on a click outside and on Esc. -->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';

	let { name, onsignout }: { name: string; onsignout: () => void } = $props();

	let open = $state(false);
	let root: HTMLDivElement | undefined = $state();
	const letter = $derived(name.trim().charAt(0).toLocaleUpperCase() || '?');

	function closeOutside(event: PointerEvent) {
		if (open && root && !root.contains(event.target as Node)) open = false;
	}

	function closeOnEscape(event: KeyboardEvent) {
		if (!open || event.key !== 'Escape') return;
		event.preventDefault();
		open = false;
		root?.querySelector('button')?.focus();
	}
</script>

<svelte:window onpointerdown={closeOutside} onkeydown={closeOnEscape} />

<div class="account" bind:this={root}>
	<button
		type="button"
		class="trigger"
		aria-haspopup="menu"
		aria-expanded={open}
		aria-label={m.account_menu({ name })}
		title={name}
		onclick={() => (open = !open)}
	>
		<span class="letter" aria-hidden="true">{letter}</span>
		<span class="name">{name}</span>
		<Icon name="chevron-down" size={14} />
	</button>
	{#if open}
		<div class="panel" role="menu" aria-label={name}>
			<span class="full">{name}</span>
			<button
				type="button"
				role="menuitem"
				class="st-btn st-btn--ghost st-btn--sm"
				onclick={() => {
					open = false;
					onsignout();
				}}
			>
				<Icon name="log-out" size={14} />
				{m.auth_sign_out()}
			</button>
		</div>
	{/if}
</div>

<style>
	.account {
		position: relative;
	}
	.trigger {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		height: 34px;
		min-height: 0;
		max-width: 180px;
		padding: 0 var(--space-2) 0 4px;
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-full);
		background: var(--color-surface);
		color: var(--color-text);
		font: inherit;
		font-size: var(--text-sm);
		cursor: pointer;
	}
	.trigger:hover {
		background: var(--color-surface-hover, var(--color-surface-sunken));
	}
	.trigger:focus-visible {
		outline: none;
		box-shadow: var(--focus-ring);
	}
	.letter {
		display: inline-grid;
		place-items: center;
		flex-shrink: 0;
		width: 26px;
		height: 26px;
		border-radius: var(--radius-full);
		background: var(--color-accent-subtle);
		color: var(--color-accent-text);
		font-weight: var(--weight-semibold);
	}
	.name {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.panel {
		position: absolute;
		right: 0;
		top: calc(100% + var(--space-2));
		z-index: var(--z-dropdown);
		display: flex;
		flex-direction: column;
		align-items: stretch;
		gap: var(--space-2);
		min-width: 12rem;
		max-width: 20rem;
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface-raised);
		box-shadow: var(--shadow-lg);
	}
	.full {
		overflow-wrap: anywhere;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
	}
	/* A narrower header: the letter alone. */
	@media (max-width: 90rem) {
		.name {
			display: none;
		}
		.trigger {
			padding-inline-end: var(--space-1);
		}
	}
</style>
