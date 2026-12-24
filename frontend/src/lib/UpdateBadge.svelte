<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- In the header, until looked at or closed: what is new after an update of the app; else that a
     newer release is out, with what is new in it (a link to its page when that is not known). -->
<script lang="ts">
	import type { VersionNews } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { updates } from '#lib/updates.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import WhatsNewDialog from '#lib/WhatsNewDialog.svelte';

	let shown = $state<{ news: VersionNews[]; update: boolean } | null>(null);

	function showInstalled() {
		shown = { news: updates.unseen, update: false };
		updates.markSeen();
	}

	// Twice a day the core asks GitHub; an open tab looks again every few hours.
	const REFRESH_MS = 3 * 60 * 60_000;

	$effect(() => {
		updates.load();
		const timer = setInterval(() => updates.load(), REFRESH_MS);
		return () => clearInterval(timer);
	});
</script>

<!-- eslint-disable svelte/no-navigation-without-resolve -- release notes on GitHub -->
{#if updates.unseen.length}
	{@const label = m.whats_new_badge({ version: updates.unseen[0].version })}
	<span class="update">
		<button type="button" class="open" title={label} onclick={showInstalled}>
			<Icon name="sparkles" size={14} />
			<span class="text">{label}</span>
		</button>
		<button
			type="button"
			class="st-iconbtn st-iconbtn--sm"
			aria-label={m.whats_new_dismiss()}
			title={m.whats_new_dismiss()}
			onclick={() => updates.markSeen()}
		>
			<Icon name="x" size={12} />
		</button>
	</span>
{:else if updates.offered && updates.info?.url}
	{@const version = updates.offered}
	{@const news = updates.info.news}
	{@const title = `${m.update_badge({ version })}. ${m.update_badge_hint()}`}
	<span class="update">
		{#if news.length}
			<button type="button" class="open" {title} onclick={() => (shown = { news, update: true })}>
				<Icon name="refresh-cw" size={14} />
				<span class="text">{m.update_badge({ version })}</span>
			</button>
		{:else}
			<a class="open" href={updates.info.url} target="_blank" rel="noopener" {title}>
				<Icon name="refresh-cw" size={14} />
				<span class="text">{m.update_badge({ version })}</span>
			</a>
		{/if}
		<button
			type="button"
			class="st-iconbtn st-iconbtn--sm"
			aria-label={m.update_dismiss()}
			title={m.update_dismiss()}
			onclick={() => updates.dismiss(version)}
		>
			<Icon name="x" size={12} />
		</button>
	</span>
{/if}

{#if shown}
	<WhatsNewDialog {...shown} onclose={() => (shown = null)} />
{/if}

<style>
	.update {
		display: inline-flex;
		align-items: center;
		gap: var(--space-0-5);
		padding-inline-start: var(--space-2);
		border-radius: var(--radius-full);
		background: var(--color-accent-subtle);
		font-size: var(--text-sm);
		white-space: nowrap;
	}
	.open {
		padding: 0;
		border: none;
		background: none;
		font: inherit;
		cursor: pointer;
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		color: var(--color-accent-text);
		text-decoration: none;
	}
	.open:hover {
		text-decoration: underline;
	}
	/* Where the menu needs the room: the icon only; the version is in the tooltip. */
	@media (max-width: 100rem) {
		.text {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
			white-space: nowrap;
		}
	}
</style>
