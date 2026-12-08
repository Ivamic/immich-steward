// SPDX-License-Identifier: AGPL-3.0-or-later
// How fast the thumbnails of the gallery come while scrolling (`pnpm bench:thumbnails`; not run
// in CI). The core is played by `e2e/fake-api.ts`; its thumbnails come through a queue like the
// core's pool to Immich: `SLOTS` at a time, `SERVE_MS` each; a request the browser dropped is
// skipped when its turn comes (as the core does from 0.18, D-299; `BENCH_SERVE_DROPPED=1`: served
// anyway, as before). Prints the times and the requests to the console.
import { test, type Page } from '@playwright/test';
import { fakeCore, type FakePhoto } from '../e2e/fake-api';

const SLOTS = Number(process.env.BENCH_SLOTS ?? 8);
const SERVE_MS = Number(process.env.BENCH_SERVE_MS ?? 60);
const RUNS = Number(process.env.BENCH_RUNS ?? 3);
const SERVE_DROPPED = process.env.BENCH_SERVE_DROPPED === '1';
// A quick scroll: this many jumps of this many screens, this far apart.
const JUMPS = 8;
const JUMP_SCREENS = 2.5;
const JUMP_MS = 150;

/** Three years of photos, four a day. */
function bigLibrary(): FakePhoto[] {
	const photos: FakePhoto[] = [];
	const day = new Date(Date.UTC(2024, 11, 31));
	while (day.getUTCFullYear() >= 2022) {
		for (let hour = 18; hour >= 9; hour -= 3) {
			const n = photos.length;
			photos.push({
				id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
				local_taken_at: `${day.toISOString().slice(0, 10)}T${String(hour).padStart(2, '0')}:00:00`,
				type: n % 10 === 9 ? 'VIDEO' : 'IMAGE',
				people: n % 3 === 0,
				camera: n % 2 ? 'Apple|iPhone 15' : 'Canon|EOS R6',
				width: n % 4 === 0 ? 3000 : 4000,
				height: n % 4 === 0 ? 4000 : 3000
			});
		}
		day.setUTCDate(day.getUTCDate() - 1);
	}
	return photos;
}

interface Served {
	id: string;
	asked: number;
	done: number;
	dropped: boolean;
	// Dropped before its turn: not served.
	skipped: boolean;
}

const PIXEL = Buffer.from(
	'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"><rect width="8" height="8" fill="#888"/></svg>'
);

/** The thumbnails through a queue of `SLOTS`; what it served, and when. */
async function slowThumbnails(page: Page): Promise<Served[]> {
	const served: Served[] = [];
	const queue: (() => void)[] = [];
	let busy = 0;
	const next = () => {
		if (busy >= SLOTS) return;
		const go = queue.shift();
		if (go) {
			busy++;
			go();
		}
	};
	const dropped = new Set<string>();
	page.on('requestfailed', (request) => {
		if (request.url().includes('/thumbnail')) dropped.add(request.url());
	});
	await page.route('**/api/assets/*/thumbnail*', async (route) => {
		const url = route.request().url();
		const entry: Served = {
			id: new URL(url).pathname.split('/')[3],
			asked: Date.now(),
			done: 0,
			dropped: false,
			skipped: false
		};
		served.push(entry);
		await new Promise<void>((start) => {
			queue.push(start);
			next();
		});
		if (!SERVE_DROPPED && dropped.has(url)) {
			busy--;
			next();
			entry.done = Date.now();
			entry.dropped = entry.skipped = true;
			return;
		}
		await new Promise((resolve) => setTimeout(resolve, SERVE_MS));
		busy--;
		next();
		entry.done = Date.now();
		entry.dropped = dropped.has(url);
		await route
			.fulfill({ contentType: 'image/svg+xml', body: PIXEL })
			.catch(() => (entry.dropped = true));
	});
	return served;
}

/** Milliseconds until every tile on screen shows its thumbnail. */
async function filled(page: Page, since: number): Promise<number> {
	await page.waitForFunction(
		() => {
			const tiles = [...document.querySelectorAll<HTMLImageElement>('a.tile img')].filter((img) => {
				const box = img.getBoundingClientRect();
				return box.bottom > 0 && box.top < window.innerHeight;
			});
			return tiles.length > 0 && tiles.every((img) => img.classList.contains('loaded'));
		},
		undefined,
		{ timeout: 60_000, polling: 20 }
	);
	return Date.now() - since;
}

const median = (values: number[]) =>
	[...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];

test('thumbnails while scrolling', async ({ browser }) => {
	test.setTimeout(10 * 60_000);
	const results: Record<string, number>[] = [];
	for (let run = 0; run < RUNS; run++) {
		const context = await browser.newContext();
		const page = await context.newPage();
		await fakeCore(page, bigLibrary());
		const served = await slowThumbnails(page);

		const opened = Date.now();
		await page.goto('/');
		const first = await filled(page, opened);
		const before = served.length;
		// From the start of the page: the first thumbnail asked for, and the last of the screen.
		const firstAsked = await page.evaluate(() =>
			Math.round(
				Math.min(
					...performance
						.getEntriesByType('resource')
						.filter((e) => e.name.includes('/thumbnail'))
						.map((e) => e.startTime)
				)
			)
		);

		for (let jump = 0; jump < JUMPS; jump++) {
			await page.evaluate(
				(screens) => window.scrollBy(0, screens * window.innerHeight),
				JUMP_SCREENS
			);
			await page.waitForTimeout(JUMP_MS);
		}
		const stopped = Date.now();
		const afterScroll = await filled(page, stopped);
		// What is on screen at the end, to tell the useful requests from the others.
		const onScreen = new Set(
			await page.evaluate(() =>
				[...document.querySelectorAll<HTMLAnchorElement>('a.tile')]
					.filter((a) => {
						const box = a.getBoundingClientRect();
						return box.bottom > 0 && box.top < window.innerHeight;
					})
					.map((a) => a.dataset.asset ?? '')
			)
		);
		const scrolled = served.slice(before);
		// Served after the scroll stopped, but for tiles no longer on screen: the waiting they caused.
		const wasted = scrolled.filter(
			(s) => s.done > stopped && !s.skipped && !onScreen.has(s.id)
		).length;
		results.push({
			first_screen_ms: first,
			first_thumbnail_asked_ms: firstAsked,
			after_scroll_ms: afterScroll,
			requests_first: before,
			requests_scroll: scrolled.length,
			dropped_by_browser: scrolled.filter((s) => s.dropped).length,
			skipped_by_core: scrolled.filter((s) => s.skipped).length,
			served_after_stop_off_screen: wasted,
			on_screen: onScreen.size
		});
		await context.close();
	}
	const summary = Object.fromEntries(
		Object.keys(results[0]).map((key) => [key, median(results.map((r) => r[key]))])
	);
	console.log(`\nthumbnails bench (slots ${SLOTS}, ${SERVE_MS} ms each, median of ${RUNS}):`);
	console.table(results);
	console.log(JSON.stringify(summary));
});
