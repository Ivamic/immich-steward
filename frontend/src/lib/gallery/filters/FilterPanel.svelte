<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The filter panel of the gallery on the left (B2, D-272, D-289): sections that fold, each with
     how many of its filters are on; a search of a filter (key /); the whole panel folds into a
     strip of the sections' icons. What it shows is in `panel.ts`. -->
<script lang="ts">
	import {
		ANY_MODULE,
		NO_ALBUM,
		ORIENTATIONS,
		type FilterOptions,
		type GalleryFilter,
		type Orientation,
		getShowCounts,
		type FilterSet,
		type ShowCounts
	} from '#lib/api.js';
	import { locked } from '#lib/locked.svelte.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import {
		cameraName,
		FAILURE_GROUPS,
		failureGroupName,
		failureReason,
		moduleName
	} from '#lib/suggestions/format.js';
	import ChipPopover from '#lib/ui/ChipPopover.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import PresenceSwitch from '#lib/ui/PresenceSwitch.svelte';
	import SearchSelect from '#lib/ui/SearchSelect.svelte';
	import Tooltip from '#lib/ui/Tooltip.svelte';
	import { LIVE_PATH, SPHERICAL_PATH } from '#lib/gallery/mediaIcons.js';
	import { defaultFilterOf, placeOf, PLACES, type FilterMode } from '../filter.js';
	import {
		isShown,
		PERIOD_PRESETS,
		periodChoice,
		presetPeriod,
		READY_SETS,
		setCount,
		setFilter,
		setQuery,
		setSize,
		yearPeriod,
		type PeriodPreset
	} from './sets.js';
	import {
		ENTRIES,
		entryHint,
		entryLabel,
		inclusionPresence,
		offered,
		orientationLabel,
		placeLabel,
		resetSection,
		search,
		SECTION_ICON,
		sectionCount,
		sectionTitle,
		SECTIONS,
		setPlace,
		setPresence,
		toggleShow,
		type Entry,
		type SectionId
	} from './panel.js';

	let {
		filter,
		mode,
		options,
		counts,
		folded,
		open,
		periodLabel,
		sets,
		onsets,
		onchange,
		onfold,
		onopen,
		sheet = false,
		total = null,
		onclose
	}: {
		filter: GalleryFilter;
		mode: FilterMode;
		options: FilterOptions;
		/** The photos of each group of "what to do"; null while they load. */
		counts: ShowCounts | null;
		folded: boolean;
		/** The sections open. */
		open: readonly string[];
		periodLabel: string;
		/** The sets the account saved. */
		sets: FilterSet[];
		onsets: (sets: FilterSet[]) => void;
		onchange: (filter: GalleryFilter) => void;
		onfold: (folded: boolean) => void;
		onopen: (sections: string[]) => void;
		/** In the bottom sheet of a phone: never folded, closed instead, larger to touch. */
		sheet?: boolean;
		/** The photos the filter shows, on the button that closes the sheet. */
		total?: number | null;
		onclose?: () => void;
	} = $props();

	let query = $state('');
	let field = $state<HTMLInputElement>();
	// Why the filter of the Immich stacks finds nothing, unfolded under it.
	let stacksWhy = $state(false);
	const context = $derived({
		nearbyMinutes: options.nearby_minutes,
		stacksReadable: options.stacks_readable
	});
	const sections = $derived(SECTIONS[mode]);
	const found = $derived(search(query, mode, context));
	const number = $derived(new Intl.NumberFormat(getLocale()));
	const defaults = $derived(defaultFilterOf(mode));
	const changed = $derived(sections.some((s) => sectionCount(s, filter, mode) > 0));

	const set = (patch: Partial<GalleryFilter>) => onchange({ ...filter, ...patch });

	function flip(section: SectionId) {
		onopen(open.includes(section) ? open.filter((s) => s !== section) : [...open, section]);
	}

	/** From the strip: the panel unfolds at the section. */
	function unfoldAt(section: SectionId) {
		if (!open.includes(section)) onopen([...open, section]);
		onfold(false);
		scrollTo = section;
	}

	// Unfolded from the strip at a section: the panel scrolls to it once it is drawn.
	let scrollTo = $state<SectionId | null>(null);
	let panel = $state<HTMLElement>();
	$effect(() => {
		if (!scrollTo || folded || !panel) return;
		const section = panel.querySelector(`[data-section="${scrollTo}"]`);
		scrollTo = null;
		section?.scrollIntoView({ block: 'start' });
	});

	function flipOrientation(orientation: Orientation) {
		const on = filter.orientations.includes(orientation);
		set({
			orientations: ORIENTATIONS.filter((o) =>
				o === orientation ? !on : filter.orientations.includes(o)
			)
		});
	}

	function flipCamera(camera: string) {
		const on = filter.cameras.includes(camera);
		set({
			cameras: on ? filter.cameras.filter((c) => c !== camera) : [...filter.cameras, camera].sort()
		});
	}

	// Key / finds a filter, as in the mockup; not while typing somewhere.
	function onkeydown(event: KeyboardEvent) {
		if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
		const target = event.target as HTMLElement | null;
		if (target?.closest('input, textarea, select, [contenteditable="true"], [role="dialog"]')) {
			return;
		}
		event.preventDefault();
		onfold(false);
		queueMicrotask(() => field?.focus());
	}

	// A folder closed while its photos are filtered for: the filter goes, or the page would show
	// nothing (or wait for photos it cannot get).
	$effect(() => {
		if (locked.state && !locked.open && filter.locked_folder !== 'off') {
			onchange({ ...filter, locked_folder: 'off' });
		}
	});

	const cameraOptions = $derived(
		options.cameras.map((camera) => ({
			value: camera.value,
			label: cameraName(camera.make, camera.model) || m.filter_camera_unknown(),
			hint: number.format(camera.count)
		}))
	);
	const albumOptions = $derived([
		{ value: NO_ALBUM, label: m.filter_album_none() },
		...options.albums.map((album) => ({
			value: album.id,
			label: album.name,
			// Whose album shared with the account, before the number of its photos.
			hint: [album.owner, number.format(album.count)].filter(Boolean).join(' · ')
		}))
	]);
	const ORIENTATION_BOX: Record<Orientation, [number, number]> = {
		landscape: [16, 11],
		portrait: [11, 16],
		square: [13, 13]
	};
	// The sets: shown, saved, and their photos while the section is open (one request each).
	const ready = $derived(mode === 'work' ? READY_SETS : []);
	const mine = $derived(sets.map((s) => ({ ...s, filter: setFilter(s.query, mode) })));
	let setName = $state('');
	let setCounts = $state<Record<string, number>>({});
	$effect(() => {
		if (!open.includes('sets') || folded) return;
		const all = [
			...ready.map((s) => [s.id, s.filter] as const),
			...mine.map((s) => [`mine:${s.query}`, s.filter] as const)
		];
		for (const [key, each] of all) {
			getShowCounts(each)
				.then((counts) => (setCounts = { ...setCounts, [key]: setCount(each, counts) }))
				.catch(() => {});
		}
	});
	function saveSet() {
		const name = setName.trim();
		if (!name) return;
		const query = setQuery(filter);
		onsets([...sets.filter((s) => s.name !== name), { name, query }]);
		setName = '';
	}

	const PRESET_LABEL: Record<PeriodPreset, () => string> = {
		today: m.filter_period_today,
		week: m.filter_period_week,
		month: m.filter_period_month,
		this_year: m.filter_period_this_year
	};
	const today = new Date();
	const chosenPeriod = $derived(periodChoice(filter, today));

	const shownEntry = (entry: Entry) =>
		offered(entry, mode) &&
		!(entry.key === 'locked_folder' && !locked.open && filter.locked_folder === 'off');
