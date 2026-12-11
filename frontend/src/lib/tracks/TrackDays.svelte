<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The days a track device has points on (D-329), by month: each opens the Day, says how many
     of the photos of that day are to place, and which cameras went with the device that day
     (joined for that day only, and taken off as easily). -->
<script lang="ts">
	import { resolve } from '$app/paths';
	import { getTrackDays, type TrackCamera, type TrackDay } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { byMonth, daysShown, monthOf } from './tracks.js';

	let {
		deviceId,
		cameras,
		cameraName,
		span = null,
		version,
		busy,
		onclearspan,
		onlink,
		onunlink
	}: {
		deviceId: string;
		cameras: TrackCamera[];
		cameraName: (value: string) => string;
		/** Only the days of a file. */
		span?: { name: string; from: string; to: string } | null;
		/** Changes when the devices were loaded again: the days too. */
		version: number;
		busy: boolean;
		onclearspan: () => void;
		onlink: (day: string, camera: string) => void;
		onunlink: (day: string, camera: string) => void;
	} = $props();

	let days = $state<TrackDay[] | null>(null);
	let error = $state<string | null>(null);
	let unlocatedOnly = $state(false);

	$effect(() => {
		void version;
		const id = deviceId;
		getTrackDays(id)
			.then((found) => {
				if (id === deviceId) {
					days = found.days;
					error = null;
				}
			})
			.catch((e) => (error = errorMessage(e)));
	});

	const shown = $derived(days ? daysShown(days, span, unlocatedOnly) : []);
	const months = $derived(byMonth(shown, (d) => monthOf(d.day)));

	const monthName = new Intl.DateTimeFormat(getLocale(), { month: 'long', year: 'numeric' });
	const dayName = new Intl.DateTimeFormat(getLocale(), {
		weekday: 'short',
		day: 'numeric',
		month: 'short'
	});
	const count = new Intl.NumberFormat(getLocale());

	function monthLabel(month: string | null): string {
		if (!month) return '';
		const [y, mo] = month.split('-').map(Number);
		return monthName.format(new Date(y, mo - 1, 1));
	}

	/** The cameras with no photo that day, not joined: by name. */
	function otherCameras(d: TrackDay): string[] {
		const taken = new Set([...d.cameras, ...d.shot.map((c) => c.camera)]);
		return cameras
			.map((c) => c.value)
			.filter((c) => !taken.has(c))
			.sort((a, b) => cameraName(a).localeCompare(cameraName(b)));
	}

	function dayLabel(day: string): string {
		const [y, mo, d] = day.split('-').map(Number);
		return dayName.format(new Date(y, mo - 1, d));
	}
</script>

<div class="days">
	<div class="toolbar">
		<label class="st-check st-check--sm">
			<input type="checkbox" bind:checked={unlocatedOnly} />
			<span>{m.tracks_days_unlocated_only()}</span>
		</label>
		{#if span}
			<span class="st-chip">
				{m.tracks_days_of_file({ name: span.name })}
				<button
					type="button"
					class="st-iconbtn st-iconbtn--sm"
					aria-label={m.tracks_days_all()}
					title={m.tracks_days_all()}
					onclick={onclearspan}
				>
					<Icon name="x" size={12} />
				</button>
			</span>
		{/if}
	</div>
	{#if error}
		<p class="error" role="alert">{error}</p>
	{:else if days === null}
		<p class="hint"><span class="st-spin"></span></p>
	{:else if !shown.length}
		<p class="hint">{m.tracks_days_none()}</p>
	{/if}
	{#each months as group, i (group.month)}
		<details open={i === 0}>
			<summary>
				<Icon name="chevron-right" size={14} />
				<span class="month">{monthLabel(group.month)}</span>
				<span class="hint">
					{m.tracks_days_count({ count: String(group.items.length) })}
					{#if group.items.some((d) => d.unlocated)}
						· {m.tracks_days_to_place({
							count: count.format(group.items.reduce((n, d) => n + d.unlocated, 0))
						})}
					{/if}
				</span>
			</summary>
			<ul>
				{#each group.items as d (d.day)}
					{@const shot = d.shot.filter((c) => !d.cameras.includes(c.camera))}
					{@const others = otherCameras(d)}
					<li>
						<a class="day" href={resolve('/day/[date]', { date: d.day })}>
							<Icon name="calendar" size={14} />{dayLabel(d.day)}
						</a>
						<span class="hint">{m.tracks_points({ count: count.format(d.points) })}</span>
						{#if d.photos}
							<span class="photos">
								{m.tracks_day_photos({ count: count.format(d.photos) })}
								{#if d.unlocated}
									<span class="st-badge st-badge--warning">
										{m.tracks_days_to_place({ count: count.format(d.unlocated) })}
									</span>
								{/if}
							</span>
						{/if}
						<span class="chips">
							{#each d.cameras as camera (camera)}
								<span class="st-chip">
									<Icon name="camera" size={14} />
									{cameraName(camera)}
									<button
										type="button"
										class="st-iconbtn st-iconbtn--sm"
										title={m.tracks_camera_remove({ camera: cameraName(camera) })}
										aria-label={m.tracks_camera_remove({ camera: cameraName(camera) })}
										disabled={busy}
										onclick={() => onunlink(d.day, camera)}
									>
										<Icon name="x" size={12} />
									</button>
								</span>
							{/each}
							{#if shot.length || others.length}
								<span class="st-input st-input--sm st-input--select">
									<select
										aria-label={m.tracks_camera_add()}
										title={m.tracks_cameras_hint()}
										disabled={busy}
										value=""
										onchange={(e) => {
											const camera = e.currentTarget.value;
											e.currentTarget.value = '';
											if (camera) onlink(d.day, camera);
										}}
									>
										<option value="" disabled>{m.tracks_camera_add()}</option>
										<!-- Those with photos that day first (50 cameras are no list to pick from). -->
										{#if shot.length}
											<optgroup label={m.tracks_cameras_shot()}>
												{#each shot as one (one.camera)}
													<option value={one.camera}
														>{m.tracks_camera_photos({
															camera: cameraName(one.camera),
															count: count.format(one.photos)
														})}</option
													>
												{/each}
											</optgroup>
										{/if}
										{#if others.length}
											<optgroup label={m.tracks_cameras_other()}>
												{#each others as camera (camera)}
													<option value={camera}>{cameraName(camera)}</option>
												{/each}
											</optgroup>
										{/if}
									</select>
									<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
								</span>
							{/if}
						</span>
					</li>
				{/each}
			</ul>
		</details>
	{/each}
</div>

<style>
	.days {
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
	li,
	.chips,
	.photos,
	.day {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.day {
		gap: var(--space-1);
		min-width: 8rem;
		font-weight: 600;
	}
	summary {
		cursor: pointer;
		list-style: none;
		padding: var(--space-1) 0;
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
	ul {
		margin: 0;
		padding: 0 0 0 var(--space-5);
		list-style: none;
	}
	li {
		padding: var(--space-1) 0;
		border-top: var(--border-width) solid var(--color-border);
	}
	.chips {
		margin-left: auto;
	}
	.hint {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
