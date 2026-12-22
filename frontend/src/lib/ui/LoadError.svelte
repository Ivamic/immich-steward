<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- What a page could not read, with the button to ask for it again. -->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Icon from './Icon.svelte';

	let { text, onretry }: { text: string; onretry?: () => void } = $props();
</script>

<div class="load-error" role="alert">
	<span>{text}</span>
	{#if onretry}
		<button type="button" class="st-btn st-btn--sm" onclick={onretry}>
			<Icon name="refresh-cw" size={14} />
			{m.gallery_month_retry()}
		</button>
	{/if}
</div>

<style>
	.load-error {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-3);
		margin: var(--space-3) 0;
		color: var(--color-danger-text);
	}
</style>
