<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Where the camera was from photo to photo: a line jumping between the two places. The photos
     stand evenly, not by their time: a jump of seconds would not show beside hours. -->
<script lang="ts">
	import type { CasePhoto } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { SIDES } from './checks.js';

	let {
		photos,
		chosen,
		label
	}: { photos: CasePhoto[]; chosen: ReadonlySet<string>; label: string } = $props();

	const LEFT = 28;
	const RIGHT = 12;
	const ROWS = [14, 46];
	let width = $state(0);
	const step = $derived((width - LEFT - RIGHT) / Math.max(photos.length - 1, 1));
	const points = $derived(
		photos.map((p, i) => ({ p, x: LEFT + i * step, y: ROWS[p.side] ?? ROWS[0] }))
	);
	const radius = $derived(Math.min(5, Math.max(2, step / 2)));
	const time = new Intl.DateTimeFormat(getLocale(), { timeStyle: 'medium', timeZone: 'UTC' });
	const at = (p: CasePhoto | undefined) =>
		p ? time.format(new Date(`${p.item.local_taken_at.slice(0, 19)}Z`)) : '';
</script>

<figure>
	<figcaption>{m.checks_timeline()}</figcaption>
	<div bind:clientWidth={width}>
		<svg {width} height="60" role="img" aria-label={label}>
			{#each SIDES as side, i (i)}
				<line class="row" x1={LEFT} x2={width - RIGHT} y1={ROWS[i]} y2={ROWS[i]} />
				<text x="4" y={ROWS[i] + 5}>{side.letter()}</text>
			{/each}
			<polyline points={points.map(({ x, y }) => `${x},${y}`).join(' ')} />
			{#each points as { p, x, y } (p.item.id)}
				<circle
					class:chosen={chosen.has(p.item.id)}
					cx={x}
					cy={y}
					r={radius}
					style:fill={SIDES[p.side]?.color}><title>{at(p)}</title></circle
				>
			{/each}
		</svg>
	</div>
	<div class="ends"><span>{at(photos[0])}</span><span>{at(photos.at(-1))}</span></div>
</figure>

<style>
	figure {
		margin: 0;
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	figcaption,
	.ends {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	figcaption {
		margin-bottom: var(--space-2);
	}
	svg {
		display: block;
	}
	.row {
		stroke: var(--color-border);
	}
	polyline {
		fill: none;
		stroke: var(--color-text-muted);
		stroke-width: 1.5;
	}
	text {
		fill: var(--color-text-muted);
		font-size: var(--text-sm);
	}
	circle.chosen {
		stroke: var(--color-text);
		stroke-width: 2;
	}
	.ends {
		display: flex;
		justify-content: space-between;
		padding-left: 1.25rem;
		font-variant-numeric: tabular-nums;
	}
</style>
