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
		ondrag = null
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
	// The hidden cameras below the shown ones, in the same order.
	const listed = $derived([
		...tracks,
		...sorted.filter((l) => !l.hidden),
		...sorted.filter((l) => l.hidden)
	]);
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

<div class="timeline" class:zoomed={view !== null}>
	<div class="tools">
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
			{#each listed as lane (lane.key)}
				<li style:height="{LANE}px" style:--_c={lane.color} class:hidden={lane.hidden}>
					{#if lane.track}
						<!-- A GPS track: where it covers the day, nothing to set on it here. -->
						<span class="swatch"></span>
						<span class="name track-name" title={lane.countTitle ?? lane.label}
							><Icon name="route" size={12} /><span class="name-text">{lane.label}</span></span
						>
					{:else}
						{#if ontoggle}
							<button
								type="button"
								class="swatch swatch--button"
								class:swatch--off={lane.hidden}
								aria-pressed={lane.hidden}
								title={(lane.hidden ? m.day_camera_show() : m.day_camera_hide()) +
									' · ' +
									m.day_camera_only_keys()}
								aria-label={lane.hidden
									? m.day_camera_show_named({ camera: lane.label })
									: m.day_camera_hide_named({ camera: lane.label })}
								disabled={locked === lane.key}
								onclick={(e) => ontoggle(lane.key, e.altKey)}
							></button>
						{:else}
							<span class="swatch"></span>
						{/if}
						{#if ontune}
							<button
								type="button"
								class="name name--button"
								aria-pressed={tuning === lane.key}
								title={lane.hidden ? m.day_camera_hidden() : m.day_clock_tune()}
								disabled={lane.hidden || (locked !== null && locked !== lane.key)}
								onclick={() => ontune(lane.key)}
								><span class="name-text">{lane.label}</span><Icon name="clock" size={11} /></button
							>
						{:else}
							<span class="name" title={lane.label}>{lane.label}</span>
						{/if}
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
						{#if lane.badge}<span class="badge">{lane.badge}</span>{/if}
						{#if lane.differs}
							<span class="differs" title={m.day_differs_hint()}>
								<Icon name="triangle-alert" size={12} />
							</span>
						{/if}
						{#if ontoggle && cameras.length > 1}
							<button
								type="button"
								class="only"
								title={m.day_camera_only()}
								aria-label={m.day_camera_only_named({ camera: lane.label })}
								disabled={locked !== null && locked !== lane.key}
								onclick={() => ontoggle(lane.key, true)}
							>
								<Icon name="crosshair" size={12} />
							</button>
						{/if}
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
	{#if view}
		<button type="button" class="st-btn st-btn--sm whole" onclick={() => (view = null)}>
			{m.day_timeline_whole()}
		</button>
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
		grid-template-rows: auto auto;
		column-gap: var(--space-2);
		user-select: none;
	}
	.tools {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		align-self: end;
		gap: var(--space-1);
		min-width: 0;
	}
	.axis,
	.axis-room {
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
	.only {
		flex: none;
		display: inline-flex;
		margin-left: auto;
		padding: 0.1rem;
		border: none;
		border-radius: var(--radius-sm, 4px);
		background: none;
		color: var(--color-text-muted);
		cursor: pointer;
		opacity: 0;
	}
	.labels li:hover .only,
	.only:focus-visible {
		opacity: 1;
	}
	.only:hover:not(:disabled) {
		background: var(--color-surface-hover);
		color: var(--color-text);
	}
	.only:disabled {
		cursor: default;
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
		gap: var(--space-1);
		min-width: 0;
	}
	.swatch {
		flex: none;
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--_c);
	}
	.name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	/* Filled: the camera is shown; a ring: left out of the day. */
	.swatch--button {
		box-sizing: border-box;
		width: 0.8rem;
		height: 0.8rem;
		min-width: 0;
		min-height: 0;
		padding: 0;
		line-height: 0;
		border: 2px solid var(--_c);
		cursor: pointer;
	}
	.swatch--off {
		background: transparent;
	}
	.swatch--button:disabled {
		cursor: default;
	}
	.name--button {
		display: inline-flex;
		align-items: center;
		justify-content: flex-start;
		overflow: hidden;
		gap: 0.2rem;
		min-width: 0;
		padding: 0.05rem 0.3rem;
		border: 1px solid transparent;
		border-radius: var(--radius-sm, 4px);
		background: none;
		color: inherit;
		font: inherit;
		cursor: pointer;
	}
	.name--button:hover:not(:disabled) {
		background: var(--color-surface-hover);
	}
	.name--button[aria-pressed='true'] {
		border-color: var(--_c);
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
	.name--button :global(svg) {
		flex: none;
		color: var(--color-text-muted);
	}
	.name--button:disabled {
		cursor: default;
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
		position: absolute;
		right: 0;
		bottom: calc(100% + var(--space-1));
	}
	@media (hover: none) {
		.only {
			opacity: 1;
		}
	}
</style>
