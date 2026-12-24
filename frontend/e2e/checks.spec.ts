// SPDX-License-Identifier: AGPL-3.0-or-later
// Places to check (D-361): a camera that seems to have jumped between two places.
import { expect, test, type Page } from '@playwright/test';
import { day } from './day-data.js';
import { fakeCore, type FakeCase } from './fake-api.js';

const HERE = { latitude: 38.7223, longitude: -9.1393, city: 'Lisbon', country: 'Portugal' };
const FAR = { latitude: 43.2965, longitude: 5.3698, city: 'Marseille', country: 'France' };
const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;

/** A case with its photos at the places told by `pattern`, a minute apart. */
function made(first: number, pattern: string, change: object = {}): FakeCase {
	const photos = [...pattern].map((letter, i) => ({
		side: letter === 'A' ? 0 : 1,
		latitude: letter === 'A' ? HERE.latitude : FAR.latitude,
		longitude: letter === 'A' ? HERE.longitude : FAR.longitude,
		item: {
			id: id(first + i),
			local_taken_at: `2024-05-14T10:${String(i).padStart(2, '0')}:00`,
			type: 'IMAGE',
			file_name: `${first + i}.jpg`,
			has_location: true,
			width: 4000,
			height: 3000,
			version: null
		}
	}));
	const count = (side: number) => photos.filter((p) => p.side === side).length;
	return {
		id: photos.find((p) => p.side === 1)!.item.id,
		camera: 'Canon EOS 600D',
		first_at: photos[0].item.local_taken_at,
		last_at: photos.at(-1)!.item.local_taken_at,
		lasted_s: 60 * (pattern.length - 2),
		switches: [...pattern].filter((letter, i) => i && letter !== pattern[i - 1]).length,
		distance_m: 1_310_000,
		fast: true,
		ok: false,
		sides: [
			{ ...HERE, state: null, photos: count(0) },
			{ ...FAR, state: null, photos: count(1) }
		],
		photos,
		...change
	};
}

/** A map without anything on it: no tiles are asked for. */
async function plainMap(page: Page) {
	await page.route('**/api/config/map', (route) =>
		route.fulfill({
			json: { style_url: '/plain-style.json', style_url_dark: null, sources: [], auto: null }
		})
	);
	await page.route('**/plain-style.json', (route) =>
		route.fulfill({
			json: {
				version: 8,
				sources: {},
				layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e8eef2' } }]
			}
		})
	);
}

async function open(page: Page, cases: FakeCase[], more: object = {}) {
	const checks = { cases, sent: [] as { path: string; body: object }[] };
	await fakeCore(page, undefined, { checks, ...more });
	await plainMap(page);
	return checks;
}

const three = () => [
	made(100, 'AABABBAABAABAB'),
	made(200, 'AAAABBAAA'),
	made(300, 'AAAABAAAAB', { fast: false, distance_m: 550, camera: 'Pixel 8' })
];

/** Both places are on the part of the map that shows. */
async function placesInView(page: Page) {
	const map = page.locator('.case-view .map').first();
	for (const n of [0, 1])
		await expect
			.poll(async () => {
				const [frame, mark] = [
					await map.boundingBox(),
					await page.locator('.st-marker').nth(n).boundingBox()
				];
				return (
					frame !== null &&
					mark !== null &&
					mark.x >= frame.x &&
					mark.x + mark.width <= frame.x + frame.width &&
					mark.y >= frame.y &&
					mark.y + mark.height <= frame.y + frame.height
				);
			})
			.toBe(true);
}

test('the cases, and the first of them beside the list', async ({ page }) => {
	await open(page, three());
	await page.goto('/');
	await page.getByRole('link', { name: 'Checks' }).click();
	await expect(page).toHaveTitle(/^Checks · /);
	await expect(page.getByRole('heading', { name: 'Too fast' })).toBeVisible();
	await expect(page.getByRole('heading', { name: 'Maybe just a walk' })).toBeVisible();
	await expect(page.locator('.case')).toHaveCount(3);
	await expect(page.locator('.case').first()).toContainText('1310 km');
	await expect(page.locator('.case-view h2')).toContainText('May 14, 2024 · Canon EOS 600D');
	await expect(page.locator('.case-view')).toContainText('Lisbon, Portugal');
	await expect(page.locator('.case-view .st-tile')).toHaveCount(14);
	// Both places on the map, by their letters.
	await expect(page.locator('.st-marker')).toHaveText(['A', 'B']);
	await placesInView(page);

	await page.locator('.case').nth(1).click();
	await expect(page.locator('.case-view .st-tile')).toHaveCount(9);
	expect(new URL(page.url()).searchParams.get('case')).toBe(id(204));
});

