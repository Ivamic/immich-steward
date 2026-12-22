// SPDX-License-Identifier: AGPL-3.0-or-later
// The winter holidays of 2026/27: a hat on the logo, and what it hides.

/** The last day of the hat, by the clock of the browser. */
const LAST_DAY = new Date(2027, 0, 15);

export function isFestive(now: Date): boolean {
	return now < new Date(LAST_DAY.getFullYear(), LAST_DAY.getMonth(), LAST_DAY.getDate() + 1);
}

export const SNOW_MS = 15_000;
/** The snow thins out at the end rather than stops. */
const FADE_MS = 3_000;

/** How much of the snow is seen `elapsed` ms after its start: 0..1. */
export function snowOpacity(elapsed: number): number {
	return Math.max(0, Math.min(1, elapsed / 600, (SNOW_MS - elapsed) / FADE_MS));
}

type Flake = { x: number; y: number; r: number; speed: number; sway: number; phase: number };

/** Lets it snow on a canvas over the page; `done` when it is over. Returns how to stop it. */
export function snow(canvas: HTMLCanvasElement, done: () => void): () => void {
	const context = canvas.getContext('2d');
	if (!context) {
		done();
		return () => {};
	}
	const ratio = Math.min(window.devicePixelRatio || 1, 2);
	const fit = () => {
		canvas.width = innerWidth * ratio;
		canvas.height = innerHeight * ratio;
	};
	fit();
	addEventListener('resize', fit);
	const count = Math.min(160, Math.round(innerWidth / 9));
	const flakes: Flake[] = Array.from({ length: count }, () => ({
		x: Math.random(),
		// Above the page at first: the snow comes from the top.
		y: -Math.random() * 1.1,
		r: 1.5 + Math.random() * 2.5,
		speed: 0.1 + Math.random() * 0.12,
		sway: 6 + Math.random() * 14,
		phase: Math.random() * Math.PI * 2
	}));
	let frame = 0;
	let start: number | undefined;
	let last = 0;
	const draw = (now: number) => {
		start ??= now;
		const elapsed = now - start;
		// A tab left in the background gets no frames: no leap when it is back.
		const step = Math.min(now - (last || now), 50) / 1000;
		last = now;
		if (elapsed >= SNOW_MS) {
			stop();
			done();
			return;
		}
		context.setTransform(ratio, 0, 0, ratio, 0, 0);
		context.clearRect(0, 0, innerWidth, innerHeight);
		context.globalAlpha = snowOpacity(elapsed);
		// White with a blue rim: seen on the light theme too.
		context.fillStyle = '#fff';
		context.strokeStyle = 'rgb(120 160 205 / 0.75)';
		for (const flake of flakes) {
			flake.y += flake.speed * step;
			if (flake.y > 1.02) flake.y = -0.02;
			const x = flake.x * innerWidth + Math.sin(elapsed / 900 + flake.phase) * flake.sway;
			context.beginPath();
			context.arc(x, flake.y * innerHeight, flake.r, 0, Math.PI * 2);
			context.fill();
			context.stroke();
		}
		frame = requestAnimationFrame(draw);
	};
	const stop = () => {
		cancelAnimationFrame(frame);
		removeEventListener('resize', fit);
	};
	frame = requestAnimationFrame(draw);
	return stop;
}
