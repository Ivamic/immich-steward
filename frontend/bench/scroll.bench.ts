// SPDX-License-Identifier: AGPL-3.0-or-later
// How smooth the gallery scrolls (`pnpm exec playwright test --config playwright.bench.config.ts
// scroll`; not run in CI): a large library, thumbnails of a real size coming after `SERVE_MS`,
// a scroll by the wheel, jumps and a drag along the scrubber. Prints the frames longer than 50 ms,
// the long tasks and their total, and (BENCH_PROFILE=1) where the time of the main thread went, by
// function: with BENCH_NO_MINIFY=1 under their own names, with BENCH_DRAG_ONLY=1 for the drag
// alone. BENCH_THUMBS chooses how thumbnails load (`thumbnail.ts`, for comparing).
import { test, type CDPSession, type Page } from '@playwright/test';
import { fakeCore, type FakePhoto } from '../e2e/fake-api';

const SERVE_MS = Number(process.env.BENCH_SERVE_MS ?? 40);
const PROFILE = process.env.BENCH_PROFILE === '1';
const YEARS = Number(process.env.BENCH_YEARS ?? 5);
const PER_DAY = Number(process.env.BENCH_PER_DAY ?? 6);
// Only the drag along the scrubber (for its profile alone).
const DRAG_ONLY = process.env.BENCH_DRAG_ONLY === '1';

function bigLibrary(): FakePhoto[] {
	const photos: FakePhoto[] = [];
	const day = new Date(Date.UTC(2024, 11, 31));
	const last = 2024 - YEARS + 1;
	while (day.getUTCFullYear() >= last) {
		for (let k = 0; k < PER_DAY; k++) {
			const n = photos.length;
			photos.push({
				id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
				local_taken_at: `${day.toISOString().slice(0, 10)}T${String(9 + k).padStart(2, '0')}:00:00`,
				type: n % 10 === 9 ? 'VIDEO' : 'IMAGE',
				people: n % 3 === 0,
				camera: n % 2 ? 'Apple|iPhone 15' : 'Canon|EOS R6',
				width: n % 4 === 0 ? 3000 : 4000,
				height: n % 4 === 0 ? 4000 : 3000,
				live: n % 10 === 4,
				fields: n % 5 === 0 ? { similar_confident: true, geoclip_confident: n % 2 === 0 } : {}
			});
		}
		day.setUTCDate(day.getUTCDate() - 1);
	}
	return photos;
}

/** The thumbnails answered after `SERVE_MS`, as Immich would. */
async function slowThumbnails(page: Page) {
	await page.route('**/api/assets/*/thumbnail*', async (route) => {
		await new Promise((done) => setTimeout(done, SERVE_MS));
		await route.fallback();
	});
}

/** Frames and long tasks while `act` runs. */
async function measure(page: Page, act: () => Promise<void>) {
	await page.evaluate(() => {
		const w = window as unknown as {
			__frames: number[];
			__long: number[];
			__stop: boolean;
			__loaf: { duration: number; render: number; style: number; scripts: string[] }[];
		};
		w.__frames = [];
		w.__long = [];
		w.__loaf = [];
		w.__stop = false;
		new PerformanceObserver((list) => {
			for (const entry of list.getEntries()) w.__long.push(entry.duration);
		}).observe({ type: 'longtask', buffered: false });
		new PerformanceObserver((list) => {
			for (const raw of list.getEntries()) {
				const e = raw as unknown as {
					duration: number;
					renderStart: number;
					styleAndLayoutStart: number;
					startTime: number;
					scripts: {
						duration: number;
						invoker: string;
						sourceFunctionName: string;
						sourceURL: string;
					}[];
				};
				w.__loaf.push({
					duration: e.duration,
					render: e.renderStart ? e.startTime + e.duration - e.renderStart : 0,
					style: e.styleAndLayoutStart ? e.startTime + e.duration - e.styleAndLayoutStart : 0,
					scripts: e.scripts.map(
						(x) =>
							`${Math.round(x.duration)}ms ${x.invoker} ${x.sourceFunctionName} ${x.sourceURL.split('/').pop()}`
					)
				});
			}
		}).observe({ type: 'long-animation-frame', buffered: false });
		let last = performance.now();
		const tick = (now: number) => {
			w.__frames.push(now - last);
			last = now;
			if (!w.__stop) requestAnimationFrame(tick);
		};
		requestAnimationFrame(tick);
	});
	const start = Date.now();
	await act();
	const ms = Date.now() - start;
	return page.evaluate((ms) => {
		const w = window as unknown as {
			__frames: number[];
			__long: number[];
			__stop: boolean;
			__loaf: { duration: number; render: number; style: number; scripts: string[] }[];
		};
		w.__stop = true;
		const frames = w.__frames.slice(1);
		const slow = frames.filter((f) => f > 50);
		return {
			ms,
			frames: frames.length,
			fps: Math.round((frames.length / ms) * 1000),
			slowFrames: slow.length,
			worstFrame: Math.round(Math.max(0, ...frames)),
			longTasks: w.__long.length,
			longTotal: Math.round(w.__long.reduce((a, b) => a + b, 0)),
			blocking: Math.round(w.__long.reduce((a, b) => a + Math.max(0, b - 50), 0)),
			loaf: w.__loaf.length,
			loafTotal: Math.round(w.__loaf.reduce((a, b) => a + b.duration, 0)),
			loafRender: Math.round(w.__loaf.reduce((a, b) => a + b.render, 0)),
			loafStyle: Math.round(w.__loaf.reduce((a, b) => a + b.style, 0)),
			loafScripts: w.__loaf.flatMap((f) => f.scripts).slice(0, 12)
		};
	}, ms);
}

