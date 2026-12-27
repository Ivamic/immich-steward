<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Placing photos of the Day by a track, opened from its lane: the photos without a location of
     the cameras that went with it are chosen from the start, those with one (D-356) only by the
     user. They go on the map as pins to confirm; nothing is written from here. What is seldom
     needed is folded: another camera that went along, and the time of the track. -->
<script lang="ts">
	import { SvelteSet } from 'svelte/reactivity';
	import {
		setDayGroup,
		type Day,
		type DayCamera,
		type DayMember,
		type DayMoved,
		type DaySuggestion,
		type DayTrack
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { formatDistance } from '#lib/suggestions/format.js';
	import TrackShift from '#lib/tracks/TrackShift.svelte';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { onTrack, recorded } from './day.js';
	import { members } from './links.js';

	let {
		day,
		track,
		label,
		colors,
		free,
		over,
		time = false,
		disabled = false,
		onplace,
		onlinks,
		onchange,
		onclose
	}: {
		day: Day;
		track: DayTrack;
		/** The name of a camera of the day. */
		label: (camera: DayCamera) => string;
		colors: Map<string, string>;
		/** The points the track has for the photos of a camera without a location, and for those
		 * that already have one; `camera`: the camera recorded it. */
		free: (camera: string) => DaySuggestion[];
		over: (camera: string) => { s: DayMoved; recorded: boolean }[];
		/** Opened for the time of the track. */
		time?: boolean;
		disabled?: boolean;
		onplace: (points: (DaySuggestion | DayMoved)[]) => void;
		/** The window of who was together. */
		onlinks: () => void;
		/** The day changed: a camera linked, the track moved in time. */
		onchange: () => void;
		onclose: () => void;
	} = $props();

	const own = $derived(members(day, label).filter((one) => one.own));
	const rows = $derived(
		track.cameras.map((camera) => {
			const one = own.find((o) => o.member.camera === camera);
			const points = over(camera);
			return {
				camera,
				label: one?.label ?? camera.split('\x1f').pop() ?? camera,
				color: one && colors.get(one.key),
				free: free(camera),
				over: points.map((p) => p.s),
				recorded: points.filter((p) => p.recorded).length,
				far: Math.max(10, ...points.map((p) => p.s.distance_m)),
				rest: onTrack(day, track, camera)
			};
		})
	);
	/** Not with the track that day: those that seem to have been first. */
	const others = $derived(
		own
			.filter((one) => !track.cameras.includes(one.member.camera ?? ''))
			.map((one) => ({ ...one, likely: track.likely.includes(one.member.camera ?? '') }))
			.sort((a, b) => Number(b.likely) - Number(a.likely))
	);

	// Without a location: all but those taken off. With one: only those asked for.
	const left = new SvelteSet<string>();
	const taken = new SvelteSet<string>();
	const chosen = $derived(
		rows.flatMap((row) => [
			...(left.has(row.camera) ? [] : row.free),
			...(taken.has(row.camera) ? row.over : [])
		])
	);

	const clock = new Intl.DateTimeFormat(getLocale(), { timeStyle: 'short', timeZone: 'UTC' });
	const spans = $derived(recorded(day, track));
	const spansText = $derived(
		spans
			.slice(0, 3)
			.map((run) => `${clock.format(run.from)}–${clock.format(run.to)}`)
			.join(', ') + (spans.length > 3 ? '…' : '')
	);

	let busy = $state(false);
	let error = $state<string | null>(null);
	async function join(member: DayMember) {
		busy = true;
		error = null;
		try {
			await setDayGroup(day.day, 'join', [member, { device_id: track.device_id }]);
			onchange();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
	const toggle = (set: SvelteSet<string>, camera: string, on: boolean) =>
		on ? set.add(camera) : set.delete(camera);
</script>

<Dialog title={m.day_place_title()} icon="map-pin" {onclose}>
	<div class="place">
		<p class="muted">{m.day_place_hint()}</p>
		<p class="track">
			<Icon name="route" size={14} />
			<strong>{track.name}</strong>
			<span class="muted">
				{spans.length ? m.day_place_recorded({ times: spansText }) : m.day_place_not_recorded()}
			</span>
		</p>

		{#if rows.length}
			<section aria-label={m.day_place_which()}>
				<h3>{m.day_place_which()}</h3>
				<ul>
					{#each rows as row (row.camera)}
						<li>
							<fieldset disabled={disabled || busy}>
								<legend>
									<span class="swatch" style:--_c={row.color ?? 'currentColor'}></span>{row.label}
								</legend>
								{#if row.free.length}
									<label class="st-check st-check--sm">
										<input
											type="checkbox"
											checked={!left.has(row.camera)}
											onchange={(e) => toggle(left, row.camera, !e.currentTarget.checked)}
										/>
										{m.day_place_free({ count: String(row.free.length) })}
									</label>
								{/if}
								{#if row.over.length}
									<label class="st-check st-check--sm">
										<input
											type="checkbox"
											checked={taken.has(row.camera)}
											onchange={(e) => toggle(taken, row.camera, e.currentTarget.checked)}
										/>
										<span>
											{m.day_place_over({ count: String(row.over.length) })}
											<span class="muted note">
												{m.day_place_far({ distance: formatDistance(row.far) })}
												{#if row.recorded}
													{m.day_track_over_camera({ count: String(row.recorded) })}
												{/if}
											</span>
										</span>
									</label>
								{/if}
								{#if !row.free.length && !row.over.length}
									<p class="muted note">{m.day_place_nothing()}</p>
								{/if}
								{#if row.rest.there}
									<p class="muted note">{m.day_place_there({ count: String(row.rest.there) })}</p>
								{/if}
								{#if row.rest.outside}
									<p class="muted note">
										{m.day_place_outside({ count: String(row.rest.outside) })}
									</p>
								{/if}
							</fieldset>
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if others.length}
			<!-- With no camera yet, this is the first step. -->
			<details open={!rows.length}>
				<summary>{rows.length ? m.day_place_another() : m.day_place_first()}</summary>
				<p class="muted note">{m.day_place_another_hint()}</p>
				<ul class="others">
					{#each others as one (one.key)}
						<li>
							<span class="swatch" style:--_c={colors.get(one.key) ?? 'currentColor'}></span>
							<span class="name">
								{one.label}
								{#if one.likely}<span class="muted note">{m.day_place_likely()}</span>{/if}
							</span>
							<button
								type="button"
								class="st-btn st-btn--sm"
								disabled={disabled || busy}
								aria-label={m.day_place_join_named({ camera: one.label })}
								onclick={() => join(one.member)}
							>
								<Icon name="link" size={14} />{m.day_place_join()}
							</button>
						</li>
					{/each}
				</ul>
			</details>
		{/if}
		{#if track.files.length}
			<details open={time || track.files.some((file) => file.shift_s !== 0)}>
				<summary>{m.day_place_time()}</summary>
				<p class="muted note">{m.day_place_time_hint()}</p>
				<div class="shifts">
					{#each track.files as file (file.id)}
						<TrackShift {file} named={track.files.length > 1} {disabled} {onchange} />
					{/each}
				</div>
			</details>
		{/if}
		<button type="button" class="st-btn st-btn--ghost st-btn--sm links" onclick={onlinks}>
			<Icon name="link" size={14} />{m.day_links_title()}…
		</button>
		{#if error}<p class="error" role="alert">{error}</p>{/if}
	</div>

	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" onclick={onclose}>
			{m.day_place_cancel()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--primary"
			disabled={disabled || busy || !chosen.length}
			onclick={() => onplace(chosen)}
		>
			{m.day_place_do({ count: String(chosen.length) })}
		</button>
	{/snippet}
</Dialog>

<style>
	.place {
		display: grid;
		gap: var(--space-3);
	}
	p,
	h3,
	ul {
		margin: 0;
	}
	h3 {
		margin-bottom: var(--space-2);
		font-size: var(--text-sm);
		font-weight: 600;
	}
	ul {
		display: grid;
		gap: var(--space-2);
		padding: 0;
		list-style: none;
	}
	.track {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		font-size: var(--text-sm);
	}
	fieldset {
		display: grid;
		gap: var(--space-2);
		min-width: 0;
		margin: 0;
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md, 6px);
	}
	/* Inside the frame, not on its line. */
	legend {
		float: left;
		display: flex;
		align-items: center;
		gap: var(--space-2);
		padding: 0;
		font-size: var(--text-sm);
		font-weight: 600;
	}
	.swatch {
		flex: none;
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--_c);
	}
	.muted {
		color: var(--color-text-muted);
	}
	.note {
		display: block;
		font-size: var(--text-sm);
	}
	details {
		font-size: var(--text-sm);
	}
	summary {
		cursor: pointer;
	}
	.others,
	.shifts {
		margin-top: var(--space-2);
	}
	.others li {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}
	.name {
		flex: 1;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.shifts {
		display: grid;
		gap: var(--space-2);
	}
	.links {
		justify-self: start;
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
