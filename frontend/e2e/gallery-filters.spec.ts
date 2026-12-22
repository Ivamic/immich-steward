// SPDX-License-Identifier: AGPL-3.0-or-later
// The filter panel of the gallery (D-289) in a browser: the filters go into the address and the
// chips, a section resets alone, the lists open beside the panel, and the gallery stays at the
// photo on screen when the filter changes (D-288).
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

const panel = (page: Page) => page.getByRole('complementary', { name: 'Filters' });

/** The "without / with / only" of a filter of the panel. */
const presence = (page: Page, name: string, value: 'without' | 'with' | 'only') =>
	panel(page).getByRole('radiogroup', { name }).getByRole('radio', { name: value });

/** Opens a folded section of the panel. */
async function openSection(page: Page, title: string) {
	const button = panel(page).getByRole('button', { name: title, exact: false }).first();
	if ((await button.getAttribute('aria-expanded')) === 'false') await button.click();
}

test('360° and Live Photos: kept alone or left out, in "Which photos"', async ({ page }) => {
	await openSection(page, 'Which photos');
	for (const [name, param, kept] of [
		['360°', 'spherical', photos.filter((p) => p.spherical).length],
		['Live Photo', 'live', photos.filter((p) => p.live).length]
	] as const) {
		await presence(page, name, 'only').click();
		await expect(page).toHaveURL(new RegExp(`${param}=only`));
		await expect(page.getByText(`${kept} photos and videos`)).toBeVisible();
		await presence(page, name, 'without').click();
		await expect(page.getByText(`${photos.length - kept} photos and videos`)).toBeVisible();
		await expect(page.getByText(`${name}: without`)).toBeVisible();
		await page.getByRole('button', { name: `Remove this filter: ${name}: without` }).click();
		await expect(page).not.toHaveURL(new RegExp(`${param}=`));
	}
});

test('without the permission, the stacks filter bears a mark that says why', async ({ page }) => {
	const why = panel(page).getByRole('button', { name: 'Why this filter finds nothing' });
	// The key may read the stacks: no mark.
	await openSection(page, 'Which photos');
	await expect(presence(page, 'Immich stacks', 'only')).toBeVisible();
	await expect(why).toHaveCount(0);

	// A key without stack.read.
	await page.unrouteAll();
	await fakeCore(page, photos, { stacksReadable: false });
	await page.reload();
	await openSection(page, 'Which photos');
	await expect(why).toBeVisible();
	const note = panel(page).getByRole('note').filter({ hasText: 'stack.read' });
	await expect(note).toHaveCount(0);
	await why.click();
	await expect(note).toContainText('sign in again with your Immich password');
	await why.click();
	await expect(note).toHaveCount(0);
});

test('a filter goes into the address and the chips', async ({ page }) => {
	await presence(page, 'People', 'only').click();
	await expect(page).toHaveURL(/people=only/);
	await expect(page.getByText('People: only')).toBeVisible();
	const withPeople = photos.filter((p) => p.people).length;
	await expect(page.getByText(`${withPeople} photos and videos`)).toBeVisible();

	// The chip takes it away.
	await page.getByRole('button', { name: 'Remove this filter: People: only' }).click();
	await expect(page).not.toHaveURL(/people=/);
});

test('the Immich stacks: kept alone or left out, in "Which photos"', async ({ page }) => {
	await openSection(page, 'Which photos');
	await presence(page, 'Immich stacks', 'only').click();
	await expect(page).toHaveURL(/stacked=only/);
	const stacked = photos.filter((p) => p.stacked).length;
	await expect(page.getByText(`${stacked} photos and videos`)).toBeVisible();
	await presence(page, 'Immich stacks', 'without').click();
	await expect(page).toHaveURL(/stacked=without/);
	await expect(page.getByText(`${photos.length - stacked} photos and videos`)).toBeVisible();
	await expect(page.getByText('Immich stacks: without')).toBeVisible();
});