/** The main thread's time by function (self time), from a CPU profile. */
async function topFunctions(cdp: CDPSession) {
	const { profile } = (await cdp.send('Profiler.stop')) as {
		profile: {
			nodes: {
				id: number;
				callFrame: { functionName: string; url: string; lineNumber: number; columnNumber: number };
			}[];
			samples: number[];
			timeDeltas: number[];
		};
	};
	const byNode = new Map(profile.nodes.map((n) => [n.id, n.callFrame]));
	const self = new Map<string, number>();
	profile.samples.forEach((id, i) => {
		const frame = byNode.get(id)!;
		const name = `${frame.functionName || '(anonymous)'} ${frame.url.split('/').pop()}:${frame.lineNumber + 1}:${frame.columnNumber + 1}`;
		self.set(name, (self.get(name) ?? 0) + (profile.timeDeltas[i] ?? 0) / 1000);
	});
	return [...self.entries()]
		.sort((a, b) => b[1] - a[1])
		.slice(0, 25)
		.map(([name, ms]) => `${Math.round(ms).toString().padStart(6)} ms  ${name}`);
}

test('the gallery scrolls smoothly through a large library', async ({ page }) => {
	test.setTimeout(240_000);
	const photos = bigLibrary();
	await fakeCore(page, photos);
	await slowThumbnails(page);
	if (process.env.BENCH_THUMBS) {
		const mode = process.env.BENCH_THUMBS;
		await page.addInitScript((mode) => localStorage.setItem('steward.thumbs', mode), mode);
	}
	await page.goto('/');
	await page.locator('[data-asset] img').first().waitFor();
	await page.waitForTimeout(1500);
	const cdp = await page.context().newCDPSession(page);
	if (PROFILE && !DRAG_ONLY) {
		await cdp.send('Profiler.enable');
		await cdp.send('Profiler.setSamplingInterval', { interval: 200 });
		await cdp.send('Profiler.start');
	}
	await page.mouse.move(800, 500);
	const wheel = await measure(page, async () => {
		if (DRAG_ONLY) return;
		for (let i = 0; i < 120; i++) {
			await page.mouse.wheel(0, 240);
			await page.waitForTimeout(16);
		}
	});
	const jumps = await measure(page, async () => {
		if (DRAG_ONLY) return;
		for (let i = 1; i <= 6; i++) {
			await page.evaluate((i) => window.scrollTo(0, (document.body.scrollHeight * i) / 7), i);
			await page.waitForTimeout(300);
		}
	});
	// Held on the scrubber and moved up and down, looking where to let go.
	const bar = (await page.locator('.scrubber').boundingBox())!;
	const x = bar.x + bar.width / 2;
	if (PROFILE && DRAG_ONLY) {
		await cdp.send('Profiler.enable');
		await cdp.send('Profiler.setSamplingInterval', { interval: 200 });
		await cdp.send('Profiler.start');
	}
	const drag = await measure(page, async () => {
		await page.mouse.move(x, bar.y + 10);
		await page.mouse.down();
		for (const [from, to] of [
			[0.02, 0.6],
			[0.6, 0.3],
			[0.3, 0.9],
			[0.9, 0.5]
		]) {
			for (let i = 0; i <= 120; i++) {
				const at = from + ((to - from) * i) / 120;
				await page.mouse.move(x, bar.y + bar.height * at);
				await page.waitForTimeout(16);
			}
		}
		await page.mouse.up();
	});
	console.log(`photos ${photos.length}, thumbnails after ${SERVE_MS} ms`);
	console.log(
		'DOM',
		await page.evaluate(() => {
			const tiles = document.querySelectorAll('[data-asset]').length;
			const all = document.querySelectorAll('*').length;
			const months = document.querySelectorAll('[data-month]').length;
			const cell = document.querySelector('[data-asset]')?.closest('.st-tile-cell');
			return JSON.stringify({
				tiles,
				all,
				months,
				perTile: cell?.querySelectorAll('*').length,
				cell: cell?.outerHTML.slice(0, 1500)
			});
		})
	);
	console.log('WHEEL', JSON.stringify(wheel));
	console.log('JUMPS', JSON.stringify(jumps));
	console.log('DRAGS', JSON.stringify(drag));
	if (PROFILE) console.log('TOP\n' + (await topFunctions(cdp)).join('\n'));
});
