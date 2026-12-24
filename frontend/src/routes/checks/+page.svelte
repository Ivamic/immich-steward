<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Checks (D-361): what does not fit in the library, for the user to look at. For now the places
     a camera seems to have jumped between. The cases on the left, the one looked at beside them; on
     a narrow screen one after the other. -->
<script lang="ts">
	import {
		getMapConfig,
		getPlaceCases,
		thumbnailUrl,
		type MapConfig,
		type PlaceCase
	} from '#lib/api.js';
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import CaseView from '#lib/checks/CaseView.svelte';
	import { reason } from '#lib/checks/checks.js';
	import { errorMessage } from '#lib/errors.js';
	import { thumbnail } from '#lib/gallery/thumbnail.js';
	import { galleryChanges } from '#lib/gallery/selection.svelte.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { formatDistance } from '#lib/suggestions/format.js';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';

	const LEAST = 2;
	const MOST = 10;

	let cases = $state.raw<PlaceCase[] | null>(null);
	let mapConfig = $state.raw<MapConfig | null>(null);
	let error = $state<string | null>(null);
	let saving = $state(false);
	const narrow = new MediaQuery('max-width: 60rem');
	const settings = $derived(accountSettings.values);
	const day = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeZone: 'UTC' });

	const okView = $derived(page.url.searchParams.get('view') === 'ok');
	const asked = $derived(page.url.searchParams.get('case'));
	const listed = $derived((cases ?? []).filter((c) => c.ok === okView));
	const count = (ok: boolean) => (cases ?? []).filter((c) => c.ok === ok).length;
	// The one asked for, also when it was answered since; beside the list the first one else.
	const current = $derived(
		(cases ?? []).find((c) => c.id === asked) ?? (narrow.current ? null : (listed[0] ?? null))
	);
	const groups = $derived(
		[
			{ title: m.checks_fast(), cases: listed.filter((c) => c.fast) },
			{ title: m.checks_slow(), cases: listed.filter((c) => !c.fast) }
		].filter((g) => g.cases.length)
	);

	let question = 0;
	async function load() {
		const mine = ++question;
		try {
			const found = await getPlaceCases();
			if (mine !== question) return;
			cases = found;
			error = null;
		} catch (e) {
			if (mine === question) error = errorMessage(e);
		}
	}

	$effect(() => {
		accountSettings.load();
		load();
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch(() => {
				// The photos and the places by name are there without the map.
			});
	});

	/** Moved or answered: the list again, and out of the case if it is not in it any more. */
	async function changed() {
		const was = current?.id;
		const ok = current?.ok;
		await load();
		const now = cases?.find((c) => c.id === was);
		if (asked && (!now || now.ok !== ok)) show(null, true);
	}

	// Locations saved, undone or marked, from here or a moment ago: the case may be over.
	let seen = galleryChanges.count;
	$effect(() => {
		if (galleryChanges.count === seen) return;
		seen = galleryChanges.count;
		untrack(changed);
	});

	function show(id: string | null, replace = !narrow.current) {
		const query = [okView ? 'view=ok' : '', id ? `case=${id}` : ''].filter(Boolean).join('&');
		goto(query ? resolve(`/checks?${query}`) : resolve('/checks'), { replace });
	}

	async function setRepeats(repeats: number) {
		if (saving) return;
		saving = true;
		try {
			await accountSettings.set({ check_repeats: repeats });
			await load();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			saving = false;
		}
	}
</script>

