<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The files of a track device (D-329), by month, in the order chosen and found by name: each
     opens its Day, or its days when it has more than one; moved to another device or deleted. -->
<script lang="ts">
	import { resolve } from '$app/paths';
	import type { TrackDevice, TrackFile } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Icon from '#lib/ui/Icon.svelte';
	import TrackShift from './TrackShift.svelte';
	import { byMonth, FILE_ORDERS, monthOf, sortFiles, type FileOrder } from './tracks.js';

	let {
		files,
		others,
		busy,
		period,
		onshowdays,
		onmove,
		ondelete,
		onshift
	}: {
		files: TrackFile[];
		/** The other devices, to move a file to. */
		others: TrackDevice[];
		busy: boolean;
		period: (from: string | null, to: string | null) => string;
		onshowdays: (file: TrackFile) => void;
		onmove: (file: TrackFile, deviceId: string) => void;
		ondelete: (file: TrackFile) => void;
		/** The time of a file was shifted: its points moved. */
		onshift: () => void;
	} = $props();

	let order = $state<FileOrder>('new');
	let query = $state('');

	const sorted = $derived(sortFiles(files, order, query));
	// By the month of the first point; by the month of loading when sorted so; by name, one list.
	const groups = $derived(
		order === 'name'
			? [{ month: null, items: sorted }]
			: byMonth(sorted, (f) => monthOf(order === 'loaded' ? f.created_at : f.start_at))
	);

	const monthName = new Intl.DateTimeFormat(getLocale(), { month: 'long', year: 'numeric' });
	const count = new Intl.NumberFormat(getLocale());
	const ORDER_LABELS: Record<FileOrder, () => string> = {
		new: m.tracks_order_new,
		old: m.tracks_order_old,
		loaded: m.tracks_order_loaded,
		name: m.tracks_order_name
	};

	function monthLabel(month: string | null): string {
		if (!month) return order === 'name' ? '' : m.tracks_no_date();
		const [y, mo] = month.split('-').map(Number);
		return monthName.format(new Date(y, mo - 1, 1));
	}
</script>

<div class="files">
	{#if files.length > 1}
		<div class="toolbar">
			<span class="st-input st-input--sm search">
				<Icon name="search" size={14} />
				<input
					type="search"
					placeholder={m.tracks_files_search()}
					aria-label={m.tracks_files_search()}
					bind:value={query}
				/>
			</span>
			<span class="st-input st-input--sm st-input--select">
				<select aria-label={m.tracks_order()} bind:value={order}>
					{#each FILE_ORDERS as one (one)}
						<option value={one}>{ORDER_LABELS[one]()}</option>
					{/each}
				</select>
				<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
			</span>
		</div>
	{/if}
	{#if !sorted.length}
		<p class="hint">{m.tracks_files_none()}</p>
	{/if}
	{#each groups as group, i (group.month)}
		<details open={i === 0 || groups.length === 1 || query !== ''}>
			{#if group.month !== null || order !== 'name'}
				<summary>
					<Icon name="chevron-right" size={14} />
					<span class="month">{monthLabel(group.month)}</span>
					<span class="hint">{m.tracks_files_count({ count: String(group.items.length) })}</span>
				</summary>
			{:else}
				<summary class="hidden">{m.tracks_files()}</summary>
			{/if}
			<table>
				<tbody>
					{#each group.items as file (file.id)}
						<tr>
							<td class="name" title={file.name}>{file.name}</td>
							<td class="when">{period(file.start_at, file.end_at)}</td>
							<td class="count">
								{m.tracks_file_points({
									points: count.format(file.points),
									added: count.format(file.added)
								})}
							</td>
							<td class="file-actions">
								<TrackShift {file} disabled={busy} onchange={onshift} />
								{#if file.days === 1 && file.first_day}
									<a
										class="st-btn st-btn--ghost st-btn--sm"
										href={resolve('/day/[date]', { date: file.first_day })}
										title={m.tracks_open_day()}
									>
										<Icon name="calendar" size={14} />{m.tracks_open_day()}
									</a>
								{:else if file.days > 1}
									<button
										type="button"
										class="st-btn st-btn--ghost st-btn--sm"
										onclick={() => onshowdays(file)}
									>
										<Icon name="calendar" size={14} />{m.tracks_days_count({
											count: String(file.days)
										})}
									</button>
								{/if}
								{#if others.length}
									<span class="st-input st-input--sm st-input--select">
										<select
											aria-label={m.tracks_file_move()}
											disabled={busy}
											value=""
											onchange={(e) => {
												const target = e.currentTarget.value;
												e.currentTarget.value = '';
												if (target) onmove(file, target);
											}}
										>
											<option value="" disabled>{m.tracks_file_move()}</option>
											{#each others as other (other.id)}
												<option value={other.id}>{other.name}</option>
											{/each}
										</select>
										<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
									</span>
								{/if}
								<button
									type="button"
									class="st-iconbtn st-iconbtn--sm"
									title={m.tracks_file_delete()}
									aria-label={m.tracks_file_delete()}
									disabled={busy}
									onclick={() => ondelete(file)}
								>
									<Icon name="trash-2" size={14} />
								</button>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</details>
	{/each}
</div>

<style>
	.files {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	p {
		margin: 0;
	}
	.toolbar,
	summary,
	.file-actions {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.search {
		flex: 1;
		min-width: 12rem;
		gap: var(--space-1);
	}
	.search input {
		flex: 1;
	}
	summary {
		cursor: pointer;
		list-style: none;
		padding: var(--space-1) 0;
	}
	summary.hidden {
		display: none;
	}
	summary::-webkit-details-marker {
		display: none;
	}
	summary :global(svg) {
		transition: transform var(--duration-fast, 0.15s);
	}
	details[open] > summary :global(svg) {
		transform: rotate(90deg);
	}
	.month {
		font-weight: 600;
		text-transform: capitalize;
	}
	table {
		width: 100%;
		border-collapse: collapse;
	}
	td {
		padding: var(--space-1) var(--space-2) var(--space-1) 0;
		border-top: var(--border-width) solid var(--color-border);
		vertical-align: middle;
	}
	.name {
		max-width: 16rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.count,
	.when {
		color: var(--color-text-muted);
		white-space: nowrap;
	}
	.file-actions {
		justify-content: flex-end;
	}
	.hint {
		color: var(--color-text-muted);
	}
</style>
