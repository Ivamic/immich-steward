<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The time of the photos of a camera written in Immich with the shift of its clock (D-322, 3b),
  under its clock panel on the Day: over the photos of the day or of the periods of its shift,
  after a preview (how many, by day, a few as they are and as they will be, and those left out),
  and undone. The account's own cameras only: a partner's photos cannot be written.
-->
<script lang="ts">
	import {
		getLatestTimeWrite,
		previewTimeWrite,
		undoTimeWrite,
		writeTimes,
		type TimeWriteLatest,
		type TimeWritePreview,
		type TimeWriteRange
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Icon from '#lib/ui/Icon.svelte';

	let {
		camera,
		day,
		periods = null,
		disabled = false,
		ondone
	}: {
		camera: string;
		/** The photos of the camera on the day, by its clock. */
		day: TimeWriteRange;
		/** The periods of the shift the photos of the day fall in, by its clock; null: none. */
		periods?: TimeWriteRange | null;
		/** A shift tried and not set yet: set it first. */
		disabled?: boolean;
		/** Written or undone: the day again. */
		ondone: () => void;
	} = $props();

	const POLL_MS = 1000;

	let scope = $state<'day' | 'periods'>('day');
	let preview = $state<TimeWritePreview | null>(null);
	let latest = $state<TimeWriteLatest | null>(null);
	let busy = $state(false);
	let error = $state<string | null>(null);

	const range = $derived(scope === 'periods' && periods ? periods : day);
	const numbers = new Intl.NumberFormat(getLocale());
	const times = new Intl.DateTimeFormat(getLocale(), {
		dateStyle: 'short',
		timeStyle: 'medium',
		timeZone: 'UTC'
	});
	const days = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeZone: 'UTC' });
	// The times arrive without a zone: shown as they read.
	const time = (value: string) => times.format(new Date(value.slice(0, 19) + 'Z'));
	const dayText = (value: string) => days.format(new Date(value + 'T00:00:00Z'));

	async function loadLatest() {
		try {
			latest = await getLatestTimeWrite(camera);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		void camera;
		preview = null;
		latest = null;
		loadLatest();
	});
	// While a job works on it: how far, then the day again.
	$effect(() => {
		if (!latest?.working) return;
		const timer = setInterval(async () => {
			await loadLatest();
			if (!latest?.working) ondone();
		}, POLL_MS);
		return () => clearInterval(timer);
	});
	$effect(() => {
		void range;
		preview = null;
	});

	async function act(action: () => Promise<unknown>) {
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

	const look = () => act(async () => (preview = await previewTimeWrite(range)));
	const write = () =>
		act(async () => {
			await writeTimes(range);
			preview = null;
			await loadLatest();
		});
	const undo = () =>
		act(async () => {
			if (!latest) return;
			await undoTimeWrite({ batch_id: latest.batch_id });
			await loadLatest();
		});

	const SKIPPED: Record<string, () => string> = {
		videos: m.time_write_skipped_videos,
		rough: m.time_write_skipped_rough,
		changed: m.time_write_skipped_changed,
		written: m.time_write_skipped_written,
		no_shift: m.time_write_skipped_no_shift
	};
	const skipped = $derived(Object.entries(preview?.skipped ?? {}).filter(([, n]) => n > 0));
	const count = (value: number | undefined) => numbers.format(Number(value ?? 0));
	const undoable = $derived(latest !== null && !latest.working && latest.written > latest.undone);
</script>

<!-- Seldom wanted: folded, open while something of it goes on. -->
<details class="write" aria-label={m.time_write_heading()} open={!!latest?.working || undoable}>
	<summary>
		<Icon name="chevron-right" size={14} /><Icon name="clock" size={14} /><strong
			>{m.time_write_heading()}</strong
		>
	</summary>
	{#if disabled}
		<p class="muted">{m.time_write_set_first()}</p>
	{:else}
		<div class="row">
			{#if periods}
				<span class="st-input st-input--sm st-input--select">
					<select bind:value={scope} disabled={busy} aria-label={m.time_write_scope()}>
						<option value="day">{m.time_write_scope_day()}</option>
						<option value="periods">{m.time_write_scope_periods()}</option>
					</select>
				</span>
			{/if}
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={busy || !!latest?.working}
				title={m.time_write_look_hint()}
				onclick={look}
			>
				{m.time_write_look()}
			</button>
		</div>
	{/if}
	{#if preview}
		<div class="preview" role="status">
			{#if preview.count}
				<p>{m.time_write_count({ count: count(preview.count) })}</p>
				{#if preview.days.length > 1}
					<ul class="days">
						{#each preview.days as d (d.day)}
							<li>{dayText(d.day)}: {count(d.count)}</li>
						{/each}
					</ul>
				{/if}
				<ul class="samples">
					{#each preview.samples as s (s.asset_id)}
						<li>
							<span class="file">{s.file_name}</span>
							<span>{time(s.now)} → {time(s.then)}</span>
						</li>
					{/each}
				</ul>
			{:else}
				<p>{m.time_write_nothing()}</p>
			{/if}
			{#if skipped.length}
				<p class="muted">
					{m.time_write_skipped()}
					{skipped.map(([why, n]) => `${(SKIPPED[why] ?? (() => why))()}: ${count(n)}`).join(', ')}
				</p>
			{/if}
			<div class="row">
				{#if preview.count}
					<button
						type="button"
						class="st-btn st-btn--primary st-btn--sm"
						disabled={busy}
						onclick={write}
					>
						<Icon name="check" size={14} />{m.time_write_do({ count: count(preview.count) })}
					</button>
				{/if}
				<button
					type="button"
					class="st-btn st-btn--sm"
					disabled={busy}
					onclick={() => (preview = null)}>{m.time_write_cancel()}</button
				>
			</div>
		</div>
	{/if}
	{#if latest?.working}
		<div class="st-progress st-progress--indeterminate" role="status">
			<div class="st-progress__row">
				{latest.working === 'undo' ? m.time_write_undoing() : m.time_write_writing()}
				{#if latest.progress}
					{count(
						(latest.progress.written ?? latest.progress.undone ?? 0) +
							(latest.progress.changed ?? 0) +
							(latest.progress.failed ?? 0)
					)}/{count(latest.progress.total)}
				{/if}
			</div>
			<div class="st-progress__track"><div class="st-progress__bar"></div></div>
		</div>
	{:else if latest?.result}
		<p class="muted" role="status">
			{latest.action === 'undo'
				? m.time_write_last_undo({
						undone: count(latest.result.undone),
						changed: count(latest.result.changed),
						failed: count(latest.result.failed)
					})
				: m.time_write_last({
						written: count(latest.result.written),
						changed: count(latest.result.changed),
						failed: count(latest.result.failed)
					})}
		</p>
	{:else if latest?.error}
		<p class="error" role="alert">{latest.error}</p>
	{/if}
	{#if undoable}
		<div class="row">
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={busy}
				title={m.time_write_undo_hint()}
				onclick={undo}
			>
				<Icon name="rotate-ccw" size={14} />{m.time_write_undo({
					count: count(latest!.written - latest!.undone)
				})}
			</button>
		</div>
	{/if}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
</details>

<style>
	.write {
		padding-top: var(--space-2);
		border-top: 1px solid var(--color-border);
		font-size: var(--text-sm);
	}
	.write > :global(* + *) {
		margin-top: var(--space-2);
	}
	summary {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		cursor: pointer;
		list-style: none;
	}
	summary::-webkit-details-marker {
		display: none;
	}
	summary :global(svg) {
		color: var(--color-text-muted);
	}
	summary > :global(svg:first-child) {
		transition: transform var(--duration-fast, 0.15s);
	}
	.write[open] > summary > :global(svg:first-child) {
		transform: rotate(90deg);
	}
	p {
		margin: 0;
	}
	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.preview {
		display: grid;
		gap: var(--space-1);
	}
	.days,
	.samples {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.days {
		display: flex;
		flex-wrap: wrap;
		gap: 0 var(--space-3);
		color: var(--color-text-muted);
	}
	.samples li {
		display: flex;
		flex-wrap: wrap;
		gap: 0 var(--space-2);
		font-variant-numeric: tabular-nums;
	}
	.file {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		color: var(--color-text-muted);
	}
	.muted {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
