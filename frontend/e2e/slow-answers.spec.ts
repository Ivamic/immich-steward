// SPDX-License-Identifier: AGPL-3.0-or-later
// Answers of the core that are late, wrong or missing: what the pages do with them. An answer to
// an older question is never shown nor worked on, and a page that got nothing says so.
import { expect, test, type Page, type Route } from '@playwright/test';
import { detail, fakeCore, library } from './fake-api.js';

const photos = library();
const [first, second, third] = photos.filter(
	(p) => p.type === 'IMAGE' && !p.spherical && !p.live && !p.stack
);

/** The cards of three photos in a row; the answer for a photo waits until it is let go. */
async function cards(page: Page, held: string[] = []) {
	const row = [first, second, third];
	const waiting = new Map<string, () => void>();
	const released = new Map(
		held.map((id) => [id, new Promise<void>((done) => waiting.set(id, done))])
	);
	const saved: string[] = [];
	await page.route(/\/api\/assets\/[0-9a-f-]{36}(\?|$)/, async (route) => {
		const id = new URL(route.request().url()).pathname.split('/').at(-1)!;
		const at = row.findIndex((p) => p.id === id);
		if (at < 0) return route.fallback();
		await released.get(id);
		await route
			.fulfill({
				json: {
					...detail(row[at], photos),
					previous_id: row[at - 1]?.id ?? null,
					next_id: row[at + 1]?.id ?? null
				}
			})
			.catch(() => {}); // the page gave the request up
	});
	await page.route(/\/api\/assets\/[0-9a-f-]{36}\/location/, (route) => {
		saved.push(new URL(route.request().url()).pathname.split('/').at(-2)!);
		return route.fulfill({ json: detail(first, photos) });
	});
	await page.route(/\/api\/assets\/[0-9a-f-]{36}\/suggestions/, (route) =>
		route.fulfill({ json: [] })
	);
	return { release: (id: string) => waiting.get(id)!(), saved };
}

const nameOf = (id: string) => `${id.slice(-4)}.jpg`;

test('a location is never saved to the photo shown before', async ({ page }) => {
	await fakeCore(page, photos);
	const { release, saved } = await cards(page, [second.id]);
	await page.goto(`/photo/${first.id}`);
	const title = page.locator('.toolbar .title strong');
	await expect(title).toHaveText(nameOf(first.id));

	await page.getByRole('button', { name: 'Next' }).click();
	await expect(page).toHaveURL(new RegExp(second.id));
	const coordinates = page.getByRole('textbox', { name: 'Coordinates' });
	await coordinates.fill('48.2082, 16.3738');
	await coordinates.blur();
	const save = page.getByRole('button', { name: /^Save/ });
	await expect(save).toBeDisabled();
	await page.keyboard.press('Enter');
	await expect(page.getByText(/16\.3738.*Undo|Cancel/)).toHaveCount(0);

	release(second.id);
	await expect(title).toHaveText(nameOf(second.id));
	await expect(save).toBeEnabled();
	await save.click();
	await expect.poll(() => saved, { timeout: 10_000 }).toEqual([second.id]);
});

test('a late answer for a photo left does not replace the one shown', async ({ page }) => {
	await fakeCore(page, photos);
	const { release } = await cards(page, [second.id]);
	await page.goto(`/photo/${first.id}`);
	const title = page.locator('.toolbar .title strong');
	await expect(title).toHaveText(nameOf(first.id));
	await page.getByRole('button', { name: 'Next' }).click();
	await expect(page).toHaveURL(new RegExp(second.id));
	await page.goBack();
	await expect(page).toHaveURL(new RegExp(first.id));
	release(second.id);
	await page.waitForTimeout(300);
	await expect(title).toHaveText(nameOf(first.id));
});

test('a photo that could not be read is asked for again by its button', async ({ page }) => {
	await fakeCore(page, photos);
	await cards(page);
	let broken = true;
	await page.route(new RegExp(`/api/assets/${second.id}(\\?|$)`), (route) =>
		broken ? route.abort() : route.fallback()
	);
	await page.goto(`/photo/${first.id}`);
	const title = page.locator('.toolbar .title strong');
	await expect(title).toHaveText(nameOf(first.id));
	await page.getByRole('button', { name: 'Next' }).click();
	await expect(page.getByRole('alert')).toContainText('does not respond');
	// Nothing of the photo before stays beside the picture of this one.
	await expect(title).toHaveCount(0);
	broken = false;
	await page.getByRole('button', { name: 'Try again' }).click();
	await expect(title).toHaveText(nameOf(second.id));
	await expect(page.getByRole('alert')).toHaveCount(0);
});

const MONTHS = /\/api\/assets\/months/;

