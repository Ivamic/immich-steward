<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  Timeline scrubber on the right edge, like in Immich: year labels and month ticks placed in
  proportion to where the months are in the page. Hovering shows the month, clicking or
  dragging scrolls there. A column of its own, of a fixed width, beside the gallery: a rebuilt
  grid does not move it (D-302). The year at the place on screen is set off.
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { monthTitle } from './month.js';
	import { scrubberMarks, type Segment } from './scrubber.js';

	let {
		timeline,
		top = 0
	}: {
		timeline: HTMLElement;
		/** Height of the filter bar over the gallery: the scrubber starts below it. */
		top?: number;
	} = $props();

	let bar = $state<HTMLElement>();
	let barHeight = $state(0);
	let segments = $state<Segment[]>([]);
	let total = $state(1);
	let scrollRatio = $state(0);
	let hover = $state<{ y: number; month: string } | null>(null);
	let dragging = false;

	function measure() {
		const base = timeline.offsetTop;
		segments = [...timeline.querySelectorAll<HTMLElement>('[data-month]')].map((el) => ({
			month: el.dataset.month ?? '',
			top: el.offsetTop - base,
			height: el.offsetHeight
		}));
		total = Math.max(1, timeline.offsetHeight);
		updateScroll();
	}

	function updateScroll() {
		const position = window.scrollY - timeline.offsetTop + window.innerHeight * 0.2;
		scrollRatio = Math.min(1, Math.max(0, position / total));
	}

	const toY = (px: number) => (px / total) * barHeight;

	const marks = $derived(scrubberMarks(segments, toY));
	// The year of the month at the place on screen.
	const year = $derived(
		(segments.findLast((s) => s.top <= scrollRatio * total) ?? segments[0])?.month.slice(0, 4)
	);

	function segmentAt(clientY: number): Segment | undefined {
		if (!bar) return undefined;
		const px = ((clientY - bar.getBoundingClientRect().top) / barHeight) * total;
		return segments.findLast((s) => s.top <= px) ?? segments[0];
	}

	function scrollToPointer(clientY: number) {
		if (!bar) return;
		const ratio = Math.min(1, Math.max(0, (clientY - bar.getBoundingClientRect().top) / barHeight));
		window.scrollTo({ top: timeline.offsetTop + ratio * total - window.innerHeight * 0.2 });
	}

	function onpointermove(event: PointerEvent) {
		const segment = segmentAt(event.clientY);
		if (segment && bar) {
			hover = { y: event.clientY - bar.getBoundingClientRect().top, month: segment.month };
		}
		if (dragging) scrollToPointer(event.clientY);
	}

	function onpointerdown(event: PointerEvent) {
		dragging = true;
		bar?.setPointerCapture(event.pointerId);
		scrollToPointer(event.clientY);
	}

	// The marks are measured once a rebuild is over (the months laid out again, their photos
	// loaded), not on every frame of it.
	const SETTLE_MS = 120;
	$effect(() => {
		measure();
		let timer: ReturnType<typeof setTimeout> | undefined;
		const measureSoon = () => {
			clearTimeout(timer);
			timer = setTimeout(measure, SETTLE_MS);
		};
		// Month heights change when their photos load; re-measure on any size change.
		const observer = new ResizeObserver(measureSoon);
		observer.observe(timeline);
		window.addEventListener('scroll', updateScroll, { passive: true });
		window.addEventListener('resize', measureSoon);
		return () => {
			clearTimeout(timer);
			observer.disconnect();
			window.removeEventListener('scroll', updateScroll);
			window.removeEventListener('resize', measureSoon);
		};
	});
</script>

<div
	class="scrubber"
	role="scrollbar"
	aria-controls="timeline"
	aria-orientation="vertical"
	aria-valuenow={Math.round(scrollRatio * 100)}
	aria-label={m.gallery_scrubber()}
	tabindex="-1"
	bind:this={bar}
	bind:clientHeight={barHeight}
	style:top="calc(var(--header-height) + {top}px + var(--space-2))"
	{onpointermove}
	{onpointerdown}
	onpointerup={() => (dragging = false)}
	onpointerleave={() => (hover = null)}
>
	{#each marks.dots as y (y)}
		<span class="dot" style:top="{y}px"></span>
	{/each}
	{#each marks.years as label (label.year)}
		<span
			class="year"
			class:current={label.year === year}
			aria-current={label.year === year ? 'true' : undefined}
			style:top="{label.y}px">{label.year}</span
		>
	{/each}
	<span class="position" style:top="{scrollRatio * barHeight}px"></span>
	{#if hover}
		<span class="hover-line" style:top="{hover.y}px"></span>
		<span class="hover-label" style:top="{hover.y}px">{monthTitle(hover.month)}</span>
	{/if}
</div>

<style>
	.scrubber {
		position: fixed;
		bottom: 1rem;
		right: 0;
		width: 3.25rem;
		cursor: row-resize;
		user-select: none;
		touch-action: none;
		/* under the sticky filter bar */
		z-index: calc(var(--z-sticky) - 1);
	}
	/* Dots and labels end at the bottom of their month, as in Immich. */
	.dot {
		position: absolute;
		right: 0.5rem;
		width: 4px;
		height: 4px;
		border-radius: 50%;
		transform: translateY(-100%);
		background: var(--color-border-strong);
	}
	.year {
		position: absolute;
		right: 1.1rem;
		transform: translateY(-100%);
		font-size: var(--text-xs);
		line-height: 1;
		color: var(--color-text-muted);
		font-variant-numeric: tabular-nums;
	}
	.year.current {
		color: var(--color-text);
		font-weight: var(--weight-semibold);
	}
	.position {
		position: absolute;
		right: 0;
		width: 100%;
		height: 2px;
		background: var(--color-accent);
	}
	.hover-line {
		position: absolute;
		right: 0;
		width: 100%;
		height: 1px;
		background: var(--color-text);
	}
	.hover-label {
		position: absolute;
		right: 3.5rem;
		transform: translateY(-50%);
		white-space: nowrap;
		padding: var(--space-1) var(--space-2);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-sm);
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		font-variant-numeric: tabular-nums;
		color: var(--color-text);
		background: var(--color-surface-raised);
		box-shadow: var(--shadow-md);
		z-index: var(--z-dropdown);
		pointer-events: none;
	}
</style>
