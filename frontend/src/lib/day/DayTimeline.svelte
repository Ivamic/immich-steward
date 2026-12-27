<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The time scale of the Day (D-319, `_dev/34-day-on-map.md` 3.1): a lane per camera, its photos
  as strokes (filled: with a location, a head over it where it was set in Steward; hollow:
  without), the evening before and the morning after
  dimmed, night and twilight behind them as the sun was where the photos were. The wheel zooms
  from the day to an hour around the pointer; dragging, Shift with the wheel or a sideways swipe
  moves along it; the pointer shows the time. The hours stay on top while many cameras scroll
  under them; the cameras are in the order chosen (kept by the browser). The lane of the camera
  whose clock is being set is dragged along the scale to shift its clock (D-332): by the minute,
  by five seconds with Shift, tried once let go.
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import { untrack } from 'svelte';
	import { shiftText, type Lane } from './day.js';
	import type { LightSpan } from './sun.js';

	let {
		from,
		to,
		dayFrom,
		dayTo,
		lanes,
		light = [],
		onselect,
		ontoggle = null,
		onshowall = null,
		ontune = null,
		tuning = null,
		locked = null,
		ondrag = null,
		onlinks = null,
		ontrack = null,
		linked = 0,
		groups = new Map(),
		onunlink = null
	}: {
		/** The whole scale, and the day itself in it (ms read as UTC). */
		from: number;
		to: number;
		dayFrom: number;
		dayTo: number;
		lanes: Lane[];
		light?: LightSpan[];
		onselect: (id: string) => void;
		/** The circle of a lane: the camera shown or left out of the day; `only`: this one shown
		 * alone (or all again, if it is so already). */
		ontoggle?: ((key: string, only?: boolean) => void) | null;
		/** Some cameras are left out: all shown again. */
		onshowall?: (() => void) | null;
		/** The name of a lane: its clock set. */
		ontune?: ((key: string) => void) | null;
		/** The camera whose clock is being set. */
		tuning?: string | null;
		/** A shift is tried on this camera: the others wait, and it stays shown. */
		locked?: string | null;
		/** The lane of the camera being set dragged: its clock moved by so many seconds. */
		ondrag?: ((key: string, seconds: number) => void) | null;
		/** The window of who was together on the day (D-337), and how many groups there are. */
		onlinks?: (() => void) | null;
		/** The window of placing photos by the track of a lane; `time`: for the time of the track. */
		ontrack?: ((key: string, time: boolean) => void) | null;
		linked?: number;
		/** The group of each lane linked with others (D-337): its number and its lanes. */
		groups?: Map<string, { index: number; keys: string[] }>;
		/** These lanes go each on their own way. */
		onunlink?: ((keys: string[]) => void) | null;
	} = $props();

	const LANE = 26;
	const AXIS = 20;
	const HOUR = 3_600_000;
	const LEAST = HOUR;

	let width = $state(0);
	// The order of the cameras: as the day lists them (located first, then the most photos), by
	// name, or by their first photo.
	type Order = 'photos' | 'name' | 'first';
	const ORDER_KEY = 'steward.day-lane-order';
	let order = $state<Order>(readOrder());
	function readOrder(): Order {
		try {
			const kept = localStorage.getItem(ORDER_KEY);
			return kept === 'name' || kept === 'first' ? kept : 'photos';
		} catch {
			return 'photos';
		}
	}
	$effect(() => {
		try {
			localStorage.setItem(ORDER_KEY, order);
		} catch {
			// Private mode: the order is kept for the page only.
		}
	});
	const first = (lane: Lane) => Math.min(...lane.strokes.map((s) => s.t), Infinity);
	// The tracks (D-329) first, then the cameras.
	const tracks = $derived(lanes.filter((l) => l.track));
	const cameras = $derived(lanes.filter((l) => !l.track));
	const sorted = $derived(
		order === 'photos'
			? cameras
			: [...cameras].sort((a, b) =>
					order === 'name' ? a.label.localeCompare(b.label) : first(a) - first(b)
				)
	);
	// The hidden cameras below the shown ones, in the same order; the lanes of a group together
	// where its first one is (D-337). Tracks are on top: those on their own, then the groups with
	// a track, each with its tracks before its cameras.
	const listed = $derived.by(() => {
		const plain = [
			...tracks.filter((l) => !groups.has(l.key)),
			...tracks.filter((l) => groups.has(l.key)),
			...sorted.filter((l) => !l.hidden),
			...sorted.filter((l) => l.hidden)
		];
		const out: Lane[] = [];
		const done: number[] = [];
		for (const lane of plain) {
			const group = groups.get(lane.key);
			if (!group) out.push(lane);
			else if (!done.includes(group.index)) {
				done.push(group.index);
				out.push(...plain.filter((l) => groups.get(l.key)?.index === group.index));
			}
		}
		return out;
	});
	/** Where the lane stands in its group: the bracket beside the lanes is drawn so. */
	function place(i: number): 'first' | 'mid' | 'last' | null {
		const group = groups.get(listed[i].key);
		if (!group) return null;
		const same = (j: number) => {
			const other = listed[j];
			return other !== undefined && groups.get(other.key)?.index === group.index;
		};
		return !same(i - 1) ? 'first' : same(i + 1) ? 'mid' : 'last';
	}
	// The menu of a group's bracket: where it opens (over the page, the lanes scroll).
	// The scale is low on the page: in its lower half the menu opens upwards.
	let menu = $state<{ keys: string[]; x: number; top?: number; bottom?: number } | null>(null);
	function openMenu(event: MouseEvent, keys: string[]) {
		const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
		const up = rect.top > window.innerHeight / 2;
		menu = menu
			? null
			: up
				? { keys, x: rect.left, bottom: window.innerHeight - rect.top + 2 }
				: { keys, x: rect.left, top: rect.bottom + 2 };
	}
	/** These lanes each on their own way; the menu closed after their keys are taken. */
	function unlinkFrom(keys: string[]) {
		const chosen = [...keys];
		menu = null;
		onunlink?.(chosen);
	}
	const laneOf = (key: string) => lanes.find((l) => l.key === key);
	const anyHidden = $derived(lanes.some((l) => l.hidden));
	let view = $state<{ from: number; to: number } | null>(null);
	const shown = $derived(view ?? { from, to });
	let pointer = $state<number | null>(null);

	// A new day: the whole of it again. The same day answered again (a shift tried) keeps the
	// view, within the scale.
	$effect(() => {
		void dayFrom;
		view = null;
	});
	$effect(() => {
		const span = to - from;
		const kept = untrack(() => view);
		if (!kept) return;
		const width = Math.min(kept.to - kept.from, span);
		const start = Math.max(from, Math.min(kept.from, to - width));
		if (start !== kept.from || width !== kept.to - kept.from)
			view = width >= span ? null : { from: start, to: start + width };
	});

	const x = (t: number) => ((t - shown.from) / (shown.to - shown.from)) * width;
	const height = $derived(lanes.length * LANE);

	/** Hour marks: as many as fit, every 1, 2, 3 or 6 hours. */
	const hours = $derived.by(() => {
		if (width <= 0) return [];
		const span = (shown.to - shown.from) / HOUR;
		const step = [1, 2, 3, 6, 12].find((s) => (width / span) * s >= 44) ?? 12;
		const marks: number[] = [];
		for (
			let t = Math.ceil(shown.from / (step * HOUR)) * step * HOUR;
			t <= shown.to;
			t += step * HOUR
		)
			marks.push(t);
		return marks;
	});

	const clock = (t: number) => new Date(t).toISOString().slice(11, 16);

	/** The view moved by `by` ms along the day, within it. */
	function pan(by: number) {
		if (!view) return;
		const span = view.to - view.from;
		const start = Math.max(from, Math.min(view.from + by, to - span));
		view = { from: start, to: start + span };
	}

	function wheel(event: WheelEvent) {
		// Sideways (a swipe, or Shift with the wheel): along the day, when zoomed in.
		const sideways = event.shiftKey ? event.deltaY || event.deltaX : event.deltaX;
		if (Math.abs(sideways) > Math.abs(event.shiftKey ? 0 : event.deltaY)) {
			if (!view) return;
			event.preventDefault();
			pan((sideways / Math.max(width, 1)) * (view.to - view.from));
			return;
		}
		zoom(event);
	}

	// Dragging along the scale moves it; a press without moving still chooses a photo.
	let drag: { x: number; from: number; moved: boolean } | null = null;
	let dragged = false;
	// The lane of the camera being set, dragged: by how much (rounded), not tried until let go.
	let laneDrag = $state<{ key: string; x: number; seconds: number; moved: boolean } | null>(null);
	const draggable = $derived(ondrag !== null && tuning !== null);

	function press(event: PointerEvent) {
		if (event.button !== 0) return;
		const svg = event.currentTarget as SVGElement;
		const row = Math.floor((event.clientY - svg.getBoundingClientRect().top) / LANE);
		const lane = listed[row];
		if (draggable && lane && !lane.track && lane.key === tuning && svg.getAttribute('role')) {
			svg.setPointerCapture?.(event.pointerId);
			laneDrag = { key: lane.key, x: event.clientX, seconds: 0, moved: false };
			return;
		}
		if (!view) return;
		drag = { x: event.clientX, from: view.from, moved: false };
	}
	function release() {
		if (laneDrag) {
			const done = laneDrag;
			laneDrag = null;
			dragged = done.moved;
			if (done.moved && done.seconds) ondrag?.(done.key, done.seconds);
			return;
		}
		dragged = drag?.moved ?? false;
		drag = null;
	}

	function zoom(event: WheelEvent) {
		event.preventDefault();
		const rect = (event.currentTarget as SVGElement).getBoundingClientRect();
		const at = shown.from + ((event.clientX - rect.left) / rect.width) * (shown.to - shown.from);
		const factor = event.deltaY > 0 ? 1.25 : 0.8;
		let span = Math.min(to - from, Math.max(LEAST, (shown.to - shown.from) * factor));
		let start = at - (at - shown.from) * (span / (shown.to - shown.from));
		start = Math.max(from, Math.min(start, to - span));
		view = span >= to - from ? null : { from: start, to: start + span };
	}

	function move(event: PointerEvent) {
		const rect = (event.currentTarget as SVGElement).getBoundingClientRect();
		pointer = shown.from + ((event.clientX - rect.left) / rect.width) * (shown.to - shown.from);
		if (laneDrag) {
			const dx = event.clientX - laneDrag.x;
			if (Math.abs(dx) > 3) laneDrag.moved = true;
			const step = event.shiftKey ? 5 : 60;
			const ms = (dx / Math.max(width, 1)) * (shown.to - shown.from);
			laneDrag.seconds = Math.round(ms / 1000 / step) * step;
			return;
		}
		if (drag && view) {
			const dx = event.clientX - drag.x;
			if (Math.abs(dx) > 3) drag.moved = true;
			if (drag.moved) {
				const span = view.to - view.from;
				const start = Math.max(from, Math.min(drag.from - (dx / width) * span, to - span));
				view = { from: start, to: start + span };
			}
		}
	}

	function select(id: string) {
		if (dragged) {
			dragged = false;
			return;
		}
		onselect(id);
	}
