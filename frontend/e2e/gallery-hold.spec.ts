// SPDX-License-Identifier: AGPL-3.0-or-later
// The gallery rebuilt stays at the photo the user looked at (D-302): after a change of the size,
// shape or fit of the tiles, the filter panel folded or the width of the window, the first photo in
// view is in the same place on the screen, and the scrubber sets off the same year.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, type FakePhoto } from './fake-api.js';

/** Four years of photos, two a day, newest first. */
function years(): FakePhoto[] {
	const photos: FakePhoto[] = [];
	for (let day = Date.UTC(2024, 11, 31); day >= Date.UTC(2021, 0, 1); day -= 86_400_000) {
		const date = new Date(day).toISOString().slice(0, 10);
		for (const hour of ['18', '09']) {
			const n = photos.length;
			photos.push({
				id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
				local_taken_at: `${date}T${hour}:00:00`,
				type: 'IMAGE',
				people: false,
				camera: 'Canon|EOS R6',
				width: n % 3 ? 4000 : 3000,
				height: n % 3 ? 3000 : 4000
			});
		}
	}
	return photos;
}

/** The first photo in view under the bars over the gallery, with the top of its tile. */
const firstInView = (page: Page) =>
	page.evaluate(() => {
		const bars = document.querySelector('.bars')!.getBoundingClientRect().bottom;
		for (const tile of document.querySelectorAll<HTMLElement>('[data-asset]')) {
			const box = tile.getBoundingClientRect();
			if (box.bottom > bars) return { id: tile.dataset.asset!, top: Math.round(box.top) };
		}
		return null;
	});

/** Every month on screen has its photos (none is still the empty block of a month loading). */
const loadedOnScreen = (page: Page) =>
	page.evaluate(() =>
		[...document.querySelectorAll('[data-month]')].every((month) => {
			const box = month.getBoundingClientRect();
			const onScreen = box.bottom > 0 && box.top < window.innerHeight;
			return !onScreen || month.querySelector('[data-asset]') !== null;
		})
	);

/** The gallery settled: the months on screen loaded and the first photo no longer moving. */
async function settled(page: Page) {
	let last = '';
	await expect
		.poll(async () => {
			const now = JSON.stringify(await firstInView(page));
			const still = now === last && (await loadedOnScreen(page));
			last = now;
			return still;
		})
		.toBe(true);
	return (await firstInView(page))!;
}

const currentYear = (page: Page) =>
	page.getByRole('scrollbar').locator('[aria-current="true"]').textContent();

test.use({ viewport: { width: 1280, height: 900 } });

test('the photo in view and the year stay through every rebuild', async ({ page }) => {
	await fakeCore(page, years());
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();

	// Well into the gallery, at a photo of 2022 or so.
	await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight * 0.6));
	const before = await settled(page);
	const year = await currentYear(page);
	expect(year).toMatch(/^202[1-3]$/);

	const stays = async (what: string) => {
		await expect
			.poll(async () => {
				const now = await firstInView(page);
				return now && now.id === before.id && Math.abs(now.top - before.top) <= 2;
			}, what)
			.toBe(true);
		await expect.poll(() => currentYear(page), what).toBe(year);
	};

	await page.getByRole('slider', { name: 'Tile size' }).fill('1');
	await stays('a smaller size');
	await page.getByRole('slider', { name: 'Tile size' }).fill('4');
	await stays('a larger size');
	await page.getByRole('radio', { name: '4:3' }).click();
	await stays('4:3');
	await page.getByRole('radio', { name: 'Fit' }).click();
	await stays('fit');
	await page.getByRole('button', { name: 'Fold the filters' }).click();
	await stays('the filter panel folded');
	await page.getByRole('button', { name: 'Unfold the filters' }).click();
	await stays('the filter panel unfolded');
	await page.setViewportSize({ width: 1000, height: 900 });
	await stays('a narrower window');
	await page.setViewportSize({ width: 1500, height: 900 });
	await stays('a wider window');
});
