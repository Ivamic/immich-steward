<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Who was together on the Day (D-337): the cameras and the tracks of the day in groups. A photo
     without a location is set on the way of its own camera and on the ways and tracks of its
     group; out of a group, a camera keeps to its own way. Groups hold for the day only; places
     already set stay when a group is undone (they follow a change of the clock only). -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import {
		setDayGroup,
		type Day,
		type DayCamera,
		type DayMember,
		type DayTrack
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import TrackShift from '#lib/tracks/TrackShift.svelte';
	import { onTrack } from './day.js';
	import { memberKey, members, type Member } from './links.js';

	let {
		day,
		label,
		colors,
		disabled = false,
		onchange,
		onclose,
		toPlace,
		overTracks = 0,
		overCamera = 0,
		onplace,
		toTracks = false,
		shared = $bindable(true)
	}: {
		day: Day;
		/** The name of a camera of the day (with its owner, a partner's). */
		label: (camera: DayCamera) => string;
		colors: Map<string, string>;
		disabled?: boolean;
		onchange: () => void;
		onclose: () => void;
		/** How many photos of the camera without a location the track gives a point; `over`: with
		 * those that already have one (D-356). */
		toPlace: (trackId: string, camera: string, over: boolean) => number;
		/** How many of those there are over all the tracks, and with the camera's own location. */
		overTracks?: number;
		overCamera?: number;
		/** Those points as pins not confirmed yet. */
		onplace: (trackId: string, camera: string, over: boolean) => void;
		/** Opened to place photos by a track: at the tracks, when a camera is linked with one. */
		toTracks?: boolean;
		/** The linked cameras also as one line on the map, through all their photos. */
		shared?: boolean;
	} = $props();

	const all = $derived(members(day, label));
	const byKey = $derived(new Map(all.map((one) => [one.key, one])));
	const find = (member: DayMember): Member =>
		byKey.get(memberKey(member)) ?? {
			key: memberKey(member),
			member,
			label: member.camera?.split('\x1f').pop() || m.device_unknown(),
			own: false,
			track: member.device_id != null
		};
	const groups = $derived((day.groups ?? []).map((group) => group.map(find)));
	const grouped = $derived(new Set(groups.flat().map((one) => one.key)));
	const apart = $derived(all.filter((one) => !grouped.has(one.key)));
	const together = $derived(
		(day.together ?? []).map((pair) => ({
			mine: find({ owner_id: ownerOf(pair.camera), camera: pair.camera }),
			other: find(pair.other)
		}))
	);
	function ownerOf(camera: string): string | null {
		return all.find((one) => one.own && one.member.camera === camera)?.member.owner_id ?? null;
	}

	// What is checked to link: those on their own, and whole groups (by their first member).
	const checked = new SvelteSet<string>();
	const chosen = $derived.by(() => {
		const out: Member[] = apart.filter((one) => checked.has(one.key));
		for (const group of groups) if (checked.has(group[0].key)) out.push(...group);
		return out;
	});
	const canJoin = $derived(chosen.length >= 2 && chosen.some((one) => one.own));

	let busy = $state(false);
	let error = $state<string | null>(null);

	async function act(action: 'join' | 'leave', of: Member[]) {
		busy = true;
		error = null;
		try {
			await setDayGroup(
				day.day,
				action,
				of.map((one) => one.member)
			);
			checked.clear();
			onchange();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	const tracks = $derived(day.tracks ?? []);
	// Asked for anew each time the window opens.
	let over = $state(false);

	let tracksAt: HTMLElement | undefined = $state();
	onMount(() => {
		if (toTracks && tracks.some((track) => track.cameras.length))
			tracksAt?.scrollIntoView({ block: 'start' });
	});

	/** Of the photos of the camera with a location: what the track has for them, and why it has
	 * nothing for the others. */
	function about(track: DayTrack, camera: string): string {
		const of = onTrack(day, track, camera);
		const parts = [
			of.over && m.day_track_located_over({ count: String(of.over) }),
			of.there && m.day_track_located_there({ count: String(of.there) }),
			of.outside && m.day_track_located_outside({ count: String(of.outside) })
		].filter(Boolean);
		return of.located && parts.length
			? m.day_track_located({ count: String(of.located), parts: parts.join(', ') })
			: '';
	}
</script>

{#snippet name(one: Member)}
	<span class="member" style:--_c={colors.get(one.key) ?? 'currentColor'}>
		{#if one.track}<Icon name="route" size={12} />{:else}<span class="swatch"></span>{/if}
		<span class="member-name" title={one.label}>{one.label}</span>
	</span>
{/snippet}

<Dialog title={m.day_links_title()} icon="link" wide {onclose}>
	<p class="hint">{m.day_links_hint()}</p>

	{#if together.length}
		<section aria-label={m.day_links_likely()}>
			<h3 title={m.day_links_likely_hint()}>{m.day_links_likely()}</h3>
			<ul class="rows">
				{#each together as pair (pair.mine.key + pair.other.key)}
					<li>
						{@render name(pair.mine)}
						<Icon name="link" size={12} />
						{@render name(pair.other)}
						<button
							type="button"
							class="st-btn st-btn--sm"
							disabled={disabled || busy}
							onclick={() => act('join', [pair.mine, pair.other])}
						>
							<Icon name="link" size={14} />{m.day_links_join()}
						</button>
					</li>
				{/each}
			</ul>
		</section>
	{/if}

	<section aria-label={m.day_links_groups()}>
		<h3>{m.day_links_groups()}</h3>
		{#if groups.length}
			<ul class="groups">
				{#each groups as group (group[0].key)}
					<li class="group">
						<label class="st-check st-check--sm" title={m.day_links_check_group()}>
							<input
								type="checkbox"
								checked={checked.has(group[0].key)}
								disabled={disabled || busy}
								aria-label={m.day_links_check_group()}
								onchange={(e) =>
									e.currentTarget.checked
										? checked.add(group[0].key)
										: checked.delete(group[0].key)}
							/>
						</label>
						<span class="chips">
							{#each group as one (one.key)}
								<span class="chip">
									{@render name(one)}
									<button
										type="button"
										class="remove"
										title={m.day_links_remove({ name: one.label })}
										aria-label={m.day_links_remove({ name: one.label })}
										disabled={disabled || busy}
										onclick={() => act('leave', [one])}
									>
										<Icon name="x" size={12} />
									</button>
								</span>
							{/each}
						</span>
						<button
							type="button"
							class="st-btn st-btn--sm"
							disabled={disabled || busy}
							onclick={() => act('leave', group)}
						>
							<Icon name="unlink" size={14} />{m.day_links_split()}
						</button>
					</li>
				{/each}
			</ul>
			<label class="st-check st-check--sm shared" title={m.day_links_shared_hint()}>
				<input type="checkbox" bind:checked={shared} />
				{m.day_links_shared()}
			</label>
		{:else}
			<p class="muted">{m.day_links_none()}</p>
		{/if}
	</section>

	{#if apart.length}
		<section aria-label={m.day_links_apart()}>
			<h3>{m.day_links_apart()}</h3>
			<ul class="apart">
				{#each apart as one (one.key)}
					<li>
						<label class="st-check st-check--sm">
							<input
								type="checkbox"
								checked={checked.has(one.key)}
								disabled={disabled || busy}
								onchange={(e) =>
									e.currentTarget.checked ? checked.add(one.key) : checked.delete(one.key)}
							/>
							{@render name(one)}
						</label>
					</li>
				{/each}
			</ul>
			<div class="join">
				<button
					type="button"
					class="st-btn st-btn--sm st-btn--primary"
					disabled={disabled || busy || !canJoin}
					onclick={() => act('join', chosen)}
				>
					<Icon name="link" size={14} />{m.day_links_join_checked({
						count: String(chosen.length)
					})}
				</button>
				{#if chosen.length && !canJoin}
					<span class="muted">{m.day_links_need_camera()}</span>
				{/if}
			</div>
		</section>
	{/if}

	{#if tracks.length}
		<section aria-label={m.day_links_tracks()} bind:this={tracksAt}>
			<h3>{m.day_links_tracks()}</h3>
			{#if overTracks}
				<label class="st-check st-check--sm">
					<input type="checkbox" bind:checked={over} {disabled} />
					{m.day_track_over({ count: String(overTracks) })}
				</label>
				{#if over}
					<p class="warn" role="status">
						{m.day_track_over_hint()}
						{#if overCamera}{m.day_track_over_camera({ count: String(overCamera) })}{/if}
					</p>
				{/if}
			{/if}
			<ul class="rows">
				{#each tracks as track (track.device_id)}
					{@const one = find({ device_id: track.device_id })}
					<li class="track">
						{@render name(one)}
						{#each track.cameras as camera (camera)}
							{@const count = toPlace(track.device_id, camera, over)}
							{@const of = all.find((c) => c.own && c.member.camera === camera)}
							<button
								type="button"
								class="st-btn st-btn--sm"
								title={m.day_track_place_hint()}
								disabled={disabled || !count}
								onclick={() => onplace(track.device_id, camera, over)}
							>
								<Icon name="map-pin" size={14} />{of?.label ?? camera}: {m.day_track_place({
									count: String(count)
								})}
							</button>
							{@const more = over ? 0 : toPlace(track.device_id, camera, true) - count}
							{@const why = about(track, camera)}
							{#if more || why}
								<p class="muted about">
									{why}
									{#if more}{m.day_track_over_more({ count: String(more) })}{/if}
								</p>
							{/if}
						{:else}
							<span class="muted">{m.day_track_none_joined()}</span>
						{/each}
						<!-- Its time, if it is off (D-334): the shift of each file it comes from that day. -->
						<span class="shifts">
							{#each track.files as file (file.id)}
								<TrackShift {file} named={track.files.length > 1} {disabled} {onchange} />
							{/each}
						</span>
					</li>
				{/each}
			</ul>
		</section>
	{/if}

	{#if error}<p class="error" role="alert">{error}</p>{/if}

	{#snippet footer()}
		<button type="button" class="st-btn st-btn--secondary" onclick={onclose}>
			{m.day_links_close()}
		</button>
	{/snippet}
</Dialog>

<style>
	section + section {
		margin-top: var(--space-4);
	}
	.shared {
		margin-top: var(--space-2);
	}
	h3 {
		margin: 0 0 var(--space-2);
		font-size: var(--text-sm);
		font-weight: 600;
	}
	.hint,
	.muted {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	ul {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.rows li,
	.group {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		padding: var(--space-1) 0;
		font-size: var(--text-sm);
	}
	.group {
		padding: var(--space-2);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md, 6px);
	}
	.group + .group {
		margin-top: var(--space-2);
	}
	.chips {
		display: flex;
		flex: 1;
		flex-wrap: wrap;
		gap: var(--space-1);
		min-width: 0;
	}
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 0.15rem;
		padding: 0.05rem 0.15rem 0.05rem 0.4rem;
		border-radius: var(--radius-sm, 4px);
		background: color-mix(in oklch, var(--color-text) 6%, transparent);
	}
	.remove {
		display: inline-flex;
		padding: 0.1rem;
		border: none;
		border-radius: var(--radius-sm, 4px);
		background: none;
		color: var(--color-text-muted);
		cursor: pointer;
	}
	.remove:hover:not(:disabled) {
		background: var(--color-surface-hover);
		color: var(--color-text);
	}
	.member {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		min-width: 0;
		color: var(--color-text);
	}
	.member :global(svg) {
		flex: none;
		color: var(--_c);
	}
	.member-name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.swatch {
		flex: none;
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--_c);
	}
	.apart {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
		gap: var(--space-1) var(--space-3);
		font-size: var(--text-sm);
	}
	/* A long name wraps in its own column, never over the next one. */
	.apart li,
	.apart label {
		min-width: 0;
	}
	.apart .member-name {
		white-space: normal;
		overflow-wrap: anywhere;
	}
	.join {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin-top: var(--space-2);
	}
	/* Under the button of its camera, on a line of its own. */
	.about {
		flex-basis: 100%;
		margin: 0;
	}
	.shifts {
		display: inline-flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin-left: auto;
	}
	.warn {
		margin: var(--space-1) 0;
		color: var(--color-warning-text);
		font-size: var(--text-sm);
	}
	.error {
		color: var(--color-danger-text);
	}
</style>
