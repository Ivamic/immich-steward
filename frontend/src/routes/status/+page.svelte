<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The state of the app (Processing before 0.18): the server and its setup first, then the
     library and the workers. In both modes: what works and what to fix is not work on the photos. -->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import LibraryPanel from '#lib/LibraryPanel.svelte';
	import MovedTimesPanel from '#lib/MovedTimesPanel.svelte';
	import { serverStatus } from '#lib/serverStatus.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';
	import WorkersPanel from '#lib/WorkersPanel.svelte';
	import { displayVersion } from '#lib/versions.js';

	const SHARED_MEMORY_DOCS =
		'https://github.com/Ivamic/immich-steward/blob/main/docs/troubleshooting.md#the-database-ran-out-of-shared-memory';
	const SHM_FIX = `  db:\n    shm_size: 256mb`;
	const COLLATION_DOCS =
		'https://github.com/Ivamic/immich-steward/blob/main/docs/troubleshooting.md#the-databases-collation-version-changed';
	const COLLATION_FIX =
		'docker compose exec db psql -U steward -d steward -c "REINDEX DATABASE steward;"\n' +
		'docker compose exec db psql -U steward -d steward -c "ALTER DATABASE steward REFRESH COLLATION VERSION;"';

	const when = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeStyle: 'short' });

	const health = $derived(serverStatus.health);
	const sharedMemory = $derived(health?.database.shared_memory_errors ?? 0);

	$effect(() => {
		serverStatus.refresh();
	});
</script>

<h1>{m.nav_status()}</h1>

<section class="server">
	<h2>{m.status_heading()}</h2>

	{#if serverStatus.loading && !health && serverStatus.coreReachable}
		<p>{m.status_loading()}</p>
	{:else}
		<dl>
			<dt>{m.status_core()}</dt>
			<dd class:bad={!serverStatus.coreReachable}>
				{health && serverStatus.coreReachable
					? m.status_core_ok({ version: displayVersion(health.version) })
					: m.status_core_unreachable()}
			</dd>

			{#if health && serverStatus.coreReachable}
				<dt>{m.status_immich()}</dt>
				<dd class:bad={!health.immich.reachable || !health.immich.supported}>
					{#if !health.immich.configured}
						{m.status_immich_not_configured()}
					{:else if !health.immich.reachable}
						{m.status_immich_unreachable()}
					{:else if !health.immich.supported}
						{m.status_immich_unsupported({ version: health.immich.version ?? '?' })}
					{:else}
						{m.status_immich_ok({ version: health.immich.version ?? '?' })}
					{/if}
				</dd>

				<dt>{m.status_database()}</dt>
				<dd
					class:bad={!health.database.ok}
					class:warn={health.database.ok && (sharedMemory > 0 || health.database.collation_changed)}
				>
					{health.database.ok
						? m.status_database_ok({ version: health.database.server_version ?? '?' })
						: m.status_database_unreachable({ code: health.database.error ?? '?' })}
				</dd>

				{#if health.database.ok}
					<dt>{m.status_pgvector()}</dt>
					<dd class:bad={!health.database.pgvector_version}>
						{health.database.pgvector_version
							? m.status_pgvector_ok({ version: health.database.pgvector_version })
							: m.status_pgvector_missing()}
					</dd>
				{/if}
			{/if}
		</dl>

		{#if health && sharedMemory > 0}
			<div class="st-banner st-banner--warning" role="status">
				<Icon name="triangle-alert" size={16} />
				<div class="st-banner__body">
					<p class="st-banner__title">{m.status_shm_title()}</p>
					<p>
						{m.status_shm_seen({
							count: String(sharedMemory),
							time: health.database.shared_memory_last_at
								? when.format(new Date(health.database.shared_memory_last_at))
								: '?'
						})}
					</p>
					<p>{m.status_shm_fix()}</p>
					<pre>{SHM_FIX}</pre>
					<p>{m.status_shm_then()}</p>
					<p>
						<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the docs on GitHub -->
						<a href={SHARED_MEMORY_DOCS} target="_blank" rel="noopener">{m.status_shm_docs()}</a>
					</p>
				</div>
			</div>
		{/if}

		{#if health && health.database.ok && health.database.collation_changed}
			<div class="st-banner st-banner--warning" role="status">
				<Icon name="triangle-alert" size={16} />
				<div class="st-banner__body">
					<p class="st-banner__title">{m.status_collation_title()}</p>
					<p>{m.status_collation_body()}</p>
					<pre>{COLLATION_FIX}</pre>
					<p>
						<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the docs on GitHub -->
						<a href={COLLATION_DOCS} target="_blank" rel="noopener">{m.status_shm_docs()}</a>
					</p>
				</div>
			</div>
		{/if}
	{/if}

	<button
		type="button"
		class="st-btn st-btn--sm"
		onclick={() => serverStatus.refresh()}
		disabled={serverStatus.loading}>{m.status_refresh()}</button
	>
</section>

<LibraryPanel />

<MovedTimesPanel />

<WorkersPanel />

<style>
	.server {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: var(--space-3);
		margin-bottom: var(--space-10);
	}
	h2 {
		margin: 0;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 0.5rem 1.5rem;
		margin: 0;
	}
	dt {
		font-weight: 600;
	}
	dd {
		margin: 0;
		color: var(--color-success-text);
	}
	dd.warn {
		color: var(--color-warning-text);
	}
	dd.bad {
		color: var(--color-danger-text);
	}
	.st-banner {
		align-self: stretch;
	}
	.st-banner p {
		margin: 0 0 var(--space-1);
	}
	pre {
		margin: 0 0 var(--space-1);
		font-family: var(--font-mono);
		font-size: var(--text-sm);
	}
</style>