test('the gallery shows the photos of the filter chosen last', async ({ page }) => {
	await fakeCore(page, photos);
	let late: (() => void) | undefined;
	const wait = new Promise<void>((done) => (late = done));
	const gaveUp: string[] = [];
	page.on('requestfailed', (request) => {
		if (MONTHS.test(request.url())) gaveUp.push(request.url());
	});
	await page.route(MONTHS, async (route) => {
		if (!route.request().url().includes('type=video')) return route.fallback();
		await wait;
		await route.fulfill({ json: [{ month: '2024-06', count: 1, days: [1] }] }).catch(() => {});
	});
	await page.goto('/?type=video');
	await expect(page.locator('main .loading')).toBeVisible();
	await page.evaluate(() => {
		const link = document.createElement('a');
		link.href = '/?type=image';
		document.body.append(link);
		link.click();
	});
	await expect(page.locator('section[data-month]')).toHaveCount(3);
	// The question nobody waits for any more does not hold a connection to the core.
	expect(gaveUp).toHaveLength(1);
	late!();
	await page.waitForTimeout(300);
	await expect(page.locator('section[data-month]')).toHaveCount(3);
});

test('no answer: the gallery says so and asks again by its button', async ({ page }) => {
	await page.clock.install();
	await fakeCore(page, photos);
	const held: Route[] = [];
	let answers = false;
	await page.route(MONTHS, (route) => {
		if (answers) return route.fallback();
		held.push(route);
	});
	await page.goto('/');
	await expect.poll(() => held.length).toBe(1);
	await page.clock.fastForward(61_000);
	await expect(page.getByRole('alert')).toContainText('too long');
	answers = true;
	await page.getByRole('button', { name: 'Try again' }).click();
	await expect(page.locator('section[data-month]')).toHaveCount(3);
});

test('an answer that is not of the core is an error, not an empty gallery', async ({ page }) => {
	await fakeCore(page, photos);
	await page.route(MONTHS, (route) =>
		route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>Proxy</title>' })
	);
	await page.goto('/');
	await expect(page.getByRole('alert')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
});

test('a core that is starting is not a sign-out', async ({ page }) => {
	await fakeCore(page, photos);
	let up = false;
	await page.route('**/api/auth/me', (route) =>
		up ? route.fallback() : route.fulfill({ status: 502, body: 'Bad gateway' })
	);
	await page.goto('/?type=image');
	await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
	await expect(page).toHaveURL(/\/\?type=image$/);
	// It comes back by itself too, on the page that was asked for.
	up = true;
	await expect(page.locator('section[data-month]').first()).toBeVisible({ timeout: 10_000 });
	await expect(page).toHaveURL(/type=image/);
});

test('a session that is over leads to the sign-in', async ({ page }) => {
	await fakeCore(page, photos);
	await page.route('**/api/auth/me', (route) =>
		route.fulfill({ status: 401, json: { code: 'not_authenticated', params: {} } })
	);
	await page.goto('/map');
	await expect(page).toHaveURL(/\/login\?next=%2Fmap$/);
});

/** Whether the tab is still the document marked; one being loaded anew cannot be asked yet. */
const isOld = (page: Page) => page.evaluate(() => 'oldTab' in window).catch(() => true);

/** The code of the pages not opened yet is gone, as after an update of the server. */
async function updated(page: Page, version: string | null) {
	const gone = { now: true };
	await page.route('**/_app/immutable/**', (route) =>
		gone.now && route.request().resourceType() !== 'stylesheet'
			? route.fulfill({ status: 404, body: '' })
			: route.fallback()
	);
	if (version)
		await page.route('**/_app/version.json', (route) => route.fulfill({ json: { version } }));
	return gone;
}

test('an old tab after an update opens the page of the new version', async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('section[data-month]').first()).toBeVisible();
	const gone = await updated(page, 'newer');
	// The document of the new version comes with the code of it.
	await page.route('**/albums', (route) => {
		gone.now = false;
		return route.fallback();
	});
	await page.evaluate(() => Object.assign(window, { oldTab: true }));
	await page.locator('header').getByRole('link', { name: 'Albums' }).click();
	await expect(page).toHaveURL(/\/albums$/);
	await expect.poll(() => isOld(page)).toBe(false);
	await expect(page.getByText('Internal Error')).toHaveCount(0);
});

test('a page whose code cannot be read offers to load it again', async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('section[data-month]').first()).toBeVisible();
	const gone = await updated(page, null);
	await page.locator('header').getByRole('link', { name: 'Albums' }).click();
	const again = page.getByRole('button', { name: 'Load the page again' });
	await expect(again).toBeVisible();
	await expect(page.getByText('Internal Error')).toHaveCount(0);
	gone.now = false;
	await again.click();
	await expect(again).toHaveCount(0);
	await expect(page).toHaveURL(/\/albums$/);
});

test('an old tab that knows of the update loads the next page anew', async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('section[data-month]').first()).toBeVisible();
	await page.route('**/_app/version.json', (route) =>
		route.fulfill({ json: { version: 'newer' } })
	);
	const checked = page.waitForResponse('**/_app/version.json');
	await page.evaluate(() => {
		Object.assign(window, { oldTab: true });
		window.dispatchEvent(new Event('focus'));
	});
	await checked;
	await page.locator('header').getByRole('link', { name: 'Albums' }).click();
	await expect(page).toHaveURL(/\/albums$/);
	await expect.poll(() => isOld(page)).toBe(false);
});