test('photos put at the other place, and back', async ({ page }) => {
	const checks = await open(page, three());
	const undone: object[] = [];
	await page.route('**/api/selection/location/undo', (route) => {
		undone.push(route.request().postDataJSON());
		return route.fulfill({ json: { undone: 2, changed: 0, failed: 0 } });
	});
	await page.goto(`/checks?case=${id(204)}`);
	await page.getByRole('button', { name: 'Choose all B' }).click();
	const bar = page.getByRole('toolbar');
	await expect(bar).toContainText('2 chosen');
	// They are at B already.
	await expect(bar.getByRole('button', { name: 'Set place B' })).toHaveCount(0);
	await bar.getByRole('button', { name: 'Set place A' }).click();
	expect(checks.sent).toEqual([
		{
			path: '/api/checks/places/move',
			body: { ids: [id(204), id(205)], to: [0, 1, 2, 3, 6, 7, 8].map((n) => id(200 + n)) }
		}
	]);
	// Set right: out of the list, and another one is shown.
	await expect(page.locator('.case')).toHaveCount(2);
	await expect(page.locator('.case-view .st-tile')).toHaveCount(14);
	await expect(page.getByText('Set to place A, photos: 2.')).toBeVisible();
	await page.getByRole('button', { name: 'Undo' }).click();
	await expect(page.getByText('Put back, photos: 2.')).toBeVisible();
	expect(undone).toEqual([{ batch_id: 'batch-1' }]);
});

test('all is right: apart, and back to check', async ({ page }) => {
	const checks = await open(page, three());
	await page.goto('/checks');
	await page.getByRole('button', { name: 'All is right' }).click();
	await expect(page.locator('.case')).toHaveCount(2);
	expect(checks.sent[0].body).toMatchObject({ ok: true });
	expect((checks.sent[0].body as { ids: string[] }).ids).toHaveLength(14);

	await page.getByRole('radio', { name: 'All is right 1' }).click();
	await expect(page.locator('.case')).toHaveCount(1);
	await page.getByRole('button', { name: 'Check again' }).click();
	await expect(page.getByText('Nothing marked as right yet')).toBeVisible();
	await page.getByRole('radio', { name: 'To check 3' }).click();
	await expect(page.locator('.case')).toHaveCount(3);
});

test('how many jumps are asked about', async ({ page }) => {
	await open(page, three());
	await page.goto('/checks');
	const value = page.locator('output');
	await expect(value).toHaveText('3');
	const saved = page.waitForRequest((r) => r.method() === 'PUT' && r.url().endsWith('/settings'));
	await page.getByRole('button', { name: 'Fewer' }).click();
	expect((await saved).postDataJSON()).toEqual({ check_repeats: 2 });
	await expect(value).toHaveText('2');
	await expect(page.getByRole('button', { name: 'Fewer' })).toBeDisabled();
	await expect(page.getByText('ordinary trips there and back')).toBeVisible();
});

test('the chosen photos are checked on the Day, those of the camera too', async ({ page }) => {
	const located = day.photos.filter((p) => p.latitude !== null);
	const [one, other] = located;
	const of = made(100, 'ABA');
	of.photos[0].item.id = one.asset_id;
	of.photos[1].item.id = other.asset_id;
	await open(page, [of], { days: { latest: day.day, by: { [day.day]: day } } });
	await page.goto('/checks');
	const tiles = page.locator('.case-view .st-tile-cell');
	await tiles.nth(0).hover();
	await tiles.nth(0).getByRole('button').click();
	await tiles.nth(1).getByRole('button').click();
	await page.getByRole('button', { name: 'Open on the Day' }).click();
	await expect(page).toHaveURL(/\/day\/2024-05-14$/);
	await expect(page.locator('.st-tile-check[aria-pressed="true"]')).toHaveCount(2);
	// Only once: the day opened again has none checked.
	await page.reload();
	await expect(page.locator('.st-tile').first()).toBeVisible();
	await expect(page.locator('.st-tile-check[aria-pressed="true"]')).toHaveCount(0);
});

test('a photo opened from a case leads back to it', async ({ page }) => {
	await open(page, three());
	await page.goto(`/checks?case=${id(204)}`);
	await expect(page.locator('.case-view .st-tile').first()).toHaveAttribute(
		'href',
		`/photo/${id(200)}?from=checks%3A${id(204)}`
	);
});

test('on a phone the list first, then the case', async ({ page }) => {
	await page.setViewportSize({ width: 390, height: 844 });
	await open(page, three());
	await page.goto('/checks');
	await expect(page.locator('.case')).toHaveCount(3);
	await expect(page.locator('.case-view')).toHaveCount(0);
	await page.locator('.case').first().click();
	await expect(page.locator('.case-view .st-tile')).toHaveCount(14);
	await expect(page.locator('.case')).toHaveCount(0);
	await placesInView(page);
	const wide = await page.evaluate(() => document.documentElement.scrollWidth);
	expect(wide).toBeLessThanOrEqual(390);
	await page.goBack();
	await expect(page.locator('.case')).toHaveCount(3);
});

test('nothing to check', async ({ page }) => {
	await open(page, []);
	await page.goto('/checks');
	await expect(page.getByText('Nothing to check')).toBeVisible();
});
