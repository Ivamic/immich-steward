<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  The time scale of the Day (D-319, `_dev/34-day-on-map.md` 3.1): a lane per camera, its photos
  as strokes (filled: with a location, a head over it where it was set in Steward; hollow:
  without), the evening before and the morning after
  dimmed, night and twilight behind them as the sun was where the photos were. The wheel zooms
  from the day to an hour around the pointer; the pointer shows the time.
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Icon from '#lib/ui/Icon.svelte';
	import type { Lane } from './day.js';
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
		ontune = null,
		tuning = null,
		locked = null
	}: {
		/** The whole scale, and the day itself in it (ms read as UTC). */
		from: number;
		to: number;
		dayFrom: number;
		dayTo: number;
		lanes: Lane[];
		light?: LightSpan[];
		onselect: (id: string) => void;
		/** The circle of a lane: the camera shown or left out of the day. */
		ontoggle?: ((key: string) => void) | null;
		/** The name of a lane: its clock set. */
		ontune?: ((key: string) => void) | null;
		/** The camera whose clock is being set. */
		tuning?: string | null;
		/** A shift is tried on this camera: the others wait, and it stays shown. */
		locked?: string | null;
	} = $props();

	const LANE = 26;
	const AXIS = 20;
	const HOUR = 3_600_000;
	const LEAST = HOUR;

	let width = $state(0);
	let view = $state<{ from: number; to: number } | null>(null);
	const shown = $derived(view ?? { from, to });
	let pointer = $state<number | null>(null);

	// A new day: the whole of it again.
	$effect(() => {
		void from;
		void to;
		view = null;
	});

	const x = (t: number) => ((t - shown.from) / (shown.to - shown.from)) * width;
	const height = $derived(AXIS + lanes.length * LANE);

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
	}
</script>

<div class="timeline">
	<ul class="labels" style:padding-top="{AXIS}px">
		{#each lanes as lane (lane.key)}
			<li style:height="{LANE}px" style:--_c={lane.color} class:hidden={lane.hidden}>
				{#if ontoggle}
					<button
						type="button"
						class="swatch swatch--button"
						class:swatch--off={lane.hidden}
						aria-pressed={lane.hidden}
						title={lane.hidden ? m.day_camera_show() : m.day_camera_hide()}
						aria-label={lane.hidden
							? m.day_camera_show_named({ camera: lane.label })
							: m.day_camera_hide_named({ camera: lane.label })}
						disabled={locked === lane.key}
						onclick={() => ontoggle(lane.key)}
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
						onclick={() => ontune(lane.key)}>{lane.label}<Icon name="clock" size={11} /></button
					>
				{:else}
					<span class="name" title={lane.label}>{lane.label}</span>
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
				onwheel={zoom}
				onpointermove={move}
				onpointerleave={() => (pointer = null)}
			>
				{#each light as span (span.from)}
					{#if span.light !== 'day' && span.to > shown.from && span.from < shown.to}
						<rect
							class="light light--{span.light}"
							x={x(span.from)}
							width={x(span.to) - x(span.from)}
							y={AXIS}
							height={height - AXIS}
						/>
					{/if}
				{/each}
				{#each hours as t (t)}
					<line class="hour" x1={x(t)} x2={x(t)} y1={AXIS - 4} y2={height} />
					<text class="hour-text" x={x(t)} y={AXIS - 7}>{clock(t)}</text>
				{/each}
				{#each lanes as lane, i (lane.key)}
					{@const y = AXIS + i * LANE}
					<line class="lane" x1="0" x2={width} y1={y + LANE} y2={y + LANE} />
					{#each lane.strokes as stroke (stroke.id)}
						{#if stroke.t >= shown.from && stroke.t <= shown.to}
							<!-- svelte-ignore a11y_click_events_have_key_events -->
							<g
								class="stroke"
								class:stroke--chosen={stroke.chosen}
								style:--_c={lane.color}
								onclick={() => onselect(stroke.id)}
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
					{#each lane.cuts ?? [] as cut (cut.t)}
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
					<rect class="overlap" x="0" width={x(dayFrom)} y={AXIS} height={height - AXIS} />
				{/if}
				{#if dayTo < shown.to}
					<rect
						class="overlap"
						x={x(dayTo)}
						width={width - x(dayTo)}
						y={AXIS}
						height={height - AXIS}
					/>
				{/if}
				{#if pointer !== null}
					<line class="pointer" x1={x(pointer)} x2={x(pointer)} y1={AXIS} y2={height} />
					<text class="pointer-text" x={x(pointer) + 4} y={AXIS + 11}>{clock(pointer)}</text>
				{/if}
			</svg>
		{/if}
	</div>
	{#if view}
		<button type="button" class="st-btn st-btn--sm whole" onclick={() => (view = null)}>
			{m.day_timeline_whole()}
		</button>
	{/if}
</div>

<style>
	.timeline {
		position: relative;
		display: grid;
		grid-template-columns: minmax(8rem, 17rem) 1fr;
		gap: var(--space-2);
		user-select: none;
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
</style>
