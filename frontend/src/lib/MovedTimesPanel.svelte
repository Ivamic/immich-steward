<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The photos Immich shows moved from their camera clock (D-322): a camera without a time zone, a
  location set later, and Immich takes the clock for UTC. Fixed in Immich by a button: their
  date written with the offset of their zone. Shown only when there are some.
-->
<script lang="ts">
	import { resolve } from '$app/paths';
	import { fixMovedTimes, getMovedTimes, type MovedTimes } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Icon from '#lib/ui/Icon.svelte';

	const POLL_MS = 2000;

	let moved = $state<MovedTimes | null>(null);
	let error = $state<string | null>(null);
	let asking = $state(false);

	const numbers = new Intl.NumberFormat(getLocale());
	// The times arrive without a zone: shown as they are.
	const times = new Intl.DateTimeFormat(getLocale(), {
		dateStyle: 'medium',
		timeStyle: 'medium',
		timeZone: 'UTC'
	});
	const time = (value: string) => times.format(new Date(value + 'Z'));

	async function load() {
		try {
			moved = await getMovedTimes();
			error = null;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		load();
	});
	$effect(() => {
		if (!moved?.fixing) return;
		const timer = setInterval(load, POLL_MS);
		return () => clearInterval(timer);
	});

	async function fix() {
		asking = true;
		try {
			await fixMovedTimes();
			await load();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			asking = false;
		}
	}

	const last = $derived(moved?.last ?? null);
</script>

{#if moved && (moved.count || moved.fixing || last)}
	<section aria-labelledby="moved-times">
		<h2 id="moved-times">{m.moved_times_heading()}</h2>
		{#if moved.count}
			<p>{m.moved_times_intro({ count: numbers.format(moved.count) })}</p>
			<ul class="list">
				<li class="head">
					<span>{m.moved_times_file()}</span>
					<span>{m.moved_times_clock()}</span>
					<span>{m.moved_times_shown()}</span>
				</li>
				{#each moved.photos as photo (photo.id)}
					<li>
						<a href={resolve('/photo/[id]', { id: photo.id })}>{photo.file_name}</a>
						<span>{time(photo.clock)}</span>
						<span class="shown"
							>{time(photo.shown)}{#if photo.time_zone}&nbsp;({photo.time_zone}){/if}</span
						>
					</li>
				{/each}
			</ul>
			{#if moved.count > moved.photos.length}
				<p class="muted">
					{m.moved_times_more({ count: numbers.format(moved.count - moved.photos.length) })}
				</p>
			{/if}
		{:else if !moved.fixing}
			<p class="muted">{m.moved_times_none()}</p>
		{/if}
		{#if moved.fixing}
			<div class="st-progress st-progress--indeterminate" role="status">
				<div class="st-progress__row">{m.moved_times_fixing()}</div>
				<div class="st-progress__track"><div class="st-progress__bar"></div></div>
			</div>
		{:else if last}
			<p class="muted" role="status">
				{m.moved_times_last({
					fixed: numbers.format(Number(last.fixed ?? 0)),
					failed: numbers.format(Number(last.failed ?? 0))
				})}
			</p>
		{/if}
		{#if moved.count && !moved.fixing}
			<div class="buttons">
				<button
					type="button"
					class="st-btn st-btn--primary"
					disabled={asking}
					title={m.moved_times_fix_hint()}
					onclick={fix}
				>
					<Icon name="clock" />{m.moved_times_fix()}
				</button>
			</div>
		{/if}
		{#if error}<p class="error" role="alert">{error}</p>{/if}
	</section>
{/if}

<style>
	section {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
		margin-bottom: var(--space-10);
	}
	h2,
	p {
		margin: 0;
	}
	.list {
		margin: 0;
		padding: 0;
		list-style: none;
		max-height: 20rem;
		overflow-y: auto;
		font-size: var(--text-sm);
	}
	.list li {
		display: grid;
		grid-template-columns: minmax(8rem, 1.5fr) 1fr 1fr;
		gap: var(--space-3);
		padding: var(--space-1) 0;
		border-bottom: 1px solid var(--color-border);
	}
	.list .head {
		color: var(--color-text-muted);
		position: sticky;
		top: 0;
		background: var(--color-bg);
	}
	.shown {
		color: var(--color-text-muted);
	}
	.muted {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	.buttons {
		display: flex;
		gap: var(--space-2);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
