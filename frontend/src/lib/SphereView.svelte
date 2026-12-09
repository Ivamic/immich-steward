<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- A 360 degree photo as a sphere to look around in (Photo Sphere Viewer, D-305): dragged or
     turned by the arrows of a touch, zoomed by the wheel or two fingers. `spin` turns it slowly by
     itself until the user turns or zooms it; `still` takes no input (the quick look of a long
     press: the pointer is still down). The viewer and three.js load on the first sphere only.
     The picture starts with `src` and changes to `full` once that arrives, where it stood. Until
     the sphere is drawn, whatever is under it shows (the thumbnail). -->
<script lang="ts">
	import type { Viewer } from '@photo-sphere-viewer/core';
	import { onDestroy } from 'svelte';

	let {
		src,
		full,
		label,
		spin = false,
		still = false,
		look,
		onready,
		onerror
	}: {
		src: string;
		/** A larger picture to change to once it has loaded (the original). */
		full?: string;
		label: string;
		spin?: boolean;
		still?: boolean;
		/** Where to look first, in degrees: yaw 0 is the middle of the picture, to the right
		 * positive; pitch up positive; fov the width of view (the viewer takes 30 to 90). */
		look?: { yaw: number; pitch: number; fov: number };
		onready?: () => void;
		/** The picture or WebGL failed: the page shows the photo flat instead. */
		onerror?: () => void;
	} = $props();

	/** One turn in 40 seconds: slow enough to look at, fast enough to see it is a sphere. */
	const SPIN = '1.5rpm';
	// The widths of view of the viewer, as its zoom level 100 and 0 (its defaults).
	const FOV = { min: 30, max: 90 };

	let box: HTMLDivElement;
	let viewer: Viewer | undefined;
	let gone = false;
	let shown = $state(false);

	$effect(() => {
		const start = { src, full, spin, still, look };
		let cancelled = false;
		void (async () => {
			try {
				const [{ Viewer }, autorotate] = await Promise.all([
					import('@photo-sphere-viewer/core'),
					start.spin ? import('@photo-sphere-viewer/autorotate-plugin') : null,
					import('@photo-sphere-viewer/core/index.css')
				]);
				if (cancelled || gone) return;
				const made = new Viewer({
					container: box,
					panorama: start.src,
					navbar: false,
					keyboard: false,
					loadingTxt: '',
					mousewheel: !start.still,
					mousemove: !start.still,
					touchmoveTwoFingers: false,
					defaultZoomLvl: start.look
						? Math.min(100, Math.max(0, ((FOV.max - start.look.fov) / (FOV.max - FOV.min)) * 100))
						: 0,
					...(start.look
						? { defaultYaw: `${start.look.yaw}deg`, defaultPitch: `${start.look.pitch}deg` }
						: {}),
					plugins: autorotate
						? [
								[
									autorotate.AutorotatePlugin,
									{
										autostartDelay: 0,
										// Stops for good once the user turns or zooms it.
										autostartOnIdle: false,
										autorotateSpeed: SPIN,
										autorotatePitch: 0
									}
								]
							]
						: []
				});
				viewer = made;
				made.addEventListener('ready', () => {
					shown = true;
					onready?.();
					if (start.full && start.full !== start.src) {
						made.setPanorama(start.full, { transition: false, showLoader: false }).catch(() => {});
					}
				});
				// The first picture failed; the original failing after it keeps the preview.
				made.addEventListener('panorama-error', () => {
					if (!shown) onerror?.();
				});
			} catch {
				// No WebGL, or the viewer did not load.
				if (!cancelled) onerror?.();
			}
		})();
		return () => {
			cancelled = true;
			viewer?.destroy();
			viewer = undefined;
			shown = false;
		};
	});

	onDestroy(() => (gone = true));
</script>

<div
	class="sphere"
	class:shown
	class:still
	bind:this={box}
	role="img"
	aria-label={label}
	data-sphere={shown ? 'ready' : 'loading'}
></div>

<style>
	.sphere {
		position: absolute;
		inset: 0;
		opacity: 0;
		transition: opacity var(--duration-base, 200ms) ease;
		cursor: grab;
	}
	.sphere.shown {
		opacity: 1;
	}
	.sphere.still {
		cursor: default;
		pointer-events: none;
	}
	.sphere:active {
		cursor: grabbing;
	}
	/* The viewer's own background shows only before the picture: the thumbnail under it does. */
	.sphere :global(.psv-container) {
		background: transparent;
	}
</style>
