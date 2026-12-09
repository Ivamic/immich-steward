<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The photo beside a 360 degree street-level panorama it was matched with, three ways:
     as from the photo (a view cut from the panorama where the photo looks, as wide as it; the
     lines between the points both show), the whole panorama flat with the lines, or a sphere to
     look around in, turned the same way. The view is cut in the browser from the preview the
     card already shows: nothing more is asked of the provider. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { StreetMatch } from '#lib/api.js';
	import { m } from '#lib/paraglide/messages.js';
	import SphereView from '#lib/SphereView.svelte';
	import PairView from '#lib/ui/PairView.svelte';
	import { renderView, viewLines, viewOf, type PanoView } from './panoView.js';

	let {
		photo,
		pano,
		match,
		photoAlt,
		panoAlt,
		caption,
		note
	}: {
		photo: string;
		/** The panorama (equirectangular), from the core. */
		pano: string;
		/** What the worker found; without the lines of its points only the whole panorama. */
		match: StreetMatch | null;
		photoAlt: string;
		panoAlt: string;
		caption: Snippet;
		note?: Snippet;
	} = $props();

	type Way = 'view' | 'whole' | 'look';
	// Cut from a preview of 2048 px: wider than twice its own pixels shows nothing more.
	const WIDTH = { min: 480, max: 1280 };

	let way = $state<Way>('view');
	let shot = $state<{ url: string; view: PanoView; aspect: number } | null>(null);
	// The view could not be cut (no points, the picture failed): the whole panorama.
	let failed = $state(false);

	const lines = $derived(match?.checked ? match.lines : []);
	const canCut = $derived(lines.length > 0 && !failed);
	const shown = $derived<Way>(way === 'view' && !canCut ? 'whole' : way);

	function load(src: string): Promise<HTMLImageElement> {
		const image = new Image();
		image.src = src;
		return image.decode().then(() => image);
	}

	async function cut(
		photoSrc: string,
		panoSrc: string,
		found: StreetMatch
	): Promise<{ url: string; view: PanoView; aspect: number } | null> {
		const [a, b] = await Promise.all([load(photoSrc), load(panoSrc)]);
		const aspect = a.naturalWidth / a.naturalHeight;
		const view = viewOf(found, aspect);
		if (!view) return null;
		const source = document.createElement('canvas');
		source.width = b.naturalWidth;
		source.height = b.naturalHeight;
		const from = source.getContext('2d', { willReadFrequently: true });
		if (!from) return null;
		from.drawImage(b, 0, 0);
		const pixels = from.getImageData(0, 0, source.width, source.height);
		const width = Math.round(
			Math.min(WIDTH.max, Math.max(WIDTH.min, ((2 * source.width * view.hfov) / 360) | 0))
		);
		const height = Math.max(1, Math.round(width / aspect));
		const out = document.createElement('canvas');
		out.width = width;
		out.height = height;
		const to = out.getContext('2d');
		if (!to) return null;
		to.putImageData(new ImageData(renderView(pixels, view, width, height), width, height), 0, 0);
		const blob = await new Promise<Blob | null>((done) => out.toBlob(done, 'image/jpeg', 0.9));
		return blob ? { url: URL.createObjectURL(blob), view, aspect } : null;
	}

	// Cut anew for another panorama or another answer of the worker.
	$effect(() => {
		const found = match;
		const panoSrc = pano;
		const photoSrc = photo;
		failed = false;
		shot = null;
		if (!found?.checked || !found.lines.length) return;
		let cancelled = false;
		let made: string | null = null;
		cut(photoSrc, panoSrc, found)
			.then((result) => {
				if (cancelled) {
					if (result) URL.revokeObjectURL(result.url);
					return;
				}
				made = result?.url ?? null;
				if (result) shot = result;
				else failed = true;
			})
			.catch(() => {
				if (!cancelled) failed = true;
			});
		return () => {
			cancelled = true;
			if (made) URL.revokeObjectURL(made);
		};
	});

	const look = $derived(
		shot
			? { yaw: shot.view.yaw, pitch: shot.view.pitch, fov: shot.view.hfov }
			: match?.offset != null
				? { yaw: match.offset, pitch: 0, fov: match.fov ?? 65 }
				: undefined
	);

	const ways = $derived<{ id: Way; label: string; hint: string }[]>([
		...(canCut
			? [
					{
						id: 'view' as const,
						label: m.street_pano_as_photo(),
						hint: m.street_pano_as_photo_hint()
					}
				]
			: []),
		{ id: 'whole', label: m.street_pano_whole(), hint: m.street_pano_whole_hint() },
		{ id: 'look', label: m.street_pano_look(), hint: m.street_pano_look_hint() }
	]);
</script>

<div class="st-seg st-seg--xs ways" role="radiogroup" aria-label={m.street_pano_ways()}>
	{#each ways as option (option.id)}
		<button
			type="button"
			role="radio"
			aria-checked={shown === option.id}
			title={option.hint}
			onclick={() => (way = option.id)}
		>
			{option.label}
		</button>
	{/each}
</div>

{#if shown === 'view'}
	{#if shot}
		<PairView
			first={{ src: photo, alt: photoAlt, caption: photoAlt }}
			second={{ src: shot.url, alt: panoAlt }}
			lines={viewLines(lines, shot.view)}
			secondCaption={caption}
			{note}
		/>
	{:else}
		<!-- The size of the photo, while the view is cut (a moment). -->
		<div class="pair">
			<img src={photo} alt={photoAlt} />
			<div class="st-skel" data-cutting></div>
		</div>
	{/if}
{:else if shown === 'whole'}
	<PairView
		first={{ src: photo, alt: photoAlt, caption: photoAlt }}
		second={{ src: pano, alt: panoAlt }}
		{lines}
		secondCaption={caption}
		{note}
	/>
{:else}
	<div class="pair">
		<figure>
			<img src={photo} alt={photoAlt} />
			<figcaption>{photoAlt}</figcaption>
		</figure>
		<figure>
			<div class="sphere" style:aspect-ratio={shot?.aspect ?? 4 / 3}>
				<SphereView src={pano} label={panoAlt} {look} />
			</div>
			<figcaption>{@render caption()}</figcaption>
		</figure>
	</div>
{/if}

<style>
	.ways {
		align-self: flex-start;
		margin-bottom: var(--space-2);
	}
	.pair {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: var(--space-3);
		align-items: start;
	}
	figure {
		margin: 0;
	}
	img {
		display: block;
		width: 100%;
	}
	.st-skel {
		height: 100%;
		min-height: 12rem;
	}
	.sphere {
		position: relative;
		overflow: hidden;
		border-radius: var(--radius-md);
		background: var(--color-stage);
	}
	figcaption {
		margin-top: var(--space-1);
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
</style>