test('a section resets alone', async ({ page }) => {
	await presence(page, 'People', 'without').click();
	await openSection(page, 'Which photos');
	await panel(page).getByRole('button', { name: 'Portrait' }).click();
	await expect(page).toHaveURL(/people=without/);
	await expect(page).toHaveURL(/orientation=portrait/);

	await panel(page).getByRole('button', { name: 'Reset “In the photo”' }).click();
	await expect(page).not.toHaveURL(/people=/);
	await expect(page).toHaveURL(/orientation=portrait/);
});

test('the list of cameras opens beside the panel, in the window', async ({ page }) => {
	await openSection(page, 'Which photos');
	await panel(page).getByRole('button', { name: 'Camera' }).click();
	const list = page.getByRole('listbox', { name: 'Camera' });
	await expect(list).toBeVisible();

	const aside = (await panel(page).boundingBox())!;
	const box = (await list.boundingBox())!;
	expect(box.x).toBeGreaterThanOrEqual(aside.x + aside.width);
	expect(box.y + box.height).toBeLessThanOrEqual(900);

	await list.getByRole('option', { name: /iPhone 15/ }).click();
	await expect(page).toHaveURL(/camera=Apple%7CiPhone\+15|camera=Apple%7CiPhone%2015/);
});

/** The first photo whose tile is below the bars over the gallery, and where its top is. */
async function photoOnScreen(page: Page): Promise<{ id: string; top: number }> {
	return page.evaluate(() => {
		const bars = document.querySelector('.bars')!.getBoundingClientRect().bottom;
		for (const tile of document.querySelectorAll<HTMLElement>('[data-asset]')) {
			const { top, bottom } = tile.getBoundingClientRect();
			if (bottom > bars) return { id: tile.dataset.asset!, top };
		}
		throw new Error('no photo on screen');
	});
}

/** Scrolls until a photo of July is the first one on screen. */
async function scrollToJuly(page: Page) {
	await page.locator('[data-month="2024-07"]').scrollIntoViewIfNeeded();
	await page.mouse.wheel(0, 300);
	await expect
		.poll(async () => {
			// None for a moment while the months are drawn: asked again (a poll does not outlive an
			// error).
			const seen = await photoOnScreen(page).catch(() => null);
			return photos.find((p) => p.id === seen?.id)?.local_taken_at ?? '';
		})
		.toMatch(/^2024-07/);
}

test('the gallery stays at the photo on screen when the filter changes', async ({ page }) => {
	await scrollToJuly(page);
	const before = await photoOnScreen(page);
	const kept = photos.find((p) => p.id === before.id)!;

	// The photo stays: a filter that keeps it (its camera).
	await openSection(page, 'Which photos');
	await panel(page).getByRole('button', { name: 'Camera' }).click();
	const [make, model] = kept.camera.split('|');
	await page
		.getByRole('listbox', { name: 'Camera' })
		.getByRole('option', { name: new RegExp(model) })
		.click();
	await expect(page).toHaveURL(new RegExp(`camera=${encodeURIComponent(make)}`));
	await expect(page.locator(`[data-asset="${kept.id}"]`)).toBeInViewport();
});

test('a photo the filter leaves out: the gallery stands at the one taken closest', async ({
	page
}) => {
	await scrollToJuly(page);
	const before = await photoOnScreen(page);
	const looked = photos.find((p) => p.id === before.id)!;
	const kept = photos.filter((p) => p.people !== looked.people);
	const closest = kept.reduce((a, b) =>
		Math.abs(Date.parse(a.local_taken_at) - Date.parse(looked.local_taken_at)) <=
		Math.abs(Date.parse(b.local_taken_at) - Date.parse(looked.local_taken_at))
			? a
			: b
	);

	await presence(page, 'People', looked.people ? 'without' : 'only').click();
	await expect(page.locator(`[data-asset="${closest.id}"]`)).toBeInViewport();
	expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
});
