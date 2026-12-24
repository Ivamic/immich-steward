<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- What is new in one or more versions (D-339): a few points in the language of the UI, the rest
     on the page of the release. Plain text only: some of it comes from GitHub. -->
<script lang="ts">
	import { REPOSITORY, releaseTag } from '#lib/about.js';
	import type { VersionNews } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';

	let {
		news,
		update = false,
		onclose
	}: {
		news: VersionNews[];
		/** They are still to be installed: how to. */
		update?: boolean;
		onclose: () => void;
	} = $props();

	const HOW = `${REPOSITORY}/blob/main/docs/updating.md`;
	const page = (version: string) => {
		const tag = releaseTag(version);
		return tag ? `${REPOSITORY}/releases/tag/${tag}` : `${REPOSITORY}/releases`;
	};
</script>

<!-- eslint-disable svelte/no-navigation-without-resolve -- pages on GitHub -->
<Dialog title={m.updates_whats_new()} icon="sparkles" {onclose}>
	<div class="news">
		{#each news as { version, items } (version)}
			{@const own = items[getLocale()]}
			<section>
				<h3>{m.whats_new_version({ version })}</h3>
				<ul lang={own ? undefined : 'en'}>
					{#each own ?? items.en as text, i (i)}<li>{text}</li>{/each}
				</ul>
				<a href={page(version)} target="_blank" rel="noopener">
					{m.whats_new_details()}<Icon name="external-link" size={12} />
				</a>
			</section>
		{/each}
	</div>

	{#snippet footer()}
		{#if update}
			<a class="st-btn st-btn--secondary" href={HOW} target="_blank" rel="noopener">
				{m.whats_new_how()}<Icon name="external-link" size={14} />
			</a>
		{/if}
		<button type="button" class="st-btn st-btn--primary" onclick={onclose}>
			{m.day_links_close()}
		</button>
	{/snippet}
</Dialog>

<style>
	.news {
		display: grid;
		gap: var(--space-5);
	}
	section {
		display: grid;
		gap: var(--space-2);
	}
	h3,
	ul {
		margin: 0;
	}
	h3 {
		font-size: var(--text-base);
	}
	ul {
		display: grid;
		gap: var(--space-2);
		padding-inline-start: var(--space-5);
	}
	section a {
		display: inline-flex;
		align-items: center;
		justify-self: start;
		gap: var(--space-1);
		font-size: var(--text-sm);
	}
</style>
