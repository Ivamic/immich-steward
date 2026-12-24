<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Taking away the locations of the photos of the Day (D-356): only those set in Steward, or all
     but those the camera recorded. Nothing is chosen beforehand; the last clear of the day can be
     undone from here, also after the page was left. -->
<script lang="ts">
	import {
		clearLocations,
		getLatestClear,
		previewClear,
		undoClear,
		type ClearPreview,
		type ClearWhat,
		type LatestClear,
		type LocationsCleared
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { saves } from '#lib/saves.svelte.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { onMount } from 'svelte';

	let {
		date,
		ids,
		shown,
		checked,
		onchange,
		onclose
	}: {
		date: string;
		/** The photos it is about, the copies laid on them too. */
		ids: string[];
		/** How many of them the list shows. */
		shown: number;
		/** They are those checked in the list, not the whole day. */
		checked: boolean;
		/** Cleared or put back: the day again. */
		onchange: () => void;
		onclose: () => void;
	} = $props();

	let preview = $state<ClearPreview | null>(null);
	let latest = $state<LatestClear | null>(null);
	let what = $state<ClearWhat | null>(null);
	let busy = $state(false);
	let cleared = $state<LocationsCleared | null>(null);
	let undone = $state<{ undone: number; changed: number } | null>(null);
	let error = $state<string | null>(null);

	const numbers = new Intl.NumberFormat(getLocale());
	const count = (n: number) => numbers.format(n);
	const when = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeStyle: 'short' });

	async function look() {
		// Places saved a moment ago go first: they would come after the clear otherwise.
		await saves.finish();
		[preview, latest] = await Promise.all([
			ids.length ? previewClear(ids) : { located: 0, steward: 0 },
			getLatestClear(date)
		]);
	}

	async function act(action: () => Promise<void>) {
		if (busy) return;
		busy = true;
		error = null;
		try {
			await action();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	onMount(() => void act(look));

	const clear = () =>
		act(async () => {
			if (!what) return;
			cleared = undone = null;
			try {
				cleared = await clearLocations(ids, what, date);
				what = null;
			} finally {
				// Some may be cleared also when it stopped half way.
				onchange();
			}
			await look();
		});

	const undo = () =>
		act(async () => {
			if (!latest) return;
			cleared = undone = null;
			try {
				undone = await undoClear(latest.batch_id);
			} finally {
				onchange();
			}
			await look();
		});

	const choices = $derived(
		preview
			? [
					{
						what: 'steward' as const,
						label: m.day_clear_steward({ count: count(preview.steward) }),
						hint: m.day_clear_steward_hint(),
						none: preview.steward === 0
					},
					{
						what: 'not_camera' as const,
						label: m.day_clear_not_camera(),
						hint: m.day_clear_not_camera_hint({ count: count(preview.located) }),
						none: preview.located === 0
					}
				]
			: []
	);
</script>

<!-- Open until the answer comes: it says what was done. -->
<Dialog title={m.day_clear_title()} icon="map-pin-off" onclose={() => busy || onclose()}>
	<div class="clear">
		<p>
			{checked
				? m.day_clear_scope_checked({ count: count(shown) })
				: m.day_clear_scope_day({ count: count(shown) })}
		</p>
		{#if preview}
			{#if preview.located === 0}
				<p class="muted">{m.day_clear_none()}</p>
			{:else}
				<fieldset disabled={busy} aria-label={m.day_clear_title()}>
					{#each choices as choice (choice.what)}
						<label class="choice" class:none={choice.none}>
							<input
								type="radio"
								name="day-clear"
								value={choice.what}
								bind:group={what}
								disabled={choice.none}
								aria-describedby="day-clear-{choice.what}"
							/>
							<span>
								{choice.label}
								<span class="muted hint" id="day-clear-{choice.what}">{choice.hint}</span>
							</span>
						</label>
					{/each}
				</fieldset>
			{/if}
		{/if}
		{#if busy}
			<div class="st-progress st-progress--indeterminate" role="status">
				<div class="st-progress__row">{m.day_clear_working()}</div>
				<div class="st-progress__track"><div class="st-progress__bar"></div></div>
			</div>
		{:else if cleared}
			<p role="status">
				{m.day_clear_done({
					emptied: count(cleared.emptied),
					restored: count(cleared.restored),
					kept: count(cleared.kept)
				})}
				{#if cleared.failed}
					<strong class="error">{m.day_clear_failed({ count: count(cleared.failed) })}</strong>
				{/if}
			</p>
		{:else if undone}
			<p role="status">
				{m.day_clear_undone({ undone: count(undone.undone), changed: count(undone.changed) })}
			</p>
		{/if}
		{#if latest && !busy}
			<p class="last">
				<span class="muted">
					{m.day_clear_last({
						when: when.format(new Date(latest.at)),
						count: count(latest.photos)
					})}
				</span>
				<button type="button" class="st-btn st-btn--sm" onclick={undo}>
					<Icon name="undo-2" size={14} />{m.day_clear_undo()}
				</button>
			</p>
		{/if}
		{#if error}<p class="error" role="alert">{error}</p>{/if}
	</div>

	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" disabled={busy} onclick={onclose}>
			{m.day_links_close()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--primary"
			disabled={busy || what === null}
			onclick={clear}
		>
			{m.day_clear_do()}
		</button>
	{/snippet}
</Dialog>

<style>
	.clear {
		display: grid;
		gap: var(--space-3);
	}
	p {
		margin: 0;
	}
	fieldset {
		display: grid;
		gap: var(--space-3);
		margin: 0;
		padding: 0;
		border: none;
	}
	.choice {
		display: flex;
		align-items: flex-start;
		gap: var(--space-2);
		cursor: pointer;
	}
	.choice input {
		flex: none;
		margin-top: 0.2em;
	}
	.none {
		color: var(--color-text-muted);
		cursor: default;
	}
	.hint {
		display: block;
		font-size: var(--text-sm);
	}
	.muted {
		color: var(--color-text-muted);
	}
	.last {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	.last button {
		margin-left: auto;
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