<div class="checks">
	{#if !narrow.current || !current}
		<section class="list" aria-label={m.nav_checks()}>
			<h1>{m.nav_checks()}</h1>
			<p class="muted">{m.checks_intro()}</p>
			<div class="st-seg" role="radiogroup" aria-label={m.nav_checks()}>
				<button
					type="button"
					role="radio"
					aria-checked={!okView}
					onclick={() => goto(resolve('/checks'), { replace: true })}
				>
					{m.checks_view_open()}
					{#if cases}<span class="count">{count(false)}</span>{/if}
				</button>
				<button
					type="button"
					role="radio"
					aria-checked={okView}
					onclick={() => goto(resolve('/checks?view=ok'), { replace: true })}
				>
					{m.checks_view_ok()}
					{#if cases}<span class="count">{count(true)}</span>{/if}
				</button>
			</div>
			<div class="setting">
				<div class="row">
					<span id="check-repeats">{m.checks_repeats()}</span>
					<span class="stepper" role="group" aria-labelledby="check-repeats">
						<button
							type="button"
							class="st-iconbtn st-iconbtn--sm"
							aria-label={m.checks_repeats_less()}
							disabled={saving || settings.check_repeats <= LEAST}
							onclick={() => setRepeats(settings.check_repeats - 1)}
						>
							<Icon name="minus" size={16} />
						</button>
						<output>{settings.check_repeats}</output>
						<button
							type="button"
							class="st-iconbtn st-iconbtn--sm"
							aria-label={m.checks_repeats_more()}
							disabled={saving || settings.check_repeats >= MOST}
							onclick={() => setRepeats(settings.check_repeats + 1)}
						>
							<Icon name="plus" size={16} />
						</button>
					</span>
				</div>
				<p class="muted">
					{settings.check_repeats <= LEAST ? m.checks_repeats_two() : m.checks_repeats_hint()}
				</p>
			</div>

			{#if error}<LoadError text={error} onretry={load} />{/if}
			{#each groups as group (group.title)}
				<h2>{group.title}</h2>
				<ul>
					{#each group.cases as of (of.id)}
						<li>
							<button
								type="button"
								class="case"
								aria-current={current?.id === of.id}
								onclick={() => show(of.id)}
							>
								<img use:thumbnail={thumbnailUrl(of.id, 'thumbnail', 0, null)} alt="" />
								<span>
									<strong
										>{day.format(new Date(`${of.first_at.slice(0, 19)}Z`))} · {formatDistance(
											of.distance_m
										)}</strong
									>
									<span>{reason(of)}</span>
									<span class="muted"
										>{of.camera}, {m.groups_photos({
											count: of.sides[0].photos + of.sides[1].photos
										})}</span
									>
								</span>
							</button>
						</li>
					{/each}
				</ul>
			{/each}
			{#if !cases && !error}
				<p class="muted" role="status">
					<span class="st-spin"><Icon name="loader-circle" size={14} /></span>
				</p>
			{:else if cases && !listed.length && narrow.current}
				{@render nothing()}
			{/if}
		</section>
	{/if}
	{#if current}
		<section class="case-view">
			{#if narrow.current}
				<div>
					<button type="button" class="st-btn st-btn--sm" onclick={() => show(null, true)}>
						<Icon name="arrow-left" size={14} />
						{m.checks_back()}
					</button>
				</div>
			{/if}
			{#key current.id}
				<CaseView of={current} {mapConfig} onchange={changed} />
			{/key}
		</section>
	{:else if cases && !narrow.current}
		{@render nothing()}
	{/if}
</div>

{#snippet nothing()}
	<EmptyState
		icon="check-check"
		title={okView ? m.checks_none_ok() : m.checks_none()}
		text={okView ? undefined : m.checks_none_text()}
	/>
{/snippet}

<style>
	.checks {
		display: grid;
		grid-template-columns: 22rem minmax(0, 1fr);
		align-items: start;
		gap: var(--space-6);
	}
	/* The list scrolls by itself beside a long case. */
	.list {
		position: sticky;
		top: calc(var(--header-height) + var(--space-6));
		max-height: calc(100dvh - var(--header-height) - 2 * var(--space-6));
		overflow-y: auto;
	}
	.case-view {
		display: grid;
		gap: var(--space-3);
		min-width: 0;
	}
	h1 {
		margin: 0 0 var(--space-2);
	}
	h2 {
		margin: var(--space-4) 0 var(--space-2);
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	p {
		margin: 0;
	}
	.muted {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.st-seg {
		margin-block: var(--space-3);
	}
	.count {
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	.setting {
		padding: var(--space-2) var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	.row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-2);
	}
	.stepper {
		display: inline-flex;
		align-items: center;
	}
	output {
		min-width: 1.5rem;
		text-align: center;
		font-variant-numeric: tabular-nums;
		font-weight: var(--weight-semibold);
	}
	ul {
		display: grid;
		gap: var(--space-2);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.case {
		display: grid;
		grid-template-columns: 4rem minmax(0, 1fr);
		align-items: start;
		gap: var(--space-3);
		width: 100%;
		height: auto;
		padding: var(--space-2);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
		color: var(--color-text);
		font: inherit;
		text-align: start;
		white-space: normal;
		cursor: pointer;
	}
	.case:hover {
		background: var(--color-surface-hover);
	}
	.case[aria-current='true'] {
		border-color: var(--color-accent);
		background: var(--color-surface-selected);
	}
	.case img {
		width: 4rem;
		height: 4rem;
		border-radius: var(--radius-sm);
		background: var(--color-skeleton);
		object-fit: cover;
	}
	.case span {
		display: block;
		font-size: var(--text-sm);
	}
	@media (max-width: 60rem) {
		.checks {
			grid-template-columns: minmax(0, 1fr);
		}
		.list {
			position: static;
			max-height: none;
		}
	}
</style>