</script>

<svelte:window {onkeydown} />

{#snippet setButton(name: string, what: string, each: GalleryFilter, count: number | undefined)}
	<button
		type="button"
		class="set"
		aria-pressed={isShown(each, filter)}
		onclick={() => onchange(each)}
	>
		<span class="set-name">{name}</span>
		<span class="count">{count === undefined ? '' : number.format(count)}</span>
		<span class="set-what">{what}</span>
	</button>
{/snippet}

{#snippet row(entry: Entry)}
	{#if entry.kind === 'show'}
		{@const checked = filter.show.includes(entry.key)}
		<Tooltip text={entryHint(entry, context)}>
			<label class="st-check st-check--sm show">
				<input
					type="checkbox"
					{checked}
					disabled={checked && filter.show.length === 1}
					onchange={() => onchange(toggleShow(filter, entry.key))}
				/>
				<span class="name">{entryLabel(entry)}</span>
				<span class="count">{counts ? number.format(counts[entry.key]) : ''}</span>
			</label>
		</Tooltip>
	{:else if entry.kind === 'mark' || entry.kind === 'inclusion'}
		{@const value =
			entry.kind === 'mark' ? filter.marks[entry.key] : inclusionPresence(filter[entry.key])}
		<!-- "At least one of the hints below" heads the hints it sums up. -->
		<div class="row" class:lead={entry.key === 'hinted'}>
			<Tooltip text={entryHint(entry, context)}>
				<span class="name">
					{#if entry.kind === 'mark' && entry.color}
						<span class="dot" style:background={entry.color}></span>
					{:else if entry.key === 'locked_folder'}
						<Icon name="lock" size={12} />
					{:else if entry.key === 'spherical' || entry.key === 'live'}
						<!-- The mark the tiles of these photos bear. -->
						<svg class="media" viewBox="0 0 24 24" aria-hidden="true">
							<path d={entry.key === 'live' ? LIVE_PATH : SPHERICAL_PATH} />
						</svg>
					{/if}
					{entryLabel(entry)}
				</span>
			</Tooltip>
			{#if entry.key === 'stacked' && context.stacksReadable === false}
				<!-- The key may not read the stacks: the filter finds nothing, and says why. -->
				<Tooltip text={m.filter_stacked_no_permission()}>
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm warn"
						aria-label={m.filter_stacked_problem()}
						aria-expanded={stacksWhy}
						onclick={() => (stacksWhy = !stacksWhy)}
					>
						<Icon name="triangle-alert" size={14} />
					</button>
				</Tooltip>
			{/if}
			<PresenceSwitch
				{value}
				label={entryLabel(entry)}
				onchange={(next) => onchange(setPresence(filter, entry, next))}
			/>
		</div>
		{#if entry.key === 'stacked' && mode === 'view' && context.stacksReadable !== false && filter.marks.stacked !== 'without'}
			<!-- "View" shows a stack as one photo, as Immich does; off, every photo of it (D-312). -->
			<div class="more">
				<label class="st-check st-check--sm">
					<input
						type="checkbox"
						checked={filter.stacks === 'one'}
						onchange={(e) => set({ stacks: e.currentTarget.checked ? 'one' : 'all' })}
					/>
					<span class="name">{m.filter_stacks_one()}</span>
				</label>
			</div>
		{/if}
		{#if entry.key === 'stacked' && context.stacksReadable === false && stacksWhy}
			<p class="why" role="note">
				{m.filter_stacked_no_permission()}
				{m.filter_stacked_no_permission_how()}
			</p>
		{/if}
		{#if entry.key === 'failed' && filter.marks.failed !== 'with'}
			<div class="more">
				<select
					class="st-input st-input--select st-input--sm"
					aria-label={m.filter_failed()}
					value={filter.failed_module}
					onchange={(e) => set({ failed_module: e.currentTarget.value, failure: null })}
				>
					<option value={ANY_MODULE}>{m.filter_failed_module_any()}</option>
					{#each options.failed_modules as module (module)}
						<option value={module}>{moduleName(module)}</option>
					{/each}
				</select>
				<select
					class="st-input st-input--select st-input--sm"
					aria-label={m.filter_failed_reason()}
					value={filter.failure ?? ''}
					onchange={(e) => set({ failure: e.currentTarget.value || null })}
				>
					<option value="">{m.filter_failed_any()}</option>
					{#each FAILURE_GROUPS as { group, codes } (group)}
						<optgroup label={failureGroupName(group)}>
							{#each codes as code (code)}
								<option value={code}>{failureReason(code)}</option>
							{/each}
						</optgroup>
					{/each}
				</select>
			</div>
		{/if}
	{:else if entry.kind === 'place'}
		{@const place = placeOf(filter.show)}
		<div
			class="st-seg st-seg--xs place"
			role="radiogroup"
			aria-label={entryLabel(entry)}
			title={entryHint(entry, context)}
		>
			{#each PLACES as each (each)}
				<button
					type="button"
					role="radio"
					aria-checked={place === each}
					onclick={() => place !== each && onchange(setPlace(filter, each))}
				>
					{placeLabel(each)}
				</button>
			{/each}
		</div>
	{:else if entry.key === 'orientation'}
		<div class="row">
			<Tooltip text={entryHint(entry, context)}>
				<span class="name">{entryLabel(entry)}</span>
			</Tooltip>
			<div class="orientations">
				<Tooltip text={m.filter_orientation_any()}>
					<button
						type="button"
						class="st-btn st-btn--sm orientation any"
						aria-pressed={!filter.orientations.length}
						aria-label={m.filter_orientation_any()}
						onclick={() => set({ orientations: [] })}
					>
						{m.filter_any()}
					</button>
				</Tooltip>
				{#each ORIENTATIONS as orientation (orientation)}
					{@const [w, h] = ORIENTATION_BOX[orientation]}
					<Tooltip text={orientationLabel(orientation)}>
						<button
							type="button"
							class="st-btn st-btn--sm orientation"
							aria-pressed={filter.orientations.includes(orientation)}
							aria-label={orientationLabel(orientation)}
							onclick={() => flipOrientation(orientation)}
						>
							<span class="frame" style:width="{w}px" style:height="{h}px"></span>
						</button>
					</Tooltip>
				{/each}
			</div>
		</div>
	{:else if entry.key === 'camera'}
		<SearchSelect
			block
			beside
			icon="camera"
			label={m.filter_camera()}
			anyLabel={m.filter_camera_any()}
			value={null}
			values={filter.cameras}
			many={(count) => m.filter_cameras_count({ count })}
			options={cameraOptions}
			onchange={() => set({ cameras: [] })}
			ontoggle={flipCamera}
		/>
	{:else if entry.key === 'album'}
		<SearchSelect
			block
			beside
			icon="images"
			label={m.filter_album()}
			anyLabel={m.filter_album_any()}
			value={filter.album}
			options={albumOptions}
			onchange={(album) => set({ album })}
		/>
	{:else if entry.key === 'period'}
		<ChipPopover
			beside
			label={periodLabel}
			icon="calendar"
			active={Boolean(filter.date_from || filter.date_to)}
			clearLabel={m.filter_clear()}
			onclear={() => set({ date_from: null, date_to: null })}
		>
			<div class="period">
				<div class="presets">
					{#each PERIOD_PRESETS as preset (preset)}
						<button
							type="button"
							class="st-chip"
							aria-pressed={chosenPeriod === preset}
							onclick={() => set(presetPeriod(preset, today))}
						>
							{PRESET_LABEL[preset]()}
						</button>
					{/each}
				</div>
				<div class="dates">
					<label class="st-field">
						<span class="st-field__label">{m.filter_date_from()}</span>
						<input
							type="date"
							value={filter.date_from ?? ''}
							onchange={(e) => set({ date_from: e.currentTarget.value || null })}
						/>
					</label>
					<label class="st-field">
						<span class="st-field__label">{m.filter_date_to()}</span>
						<input
							type="date"
							value={filter.date_to ?? ''}
							onchange={(e) => set({ date_to: e.currentTarget.value || null })}
						/>
					</label>
				</div>
				{#if options.years?.length}
					<span class="st-field__label" title={m.filter_period_hint()}>
						{m.filter_period_year()}
					</span>
					<div class="years">
						{#each options.years as { year, count } (year)}
							<button
								type="button"
								class="st-chip year"
								aria-pressed={chosenPeriod === year}
								title={number.format(count)}
								onclick={() => set(yearPeriod(year))}
							>
								{year}
							</button>
						{/each}
					</div>
				{/if}
			</div>
		</ChipPopover>
	{/if}
{/snippet}

{#if folded && !sheet}
	<aside class="panel strip" aria-label={m.filter_button()}>
		<Tooltip text={m.filter_unfold()}>
			<button
				type="button"
				class="st-btn st-btn--ghost st-btn--sm"
				aria-label={m.filter_unfold()}
				onclick={() => onfold(false)}
			>
				<Icon name="panel-left-open" size={18} />
			</button>
		</Tooltip>
		<span class="rule" aria-hidden="true"></span>
		{#each sections as section (section)}
			{@const count = sectionCount(section, filter, mode)}
			<Tooltip text={sectionTitle(section)}>
				<button
					type="button"
					class="st-btn st-btn--ghost st-btn--sm rail"
					class:on={count > 0}
					aria-label={sectionTitle(section)}
					onclick={() => unfoldAt(section)}
				>
					<Icon name={SECTION_ICON[section]} size={18} />
					{#if count}<span class="badge">{count}</span>{/if}
				</button>
			</Tooltip>
		{/each}
	</aside>
{:else}
	<aside class="panel" class:sheet aria-label={m.filter_button()} bind:this={panel}>
		<div class="head">
			<h2>{m.filter_button()}</h2>
			{#if changed}
				<button
					type="button"
					class="st-btn st-btn--ghost st-btn--sm"
					onclick={() => onchange({ ...defaults, type: filter.type, order: filter.order })}
				>
					{m.filter_reset()}
				</button>
			{/if}
			{#if sheet}
				<button
					type="button"
					class="st-iconbtn"
					aria-label={m.save_dismiss()}
					onclick={() => onclose?.()}
				>
					<Icon name="x" />
				</button>
			{:else}
				<Tooltip text={m.filter_fold()}>
					<button
						type="button"
						class="st-btn st-btn--ghost st-btn--sm"
						aria-label={m.filter_fold()}
						onclick={() => onfold(true)}
					>
						<Icon name="panel-left-close" size={18} />
					</button>
				</Tooltip>
			{/if}
		</div>
		<label class="st-input st-input--sm find">
			<Icon name="search" size={14} />
			<input
				bind:this={field}
				type="search"
				aria-label={m.filter_search()}
				placeholder={m.filter_search()}
				bind:value={query}
				onkeydown={(e) => {
					if (e.key === 'Escape') {
						query = '';
						field?.blur();
					}
				}}
			/>
			{#if !sheet}<kbd class="key">/</kbd>{/if}
		</label>

		{#if query.trim()}
			<div class="results">
				{#each found.filter(shownEntry) as entry (entry.key)}
					<div class="result">
						<span class="group">{sectionTitle(entry.section)}</span>
						{@render row(entry)}
					</div>
				{:else}
					<p class="none">{m.filter_search_none()}</p>
				{/each}
			</div>
		{:else}
			{#each sections as section (section)}
				{@const count = sectionCount(section, filter, mode)}
				{@const expanded = open.includes(section)}
				<section class="section" data-section={section}>
					<div class="heading">
						<button
							type="button"
							class="title"
							aria-expanded={expanded}
							onclick={() => flip(section)}
						>
							<Icon name={SECTION_ICON[section]} size={16} />
							<span class="label">{sectionTitle(section)}</span>
							{#if count}<span class="st-badge st-badge--accent">{count}</span>{/if}
							<Icon name={expanded ? 'chevron-down' : 'chevron-right'} size={14} />
						</button>
						{#if count}
							<Tooltip text={m.filter_reset_section({ section: sectionTitle(section) })}>
								<button
									type="button"
									class="st-btn st-btn--ghost st-btn--sm reset"
									aria-label={m.filter_reset_section({ section: sectionTitle(section) })}
									onclick={() => onchange(resetSection(section, filter, mode))}
								>
									<Icon name="rotate-ccw" size={14} />
								</button>
							</Tooltip>
						{/if}
					</div>
					{#if expanded}
						<div class="body">
							{#if section === 'sets'}
								{#if ready.length}
									<span class="group">{m.filter_sets_ready()}</span>
									{#each ready as each (each.id)}
										{@render setButton(each.name(), each.what(), each.filter, setCounts[each.id])}
									{/each}
								{/if}
								<span class="group">{m.filter_sets_mine()}</span>
								{#each mine as each (each.query + each.name)}
									<div class="mine">
										{@render setButton(
											each.name,
											m.filter_sets_count({ count: setSize(each.query, mode) }),
											each.filter,
											setCounts[`mine:${each.query}`]
										)}
										<button
											type="button"
											class="st-btn st-btn--ghost st-btn--sm"
											aria-label={m.filter_sets_delete({ name: each.name })}
											title={m.filter_sets_delete({ name: each.name })}
											onclick={() => onsets(sets.filter((s) => s !== sets[mine.indexOf(each)]))}
										>
											<Icon name="x" size={14} />
										</button>
									</div>
								{:else}
									<p class="none">{m.filter_sets_none()}</p>
								{/each}
								<form
									class="save"
									onsubmit={(e) => {
										e.preventDefault();
										saveSet();
									}}
								>
									<input
										class="st-input st-input--sm"
										aria-label={m.filter_sets_name()}
										placeholder={m.filter_sets_name()}
										maxlength="80"
										bind:value={setName}
									/>
									<button type="submit" class="st-btn st-btn--sm" disabled={!setName.trim()}>
										{m.filter_sets_save()}
									</button>
								</form>
								<p class="none">{m.filter_sets_saves()}</p>
							{/if}
							{#each ENTRIES.filter((e) => e.section === section && shownEntry(e)) as entry (entry.key)}
								{@render row(entry)}
							{/each}
						</div>
					{/if}
				</section>
			{/each}
		{/if}
		{#if sheet}
			<div class="apply">
				<button type="button" class="st-btn st-btn--primary st-btn--lg" onclick={() => onclose?.()}>
					{total === null
						? m.filter_sheet_show_any()
						: m.filter_sheet_show({ count: number.format(total) })}
				</button>
			</div>
		{/if}
	</aside>
{/if}

<style>
	/* Stays in view as the gallery scrolls, under the header, as high as the screen. */
	.panel {
		position: sticky;
		/* Under the header and its border: at the header's height alone it moved up a pixel as the
		   page began to scroll. */
		top: calc(var(--header-height) + var(--border-width));
		align-self: start;
		/* Its own width, whatever the gallery beside it holds. */
		flex-shrink: 0;
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		box-sizing: border-box;
		width: var(--filter-panel-width, 19rem);
		height: calc(100dvh - var(--header-height) - var(--border-width));
		padding: var(--space-3);
		overflow-y: auto;
		border-inline-end: var(--border-width) solid var(--color-border);
		background: var(--color-surface);
		scrollbar-width: thin;
	}
	.strip {
		--filter-panel-width: 3.25rem;
		align-items: center;
		padding-inline: var(--space-1);
		overflow: visible;
	}
	.rule {
		width: 1.5rem;
		height: 1px;
		margin-block: var(--space-1);
		background: var(--color-border);
	}
	.rail {
		position: relative;
	}
	.rail.on {
		color: var(--color-accent-text, var(--color-accent));
	}
	.badge {
		position: absolute;
		top: -2px;
		right: -2px;
		min-width: 1rem;
		height: 1rem;
		padding-inline: 3px;
		border-radius: var(--radius-full);
		background: var(--color-accent);
		color: var(--gray-0);
		font-size: 0.625rem;
		line-height: 1rem;
		text-align: center;
	}
	/* The bottom sheet of a phone: the whole width, things large enough for a finger (44 px). */
	.panel.sheet {
		position: static;
		width: 100%;
		height: auto;
		min-height: 0;
		flex: 1 1 auto;
		padding-bottom: 0;
		border: 0;
	}
	.sheet .title,
	.sheet .row,
	.sheet .show {
		min-height: 44px;
	}
	.sheet :global(.st-seg--xs > button),
	.sheet :global(.st-seg > button),
	.sheet .orientation,
	.sheet :global(.st-chip),
	.sheet :global(.st-input--sm) {
		min-height: 44px;
	}
	.sheet .orientation {
		width: 3rem;
	}
	.apply {
		position: sticky;
		bottom: 0;
		margin-inline: calc(var(--space-3) * -1);
		margin-top: auto;
		padding: var(--space-3);
		border-top: var(--border-width) solid var(--color-border);
		background: var(--color-surface);
	}
	.apply button {
		width: 100%;
	}
	.head {
		display: flex;
		align-items: center;
		gap: var(--space-1);
	}
	h2 {
		flex-grow: 1;
		margin: 0;
		font-size: var(--text-md, 1rem);
		font-weight: var(--weight-semibold, 600);
	}
	.find {
		flex-shrink: 0;
		margin-block: var(--space-1) var(--space-2);
	}
	.find input {
		flex-grow: 1;
		min-width: 0;
		outline: none;
		box-shadow: none;
	}
	.key {
		padding-inline: 4px;
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-xs);
		color: var(--color-text-muted);
		font-family: var(--font-mono);
		font-size: var(--text-xs);
	}
	.section {
		border-top: var(--border-width) solid var(--color-border);
	}
	.heading {
		display: flex;
		align-items: center;
	}
	.reset {
		flex-shrink: 0;
	}
	.title {
		flex-grow: 1;
		display: flex;
		align-items: center;
		gap: var(--space-2);
		width: 100%;
		padding: var(--space-2) 0;
		border: 0;
		background: transparent;
		color: var(--color-text-muted);
		font: inherit;
		text-align: start;
		cursor: pointer;
	}
	.title:hover {
		color: var(--color-text);
	}
	.title .label {
		flex-grow: 1;
		font-size: var(--text-xs);
		font-weight: var(--weight-medium);
		letter-spacing: 0.06em;
		text-transform: uppercase;
	}
	.body {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		padding: 0 0 var(--space-3) var(--space-6);
	}
	/* The name and the switch on one line; a long name sends the switch to the next, right. */
	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		padding-block: 2px;
	}
	.lead {
		padding-bottom: var(--space-2);
		margin-bottom: var(--space-1);
		border-bottom: var(--border-width) solid var(--color-border);
		font-weight: var(--weight-medium);
	}
	.row :global(.st-seg) {
		margin-inline-start: auto;
	}
	.name {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1-5);
		font-size: var(--text-sm);
	}
	.media {
		flex-shrink: 0;
		width: 14px;
		height: 14px;
		fill: currentColor;
	}
	.dot {
		flex-shrink: 0;
		width: 8px;
		height: 8px;
		border-radius: 2px;
	}
	.show {
		width: 100%;
		align-items: center;
	}
	.show .name {
		flex-grow: 1;
	}
	.count {
		color: var(--color-text-muted);
		font-family: var(--font-mono);
		font-size: var(--text-xs);
		font-variant-numeric: tabular-nums;
	}
	.warn {
		color: var(--color-warning);
	}
	.why {
		margin: 0;
		padding: var(--space-1-5) var(--space-2);
		border-radius: var(--radius-sm);
		background: var(--color-warning-subtle);
		color: var(--color-warning-text);
		font-size: var(--text-xs);
	}
	.more {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		padding-inline-start: var(--space-3);
	}
	.orientations {
		display: inline-flex;
		gap: var(--space-1);
		margin-inline-start: auto;
	}
	.orientation {
		width: 2.5rem;
		justify-content: center;
	}
	.place {
		display: flex;
		width: 100%;
	}
	.place > button {
		flex: 1;
		justify-content: center;
	}
	.orientation.any {
		width: auto;
		font-size: var(--text-xs);
	}
	.frame {
		box-sizing: border-box;
		border: 1.5px solid currentColor;
		border-radius: 2px;
	}
	.set {
		display: grid;
		grid-template-columns: 1fr auto;
		flex-grow: 1;
		gap: 0 var(--space-2);
		padding: var(--space-1) var(--space-2);
		border: 0;
		border-radius: var(--radius-sm);
		background: transparent;
		color: var(--color-text);
		font: inherit;
		font-size: var(--text-sm);
		text-align: start;
		cursor: pointer;
	}
	.set:hover {
		background: var(--color-surface-hover);
	}
	.set[aria-pressed='true'] {
		background: var(--color-accent-subtle, var(--color-surface-hover));
		color: var(--color-accent-text, var(--color-accent));
		font-weight: var(--weight-medium);
	}
	.set-what {
		grid-column: 1 / -1;
		color: var(--color-text-muted);
		font-size: var(--text-xs);
		font-weight: normal;
	}
	.mine {
		display: flex;
		align-items: center;
	}
	.save {
		display: flex;
		gap: var(--space-1);
		margin-top: var(--space-1);
	}
	.save input {
		flex-grow: 1;
		min-width: 0;
	}
	.period {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
	}
	.presets {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-1);
	}
	.dates {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: var(--space-2);
	}
	.years {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: var(--space-1);
		max-height: 10rem;
		overflow-y: auto;
	}
	.year {
		justify-content: center;
		font-family: var(--font-mono);
	}
	.results {
		display: flex;
		flex-direction: column;
	}
	.result {
		padding-block: var(--space-1-5);
		border-bottom: var(--border-width) solid var(--color-border);
	}
	.group {
		display: block;
		color: var(--color-text-muted);
		font-size: var(--text-xs);
		letter-spacing: 0.06em;
		text-transform: uppercase;
	}
	.none {
		margin: 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
</style>