</script>

<svelte:window
	onpointerdown={(e) => {
		if (menu && !(e.target as Element).closest?.('.menu, .link')) menu = null;
	}}
	onkeydown={(e) => {
		if (menu && e.key === 'Escape') {
			e.stopPropagation();
			menu = null;
		}
	}}
/>

<div class="timeline" class:zoomed={view !== null}>
	<div class="tools">
		{#if onlinks}
			<button
				type="button"
				class="st-btn st-btn--sm"
				title={m.day_links_button_hint()}
				onclick={onlinks}
			>
				<Icon name="link" size={14} />{m.day_links()}{#if linked}<span class="st-badge"
						>{linked}</span
					>{/if}
			</button>
		{/if}
		<label class="order">
			<span class="st-input st-input--sm st-input--select">
				<select bind:value={order} aria-label={m.day_lanes_order()}>
					<option value="photos">{m.day_lanes_order_photos()}</option>
					<option value="name">{m.day_lanes_order_name()}</option>
					<option value="first">{m.day_lanes_order_first()}</option>
				</select>
			</span>
		</label>
		{#if anyHidden && onshowall}
			<button type="button" class="st-btn st-btn--sm" onclick={onshowall}>
				<Icon name="eye" size={14} />{m.day_cameras_show_all()}
			</button>
		{/if}
		<!-- Kept in its place while the whole day is shown: nothing above or below it moves. -->
		<button
			type="button"
			class="st-btn st-btn--sm whole"
			class:whole--off={!view}
			tabindex={view ? undefined : -1}
			aria-hidden={!view}
			onclick={() => (view = null)}
		>
			{m.day_timeline_whole()}
		</button>
	</div>
	{#if width > 0}
		<!-- The hours, on top of the cameras however many there are. -->
		<svg
			class="axis"
			{width}
			height={AXIS}
			aria-hidden="true"
			onwheel={wheel}
			onpointermove={move}
			onpointerdown={press}
			onpointerup={release}
			onpointerleave={() => {
				pointer = null;
				release();
			}}
		>
			{#each hours as t (t)}
				<line class="hour" x1={x(t)} x2={x(t)} y1={AXIS - 4} y2={AXIS} />
				<text class="hour-text" x={x(t)} y={AXIS - 7}>{clock(t)}</text>
			{/each}
			{#if pointer !== null}
				<text class="pointer-text" x={x(pointer) + 4} y={AXIS - 7}>{clock(pointer)}</text>
			{/if}
		</svg>
	{:else}
		<div class="axis-room" style:height="{AXIS}px"></div>
	{/if}
	<div class="body">
		<ul class="labels">
			{#each listed as lane, i (lane.key)}
				{@const at = place(i)}
				{@const group = groups.get(lane.key)}
				<li style:height="{LANE}px" style:--_c={lane.color} class:hidden={lane.hidden}>
					<!-- The bracket of the lanes linked together (D-337); its link opens a menu. -->
					<span class="bracket bracket--{at ?? 'none'}">
						{#if at === 'first' && group}
							<button
								type="button"
								class="link"
								title={m.day_lane_linked()}
								aria-label={m.day_lane_linked()}
								aria-haspopup="menu"
								aria-expanded={menu?.keys === group.keys}
								disabled={!onunlink}
								onclick={(e) => openMenu(e, group.keys)}
							>
								<Icon name="link" size={11} />
							</button>
						{/if}
					</span>
					{#if lane.track}
						<span class="icon mark-icon"><Icon name="route" size={13} /></span>
					{:else if ontoggle && cameras.length > 1}
						<!-- Only this camera on the day (all again, if it is so already). -->
						<button
							type="button"
							class="st-iconbtn icon only"
							title={m.day_camera_only()}
							aria-label={m.day_camera_only_named({ camera: lane.label })}
							disabled={locked !== null && locked !== lane.key}
							onclick={() => ontoggle(lane.key, true)}
						>
							<Icon name="crosshair" size={13} />
						</button>
					{:else}
						<span class="icon mark-icon"><Icon name="crosshair" size={13} /></span>
					{/if}
					<!-- The name says only what it is: the buttons beside it act. -->
					<span
						class="name"
						class:track-name={lane.track}
						title={lane.track
							? (lane.countTitle ?? lane.label)
							: lane.hidden
								? m.day_camera_hidden()
								: lane.label}><span class="name-text">{lane.label}</span></span
					>
					{#if lane.partner}
						<span
							class="partner"
							title={m.day_lane_partner({ name: lane.partner })}
							aria-label={m.day_lane_partner({ name: lane.partner })}
						>
							<Icon name="users" size={12} /><span class="partner-name">{lane.partner}</span>
						</span>
					{/if}
					{#if lane.count}
						<!-- Filled under as far as its photos have a location. -->
						<span class="count" title={lane.countTitle} style:--_f="{(lane.share ?? 0) * 100}%"
							>{lane.count}</span
						>
					{/if}
					{#if lane.track}
						{#if ontrack}
							<button
								type="button"
								class="st-iconbtn icon"
								title={m.day_track_lane_place()}
								aria-label={m.day_track_lane_place_named({ track: lane.label })}
								onclick={() => ontrack(lane.key, false)}
							>
								<Icon name="map-pin" size={13} />
							</button>
							<!-- The time of a track is shifted with its files, in the same window. -->
							<button
								type="button"
								class="st-iconbtn icon"
								title={m.day_track_clock()}
								aria-label={m.day_track_clock_named({ track: lane.label })}
								onclick={() => ontrack(lane.key, true)}
							>
								<Icon name="clock" size={13} />
							</button>
						{/if}
					{:else if ontune}
						<button
							type="button"
							class="st-iconbtn icon"
							aria-pressed={tuning === lane.key}
							title={lane.hidden ? m.day_camera_hidden() : m.day_clock_tune()}
							aria-label={m.day_clock_tune_named({ camera: lane.label })}
							disabled={lane.hidden || (locked !== null && locked !== lane.key)}
							onclick={() => ontune(lane.key)}
						>
							<Icon name="clock" size={13} />
						</button>
					{/if}
					{#if lane.badge}<span class="badge">{lane.badge}</span>{/if}
					{#if lane.differs}
						<span class="differs" title={m.day_differs_hint()}>
							<Icon name="triangle-alert" size={12} />
						</span>
					{/if}
					{#if !lane.track && ontoggle}
						<button
							type="button"
							class="st-iconbtn icon eye"
							aria-pressed={lane.hidden}
							title={lane.hidden ? m.day_camera_show() : m.day_camera_hide()}
							aria-label={lane.hidden
								? m.day_camera_show_named({ camera: lane.label })
								: m.day_camera_hide_named({ camera: lane.label })}
							disabled={locked === lane.key}
							onclick={() => ontoggle(lane.key)}
						>
							<Icon name={lane.hidden ? 'eye-off' : 'eye'} size={13} />
						</button>
					{/if}
				</li>
			{/each}
		</ul>
		<div class="scale" bind:clientWidth={width}>
			{#if width > 0}
				<!-- svelte-ignore a11y_no_static_element_interactions -->
				<svg
					{width}
					{height}
					role="img"
					aria-label={m.day_timeline()}
					onwheel={wheel}
					onpointermove={move}
					onpointerdown={press}
					onpointerup={release}
					onpointerleave={() => {
						pointer = null;
						// A lane dragged keeps on outside the scale (the pointer is held).
						if (!laneDrag) release();
					}}
				>
					{#each light as span (span.from)}
						{#if span.light !== 'day' && span.to > shown.from && span.from < shown.to}
							<rect
								class="light light--{span.light}"
								x={x(span.from)}
								width={x(span.to) - x(span.from)}
								y="0"
								{height}
							/>
						{/if}
					{/each}
					{#each hours as t (t)}
						<line class="hour" x1={x(t)} x2={x(t)} y1="0" y2={height} />
					{/each}
					{#each listed as lane, i (lane.key)}
						{@const y = i * LANE}
						{@const dx =
							laneDrag?.key === lane.key
								? (laneDrag.seconds * 1000 * width) / (shown.to - shown.from)
								: 0}
						<line class="lane" x1="0" x2={width} y1={y + LANE} y2={y + LANE} />
						{#if draggable && lane.key === tuning}
							<!-- The lane of the clock being set: dragged along the scale. -->
							<rect class="grab" class:grabbing={laneDrag !== null} x="0" {y} {width} height={LANE}>
								<title>{m.day_lane_drag_hint()}</title>
							</rect>
						{/if}
						{#each lane.runs ?? [] as run (run.from)}
							{#if run.to >= shown.from && run.from <= shown.to}
								<!-- Where the track covers the day. -->
								<rect
									class="run"
									style:--_c={lane.color}
									x={x(Math.max(run.from, shown.from))}
									width={Math.max(
										2,
										x(Math.min(run.to, shown.to)) - x(Math.max(run.from, shown.from))
									)}
									y={y + 8}
									height={LANE - 16}
									rx="2"
								>
									<title>{lane.countTitle ?? lane.label}</title>
								</rect>
							{/if}
						{/each}
						<g transform="translate({dx} 0)">
							{#each lane.strokes as stroke (stroke.id)}
								{#if stroke.t >= shown.from && stroke.t <= shown.to}
									<!-- svelte-ignore a11y_click_events_have_key_events -->
									<g
										class="stroke"
										class:stroke--chosen={stroke.chosen}
										style:--_c={lane.color}
										onclick={() => select(stroke.id)}
									>
										<title>{stroke.title}</title>
										<rect class="hit" x={x(stroke.t) - 4} y={y + 2} width="8" height={LANE - 4} />
										<rect
											class="mark"
											class:mark--hollow={!stroke.located}
											class:mark--draft={stroke.draft}
											x={x(stroke.t) - (stroke.chosen ? 2 : 1.5)}
											y={y + (stroke.chosen ? 3 : 6)}
											width={stroke.chosen ? 4 : 3}
											height={LANE - (stroke.chosen ? 6 : 12)}
										/>
										{#if stroke.placed}
											<!-- Set in Steward, not by the camera: a head over the stroke. -->
											<circle class="placed" cx={x(stroke.t)} cy={y + 3} r="2.5" />
										{/if}
									</g>
								{/if}
							{/each}
						</g>
						{#if laneDrag?.key === lane.key && laneDrag.moved && pointer !== null}
							<text class="drag-text" x={x(pointer) + 6} y={y + LANE - 8}
								>{shiftText(laneDrag.seconds)}</text
							>
						{/if}
						{#each lane.cuts ?? [] as cut (cut.id)}
							{#if cut.t >= shown.from && cut.t <= shown.to}
								<path
									class="cut"
									d="M {x(cut.t) - 5} {y} L {x(cut.t) + 5} {y} L {x(cut.t)} {y + 7} Z"
								>
									<title>{cut.title}</title>
								</path>
							{/if}
						{/each}
					{/each}
					<!-- The evening before and the morning after, dimmed. -->
					{#if dayFrom > shown.from}
						<rect class="overlap" x="0" width={x(dayFrom)} y="0" {height} />
					{/if}
					{#if dayTo < shown.to}
						<rect class="overlap" x={x(dayTo)} width={width - x(dayTo)} y="0" {height} />
					{/if}
					{#if pointer !== null}
						<line class="pointer" x1={x(pointer)} x2={x(pointer)} y1="0" y2={height} />
					{/if}
				</svg>
			{/if}
		</div>
	</div>
	{#if menu && onunlink}
		<!-- Read while it is open: closed, the menu is null, and so would its lanes be. -->
		{@const keys = menu?.keys ?? []}
		<div
			class="menu"
			role="menu"
			style:left="{menu.x}px"
			style:top={menu.top === undefined ? null : `${menu.top}px`}
			style:bottom={menu.bottom === undefined ? null : `${menu.bottom}px`}
		>
			<button type="button" role="menuitem" onclick={() => unlinkFrom(keys)}
				><Icon name="unlink" size={14} />{m.day_links_split()}</button
			>
			{#each keys as key (key)}
				{@const lane = laneOf(key)}
				{#if lane}
					<button type="button" role="menuitem" onclick={() => unlinkFrom([key])}
						><Icon name="x" size={14} />{m.day_links_remove({ name: lane.label })}</button
					>
				{/if}
			{/each}
		</div>
	{/if}
</div>

<style>
	.run {
		fill: var(--_c);
		opacity: 0.55;
	}
	.track-name {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		min-width: 0;
	}
	.timeline {
		position: relative;
		display: grid;
		grid-template-columns: minmax(8rem, 17rem) 1fr;
		grid-template-rows: auto auto auto;
		column-gap: var(--space-2);
		user-select: none;
	}
	/* One row over the whole scale, the same height whatever it holds: the map does not jump. */
	.tools {
		grid-column: 1 / -1;
		display: flex;
		flex-wrap: nowrap;
		align-items: center;
		gap: var(--space-1);
		min-width: 0;
		margin-bottom: var(--space-1);
	}
	.tools > * {
		flex: none;
	}
	.tools .order {
		flex: 0 1 auto;
	}
	.axis,
	.axis-room {
		grid-column: 2;
		display: block;
		align-self: end;
	}
	/* The cameras scroll under the hours; the map keeps its room. */
	.body {
		grid-column: 1 / -1;
		display: grid;
		grid-template-columns: subgrid;
		max-height: var(--lanes-height, 30dvh);
		overflow-x: hidden;
		overflow-y: auto;
	}
	.zoomed svg {
		cursor: grab;
	}
	/* The buttons of a lane (the shared icon button, small): only this one, its clock, shown or
	   not; the clock being set is pressed, filled as every pressed button. */
	.icon {
		flex: none;
		box-sizing: border-box;
		width: 1.3rem;
		height: 1.3rem;
		min-width: 0;
		min-height: 0;
		line-height: 0;
	}
	span.icon {
		display: inline-grid;
		place-items: center;
	}
	.icon:disabled {
		opacity: 0.5;
	}
	.only,
	.mark-icon,
	.only:hover:not(:disabled) {
		color: var(--_c);
	}
	.mark-icon {
		cursor: default;
	}
	.eye {
		margin-left: auto;
	}
	/* Hidden: the eye crossed out says it, no fill. */
	.eye[aria-pressed='true'] {
		background: transparent;
		color: var(--color-text-muted);
	}
	/* The bracket of a group: a line down its lanes, the link at its top. */
	.bracket {
		flex: none;
		align-self: stretch;
		position: relative;
		width: 0.9rem;
	}
	.bracket--first::after,
	.bracket--mid::after,
	.bracket--last::after {
		content: '';
		position: absolute;
		left: calc(50% - 1px);
		width: 0.4rem;
		border-left: 2px solid var(--color-text-muted);
	}
	.bracket--first::after {
		top: 50%;
		bottom: 0;
	}
	.bracket--mid::after {
		top: 0;
		bottom: 0;
	}
	.bracket--last::after {
		top: 0;
		bottom: 50%;
		border-bottom: 2px solid var(--color-text-muted);
		border-bottom-left-radius: 3px;
	}
	.link {
		position: absolute;
		top: 50%;
		left: 50%;
		z-index: 1;
		display: inline-flex;
		padding: 0.1rem;
		border: none;
		border-radius: 50%;
		background: var(--color-surface);
		color: var(--color-text);
		transform: translate(-50%, -50%);
		cursor: pointer;
	}
	.link:hover:not(:disabled) {
		background: var(--color-surface-hover);
	}
	.link:disabled {
		cursor: default;
	}
	.menu {
		position: fixed;
		z-index: 30;
		display: grid;
		min-width: 12rem;
		padding: var(--space-1);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md, 6px);
		background: var(--color-surface);
		box-shadow: var(--shadow-md, 0 4px 12px rgb(0 0 0 / 0.15));
		font-size: var(--text-sm);
	}
	.menu button {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		padding: var(--space-1) var(--space-2);
		border: none;
		border-radius: var(--radius-sm, 4px);
		background: none;
		color: var(--color-text);
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	.menu button:hover {
		background: var(--color-surface-hover);
	}
	.labels {
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
	}
	.labels li {
		display: flex;
		align-items: center;
		gap: 0.15rem;
		min-width: 0;
		padding-right: var(--space-1);
	}
	.name {
		min-width: 0;
		padding: 0 0.15rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.name-text {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.order {
		min-width: 0;
		max-width: 100%;
	}
	.order select {
		max-width: 100%;
		text-overflow: ellipsis;
	}
	.hidden .name,
	.hidden .count {
		opacity: 0.5;
		text-decoration: line-through;
	}
	.count {
		flex: none;
		padding: 0 0.25rem;
		border-radius: 3px;
		background: linear-gradient(
			to right,
			color-mix(in oklch, var(--_c) 28%, transparent) var(--_f),
			color-mix(in oklch, var(--color-text) 6%, transparent) var(--_f)
		);
		font-size: var(--text-xs);
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	/* A partner's camera: whose, as short as the room allows. */
	.partner {
		display: inline-flex;
		align-items: center;
		gap: 0.15rem;
		min-width: 0;
		max-width: 6rem;
		padding: 0 0.25rem;
		border-radius: 3px;
		background: color-mix(in oklch, var(--color-text) 6%, transparent);
		font-size: var(--text-xs);
		color: var(--color-text-muted);
	}
	.partner :global(svg) {
		flex: none;
	}
	.partner-name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.differs {
		display: inline-flex;
		color: var(--color-warning-text);
	}
	.badge {
		flex: none;
		font-size: var(--text-xs);
		color: var(--color-text-muted);
	}
	.scale {
		min-width: 0;
	}
	svg {
		display: block;
		touch-action: pan-y;
	}
	.light--night {
		fill: color-mix(in oklch, var(--color-text) 13%, transparent);
	}
	.light--twilight {
		fill: color-mix(in oklch, var(--color-text) 6%, transparent);
	}
	.overlap {
		fill: color-mix(in oklch, var(--color-bg) 55%, transparent);
		pointer-events: none;
	}
	.hour {
		stroke: var(--color-border);
	}
	.hour-text,
	.pointer-text {
		font-size: 11px;
		fill: var(--color-text-muted);
		text-anchor: middle;
	}
	.pointer-text {
		text-anchor: start;
		fill: var(--color-text);
	}
	.lane {
		stroke: var(--color-border);
		stroke-dasharray: 2 3;
	}
	.stroke {
		cursor: pointer;
	}
	.grab {
		fill: var(--color-accent);
		opacity: 0.06;
		cursor: ew-resize;
	}
	.grab.grabbing {
		opacity: 0.12;
	}
	.drag-text {
		font-size: var(--text-xs);
		font-weight: 600;
		fill: var(--color-text);
		paint-order: stroke;
		stroke: var(--color-surface);
		stroke-width: 3px;
		pointer-events: none;
	}
	.hit {
		fill: transparent;
	}
	.mark {
		fill: var(--_c);
	}
	.mark--hollow {
		fill: var(--color-surface);
		stroke: var(--_c);
		stroke-width: 1.2;
	}
	/* Set on the map, not confirmed yet. */
	.mark--draft {
		fill: var(--color-surface);
		stroke: var(--_c);
		stroke-width: 1.2;
		stroke-dasharray: 2 1.5;
	}
	.placed {
		fill: var(--color-text);
	}
	.stroke--chosen .mark {
		stroke: var(--color-text);
		stroke-width: 1.5;
	}
	.cut {
		fill: var(--color-warning);
	}
	.pointer {
		stroke: var(--color-text-muted);
		pointer-events: none;
	}
	@media (max-width: 50rem) {
		.timeline {
			grid-template-columns: 6rem 1fr;
		}
		/* The shift is in the details of the chosen photo; the name needs the room. */
		.badge {
			display: none;
		}
	}
	.whole {
		margin-left: auto;
	}
	.whole--off {
		visibility: hidden;
	}
</style>
