<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Partners (D-269): who shares their photos with this user through Immich, and whether their
     photos with a location are suggestions for the user's own. Their photos are only read, never
     changed. Looks as the street-level sources above it. -->
<script lang="ts">
	import { getPartners, setPartnerUsed, type PartnerList } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';

	let list = $state<PartnerList | null>(null);
	let busy = $state<string | null>(null);
	let error = $state<string | null>(null);

	$effect(() => {
		getPartners()
			.then((found) => (list = found))
			.catch((e) => (error = errorMessage(e)));
	});

	async function use(accountId: string, used: boolean) {
		busy = accountId;
		try {
			await setPartnerUsed(accountId, used);
			if (list) {
				list = {
					...list,
					partners: list.partners.map((p) => (p.account_id === accountId ? { ...p, used } : p))
				};
			}
			error = null;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = null;
		}
	}
</script>

<section>
	<h2>{m.partners_heading()}</h2>
	<p class="hint">{m.partners_hint()}</p>
	{#if list && !list.allowed}
		<p class="note">{m.partners_no_permission({ permission: list.permission })}</p>
	{:else if list && !list.partners.length}
		<p class="note">{m.partners_none()}</p>
	{:else if list}
		{#each list.partners as partner (partner.immich_user_id)}
			<article class="partner" aria-busy={busy !== null && busy === partner.account_id}>
				<header>
					<h3>{partner.name}</h3>
					{#if partner.account_id}
						<span class="st-badge {partner.used ? 'st-badge--success' : 'st-badge--outline'}"
							>{partner.used ? m.partners_used() : m.partners_not_used()}</span
						>
						<label class="st-check st-check--sm">
							<input
								type="checkbox"
								checked={partner.used}
								disabled={busy !== null}
								onchange={(e) =>
									use(partner.account_id!, (e.currentTarget as HTMLInputElement).checked)}
							/>
							{m.partners_use()}
						</label>
					{:else}
						<span class="st-badge st-badge--outline">{m.partners_not_in_app()}</span>
					{/if}
				</header>
			</article>
		{/each}
	{/if}
	{#if error}
		<p class="error" role="alert">{error}</p>
	{/if}
</section>

<style>
	section {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
		max-width: 44rem;
		margin-bottom: var(--space-10);
	}
	h2,
	h3,
	p {
		margin: 0;
	}
	h3 {
		font-size: var(--text-base);
	}
	.hint,
	.note {
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	.partner {
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	.partner[aria-busy='true'] {
		opacity: 0.7;
	}
	header {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	header h3 {
		flex: 1;
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
