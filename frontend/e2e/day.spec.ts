// SPDX-License-Identifier: AGPL-3.0-or-later
// The Day on the map (D-319): the photos of every camera of a day on one time, a time scale with
// a lane per camera, and a photo without a location set on the way of the day by hand.
import { expect, test } from '@playwright/test';
import { day } from './day-data.js';
import { fakeCore, library } from './fake-api.js';

test('a photo of the day is set on the way of the day', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day } }
	});

	// From the menu: the latest day with a photo without a location.
	await page.goto('/day');
	await expect(page).toHaveURL(/\/day\/2024-05-14$/);
	await expect(page.getByRole('heading', { level: 1 })).toContainText('2024');
	const toPlace = page.getByRole('tab', { name: /To place/ });
	await expect(toPlace).toHaveText('To place2');
	await expect(page.getByRole('img', { name: 'Time scale of the day' })).toBeVisible();
	await expect(page.locator('.timeline .badge')).toHaveText(['−1 h 7 min']);

	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	await expect(chosen).toContainText('On the way between PHONE_1.HEIC and PHONE_2.HEIC');
	await expect(chosen).toContainText('≈ 10:00 on the time of the day');

	await chosen.getByRole('button', { name: 'Set here' }).click();
	// Shown at once as set; the next photo to place is chosen.
	await expect(toPlace).toHaveText('To place1');
	await expect(page.getByRole('region', { name: 'IMG_0051.JPG' })).toBeVisible();
	// On the scale, a stroke with a location now: three of four.
	await expect(page.locator('.timeline .mark:not(.mark--hollow)')).toHaveCount(3);
	await expect(page.locator('.timeline .placed')).toHaveCount(1);
	// Every photo of the day, each with where its location comes from.
	await page.getByRole('tab', { name: /All/ }).click();
	await expect(page.getByRole('img', { name: 'Placed just now' })).toHaveCount(1);
	await expect(page.getByRole('img', { name: 'Location from the camera' })).toHaveCount(2);
	// Under the list, out of its scroll: why those take no check.
	const cameraNote = page.locator('.list-notes').getByText(/location from the camera/);
	await expect(cameraNote).toBeVisible();
	await toPlace.click();
	await expect(cameraNote).toHaveCount(0);
	await page.getByRole('tab', { name: /All/ }).click();

	// The day before with photos without a location: Shift + ←.
	await page.locator('body').click({ position: { x: 5, y: 5 } });
	await page.keyboard.press('Shift+ArrowLeft');
	await expect(page).toHaveURL(/\/day\/2024-05-10$/);
});

test('a shift of a clock is tried on the day, then taken into account', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const set: object[] = [];
	const tried: string[][] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, set, tried }
	});
	await page.goto('/day/2024-05-14');

	await page.getByRole('button', { name: 'Clock of Canon EOS 600D' }).click();
	const clock = page.getByRole('region', { name: 'Clock of Canon EOS 600D' });
	await expect(clock.getByRole('textbox', { name: 'Shift' })).toHaveValue('-1:07');

	// Tried, the buttons stay where they were: clicked again and again without aiming anew.
	const plus = clock.getByRole('button', { name: '+1 min' });
	const before = await plus.boundingBox();
	await plus.click();
	await expect(clock.getByRole('textbox', { name: 'Shift' })).toHaveValue('-1:06');
	await expect(clock.getByText('nothing is saved')).toBeVisible();
	expect(await plus.boundingBox()).toEqual(before);
	await expect.poll(() => tried.at(-1)).toEqual(['u-account|-3960|Canon\u001fCanon EOS 600D']);

	// Leaving asks what to do with it.
	await page.getByRole('button', { name: /The day before with photos \(/ }).click();
	const leave = page.getByRole('dialog');
	await expect(leave).toContainText('The shift of Canon EOS 600D is not taken into account');
	await leave.getByRole('button', { name: 'Stay' }).click();
	await expect(page).toHaveURL(/2024-05-14$/);

	await clock.getByRole('textbox', { name: 'Shift' }).fill('+0:30');
	await clock.getByRole('textbox', { name: 'Shift' }).press('Enter');
	await clock.getByRole('button', { name: 'Take into account' }).click();
	await expect
		.poll(() => set)
		.toEqual([
			{
				camera: 'Canon\u001fCanon EOS 600D',
				owner_id: 'u-account',
				valid_from: '2024-05-13T23:30:00',
				valid_to: '2024-05-14T23:30:00',
				shift_s: 1800,
				source: 'manual'
			}
		]);
	await expect(clock.getByText('nothing is saved')).toBeHidden();
});

test('a shift of a clock is set from a photo on', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const set: object[] = [];
	const triedFrom: string[] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, set, triedFrom }
	});
	await page.goto('/day/2024-05-14');

	await page
		.getByTitle(/^IMG_0051\.JPG/)
		.first()
		.click();
	const chosen = page.getByRole('region', { name: 'IMG_0051.JPG' });
	await chosen.getByRole('button', { name: 'New shift from this photo' }).click();
	const clock = page.getByRole('region', { name: 'Clock of Canon EOS 600D' });
	await expect(clock).toContainText('From IMG_0051.JPG, 11:30:00 on');
	await expect(clock.getByRole('textbox', { name: 'Shift' })).toHaveValue('-1:07');

	await clock.getByRole('button', { name: '+1 h' }).click();
	await expect.poll(() => triedFrom.at(-1)).toBe('2024-05-14T11:30:00');
	await clock.getByRole('button', { name: 'Take into account' }).click();
	await expect
		.poll(() => set)
		.toEqual([
			{
				camera: 'Canon\u001fCanon EOS 600D',
				owner_id: 'u-account',
				valid_from: '2024-05-14T11:30:00',
				valid_to: '2024-05-15T00:07:00',
				shift_s: -420,
				source: 'manual'
			}
		]);
});

test('the clock of a photo opens by its time, and its real time typed gives the shift', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const tried: string[][] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, tried }
	});
	await page.goto('/day/2024-05-14');
	await page
		.getByTitle(/^IMG_0051\.JPG/)
		.first()
		.click();
	const chosen = page.getByRole('region', { name: 'IMG_0051.JPG' });
	await chosen.getByRole('button', { name: 'Clock', exact: true }).click();
	const clock = page.getByRole('region', { name: 'Clock of Canon EOS 600D' });
	// 11:30 by its clock, 67 minutes fast: taken at 10:23.
	const taken = clock.getByLabel('IMG_0051.JPG taken at');
	await expect(taken).toHaveValue('10:23:00');
	await taken.fill('10:30:00');
	await taken.dispatchEvent('change');
	await expect(clock.getByRole('textbox', { name: 'Shift' })).toHaveValue('-1:00');
	await expect.poll(() => tried.at(-1)).toEqual(['u-account|-3600|Canon\u001fCanon EOS 600D']);
	// The other way: the shift moved, the time follows.
	await clock.getByRole('button', { name: '+10 min' }).click();
	await expect(taken).toHaveValue('10:40:00');

	// The lane of the Canon dragged to the right: later, by whole minutes.
	const lane = page.locator('.timeline rect.grab');
	const box = (await lane.boundingBox())!;
	await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
	await page.mouse.down();
	await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 2, { steps: 5 });
	await expect(page.locator('.timeline .drag-text')).toHaveText(/^\+\d+:\d\d$/);
	await page.mouse.up();
	await expect
		.poll(() => {
			const shift = Number(tried.at(-1)?.[0].split('|')[1]);
			return shift > -3000 && shift % 60 === 0;
		})
		.toBe(true);
});

test('the time of a camera is written to Immich after a preview, and undone', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const timeWrites = { writes: [] as object[], undos: [] as object[] };
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, timeWrites }
	});
	await page.goto('/day/2024-05-14');

	await page.getByRole('button', { name: 'Clock of Canon EOS 600D' }).click();
	const clock = page.getByRole('region', { name: 'Clock of Canon EOS 600D' });
	// Folded: opened when wanted.
	const write = clock.getByRole('group', { name: 'Time in Immich' });
	await write.getByText('Time in Immich').click();
	await write.getByRole('button', { name: 'Write the time to Immich…' }).click();
	await expect(write).toContainText('2 photos will show the time with the shift in Immich');
	await expect(write).toContainText('IMG_0051.JPG');
	await expect(write).toContainText('videos: 1');
	expect(timeWrites.writes).toEqual([]);

	await write.getByRole('button', { name: 'Write 2' }).click();
	await expect.poll(() => timeWrites.writes.length).toBe(1);
	expect(timeWrites.writes[0]).toMatchObject({ camera: 'Canon\u001fCanon EOS 600D' });
	await expect(write).toContainText('Written: 2');

	await write.getByRole('button', { name: 'Undo the write (2)' }).click();
	await expect.poll(() => timeWrites.undos).toEqual([{ batch_id: 'b1' }]);
	await expect(write).toContainText('Undone: 2');
});

test("a partner's photo is marked in the list and says it is only to look at", async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const shared = {
		...day,
		photos: day.photos.map((p) => (p.file_name === 'IMG_0051.JPG' ? { ...p, partner: 'Anna' } : p))
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': shared } }
	});
	await page.goto('/day/2024-05-14');

	await expect(page.getByRole('img', { name: "Anna's photo: only to look at" })).toHaveCount(1);
	await page
		.getByTitle(/^IMG_0051\.JPG/)
		.first()
		.click();
	await expect(page.getByRole('region', { name: 'IMG_0051.JPG' })).toContainText(
		"Anna's photo: shared with you to look at"
	);
	await expect(page.locator('.list-notes')).toContainText("partners' photos cannot be changed");
});

test('the suggestions of the chosen photo: on the map, and a key puts the place there', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const candidate = (rank: number, lat: number, tier: string) => ({
		rank,
		latitude: lat,
		longitude: -9.14,
		score: 0.8,
		radius_m: null,
		kind: 'similar',
		tier,
		evidence: {
			neighbors: [{ asset_id: 'n1', file_name: 'IMG_9000.JPG', delta_s: 0, estimated: false }]
		}
	});
	const similar = {
		module: 'similar',
		key: 'similar',
		version: '1',
		color: '#1a7f37',
		shape: 'diamond',
		candidates: [candidate(1, 38.716, 'normal'), candidate(2, 38.9, 'weak')],
		track: [],
		cameras: [],
		note: null,
		status: 'ready',
		runnable: false,
		worker_available: false,
		error: null,
		error_code: null,
		finished_at: null,
		queue_position: null,
		paused: false,
		worker_loading: false,
		hidden: false
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, suggestions: { c1: [similar] } }
	});
	await page.goto('/day/2024-05-14');

	const tile = page.getByTitle(/^IMG_0050\.JPG/).first();
	await tile.click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	const list = chosen.getByRole('region', { name: 'Suggestions' });
	// The strong one only: the weak is left out.
	await expect(list.getByRole('listitem')).toHaveCount(1);
	await expect(list).toContainText('IMG_9000.JPG');
	await expect(list).toContainText('from the way');

	await page.keyboard.press('1');
	await expect(chosen.getByRole('button', { name: 'Confirm' })).toBeVisible();

	// The chosen photo clicked again: let go.
	await tile.click();
	await expect(chosen).toHaveCount(0);
});

test('the photos to place one after another by keys, and checked to go together', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day } }
	});
	await page.goto('/day/2024-05-14');
	const toPlace = page.getByRole('tab', { name: /To place/ });
	await expect(toPlace).toHaveText('To place2');
	await expect(page.getByText(/^Keys: N and Shift\+N/)).toBeVisible();

	// Checked with Ctrl, a range with Shift: the photos of the account's own only, not those
	// the camera placed (the phone's, in between). Esc lets them go.
	const check = page.getByRole('button', { name: 'Check, to drag onto the map with the others' });
	await page
		.getByTitle(/^IMG_0050\.JPG/)
		.first()
		.click({ modifiers: ['ControlOrMeta'] });
	await page
		.getByTitle(/^IMG_0051\.JPG/)
		.first()
		.click({ modifiers: ['Shift'] });
	await expect(page.locator('.st-tile-check[aria-pressed="true"]')).toHaveCount(2);
	await expect(check).toHaveCount(2);
	await expect(page.getByRole('region', { name: 'IMG_0050.JPG' })).toHaveCount(0);
	await page.keyboard.press('Escape');
	await expect(page.locator('.st-tile-check[aria-pressed="true"]')).toHaveCount(0);

	// N, N, Shift + N: the photos to place by time.
	const first = page.getByRole('region', { name: 'IMG_0050.JPG' });
	const second = page.getByRole('region', { name: 'IMG_0051.JPG' });
	await page.keyboard.press('n');
	await expect(first).toBeVisible();
	await page.keyboard.press('n');
	await expect(second).toBeVisible();
	await page.keyboard.press('Shift+N');
	await expect(first).toBeVisible();

	// Enter: set on the way, the next chosen; S: the same place, not confirmed yet.
	await page.keyboard.press('Enter');
	await expect(toPlace).toHaveText('To place1');
	await expect(second.getByRole('button', { name: 'Same place' })).toHaveAttribute(
		'title',
		/IMG_0050\.JPG/
	);
	await page.keyboard.press('s');
	await expect(page.getByText('Not confirmed: 1')).toBeVisible();
	await expect(second).toContainText('Put on the map, not confirmed yet.');
	// Ctrl + Enter: every place not confirmed yet.
	await page.keyboard.press('ControlOrMeta+Enter');
	await expect(page.getByText('Not confirmed: 1')).toHaveCount(0);
	await expect(toPlace).toHaveText('To place0');
	await page.keyboard.press('Escape');
	await expect(second).toHaveCount(0);
});

test('a photo set on the way is set again once the clocks changed, when asked', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const [p1, c1, ...rest] = day.photos;
	const shown = {
		...day,
		// Set on the way at 38.70 before the clock of the Canon was set: at 38.715 now.
		photos: [
			p1,
			{
				...c1,
				latitude: 38.7,
				longitude: -9.14,
				place: 'steward',
				place_source: 'day_way',
				item: { ...c1.item, has_location: true }
			},
			...rest
		],
		suggestions: [],
		moved: [{ asset_id: 'c1', latitude: 38.715, longitude: -9.14, radius_m: 400, distance_m: 1668 }]
	};
	const located: object[] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': shown }, located }
	});
	await page.goto('/day/2024-05-14');

	const notice = page.getByText('Set on the way and off it now, the clocks changed: 1');
	await expect(notice).toBeVisible();
	await page.getByRole('button', { name: 'Review…' }).click();
	const dialog = page.getByRole('dialog', { name: 'Set again on the way: 1' });
	await expect(dialog).toContainText('IMG_0050.JPG');
	await expect(dialog).toContainText('1.7 km away');
	await dialog.getByRole('button', { name: 'Set again: 1' }).click();
	await expect(dialog).toHaveCount(0);
	await expect(notice).toHaveCount(0);
	// Written as set on the way, once the few seconds to cancel are over.
	await expect
		.poll(() => located, { timeout: 15_000 })
		.toEqual([{ id: 'c1', latitude: 38.715, longitude: -9.14, via: 'day_way' }]);
});

test('every photo is listed first, the chosen one stays in view', async ({ page }) => {
	await page.setViewportSize({ width: 1366, height: 768 });
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day } }
	});
	await page.goto('/day/2024-05-14');

	const tabs = page.getByRole('tablist', { name: 'Photos of the day' });
	await expect(tabs.getByRole('tab')).toHaveText(['All4', 'To place2', 'On the map2']);
	await expect(tabs.getByRole('tab', { name: /All/ })).toHaveAttribute('aria-selected', 'true');

	await page
		.getByTitle(/^PHONE_1\.HEIC/)
		.first()
		.click();
	const chosen = page.getByRole('region', { name: 'PHONE_1.HEIC' });
	await expect(chosen).toContainText('Drag the pin, or drag a photo from the list onto the map.');
	// Nothing to confirm until it is put elsewhere.
	await expect(chosen.getByRole('button', { name: 'Confirm' })).toHaveCount(0);
	// Chosen on the scale while the tab open has it not: every photo shown, it among them.
	await tabs.getByRole('tab', { name: /To place/ }).click();
	await page.locator('.timeline .stroke').first().click();
	await expect(tabs.getByRole('tab', { name: /All/ })).toHaveAttribute('aria-selected', 'true');
	await expect(page.locator('.list .st-tile-cell.chosen')).toBeInViewport();
	await expect(page.getByRole('region', { name: 'PHONE_1.HEIC' }).locator('img')).toHaveCount(1);
	// The cameras on the scale: with a location, of all.
	await expect(page.locator('.timeline .count')).toHaveText(['2/2', '0/2']);

	// The page fits the window: the scale is seen without scrolling.
	await expect(page.getByRole('img', { name: 'Time scale of the day' })).toBeInViewport();
	expect(await page.evaluate(() => document.scrollingElement!.scrollHeight)).toBeLessThanOrEqual(
		768
	);
});

test('the Day opens from a day of the gallery and from the card', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const photos = library();
	await fakeCore(page, photos);
	await page.goto('/');

	const open = page.getByRole('link', { name: /on the map: every camera on one time/ }).first();
	await expect(open).toHaveAttribute('href', /\/day\/\d{4}-\d{2}-\d{2}$/);
	// The check that chooses the day is still there, apart from it.
	await expect(page.getByRole('button', { name: /^Choose the photos of / }).first()).toBeAttached();

	await page.goto(`/photo/${photos[0].id}`);
	await expect(page.getByRole('link', { name: /The Day on the map/ })).toHaveAttribute(
		'href',
		`/day/${photos[0].local_taken_at.slice(0, 10)}`
	);
});

test('a camera is hidden on the day, and stays so on the next', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const hidden: string[][] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day, '2024-05-10': day }, hidden }
	});
	await page.goto('/day/2024-05-14');

	await page.getByRole('button', { name: 'Hide Canon EOS 600D' }).click();
	await expect(page).toHaveURL(/\/day\/2024-05-14\?hide=u-account%7CCanon/);
	await expect.poll(() => hidden.at(-1)).toEqual(['u-account|Canon\u001fCanon EOS 600D']);

	await page.getByRole('button', { name: 'The day before with photos (←)' }).click();
	await expect(page).toHaveURL(/\/day\/2024-05-10\?hide=/);
	await expect.poll(() => hidden.at(-1)).toEqual(['u-account|Canon\u001fCanon EOS 600D']);

	// Every camera hidden: the scale stays, to show one again.
	await page.getByRole('button', { name: 'Hide Apple iPhone 15 Pro' }).click();
	await expect.poll(() => hidden.at(-1)).toHaveLength(2);
	await expect(
		page.getByText('Every camera is hidden: show one again on the time scale.')
	).toBeVisible();
	await page.getByRole('button', { name: 'Show Canon EOS 600D' }).click();
	await expect.poll(() => hidden.at(-1)).toEqual(['u-account|Apple\u001fiPhone 15 Pro']);
});

test('only one camera is shown, then all again; the cameras in the order chosen', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const hidden: string[][] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, hidden }
	});
	await page.goto('/day/2024-05-14');

	await page.getByRole('button', { name: 'Only Canon EOS 600D' }).click();
	await expect.poll(() => hidden.at(-1)).toEqual(['u-account|Apple\u001fiPhone 15 Pro']);
	// A camera left out goes below those shown.
	await expect(page.locator('.timeline .labels .name')).toHaveText([
		'Canon EOS 600D',
		'Apple iPhone 15 Pro'
	]);
	await page.getByRole('button', { name: 'Show all' }).click();
	await expect.poll(() => hidden.at(-1)).toEqual([]);

	const names = page.locator('.timeline .labels .name');
	await expect(names).toHaveText(['Apple iPhone 15 Pro', 'Canon EOS 600D']);
	await page.getByRole('combobox', { name: 'Order of the cameras' }).selectOption('first');
	// The phone took the first photo of the day, the camera then: still so; by name the same.
	await expect(names).toHaveText(['Apple iPhone 15 Pro', 'Canon EOS 600D']);
});

test('the date of a photo is marked rough in the card', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const photos = library();
	await fakeCore(page, photos);
	await page.goto(`/photo/${photos[0].id}`);

	await page.getByRole('button', { name: 'Mark the date' }).click();
	const dialog = page.getByRole('dialog', { name: 'Date of the photo' });
	// The date is always there, with where it comes from.
	await expect(dialog.getByText(/by the clock of|as recorded/)).toBeVisible();
	await expect(dialog.getByRole('radio', { name: 'Exact' })).toHaveAttribute(
		'aria-checked',
		'true'
	);
	await dialog.getByRole('radio', { name: 'To the month' }).click();
	await dialog.getByRole('button', { name: 'Save' }).click();

	await expect(dialog).toBeHidden();
	await expect(page.locator('.toolbar .title')).toContainText('date to the month');
	await expect(page.getByRole('button', { name: 'Mark the date' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
});

test('the date of a photo is set right in the card, to the hour', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const photos = library();
	await fakeCore(page, photos);
	let sent: unknown = null;
	page.on('request', (r) => {
		if (r.method() === 'PUT' && r.url().includes('/date-mark')) sent = r.postDataJSON();
	});
	await page.goto(`/photo/${photos[0].id}`);

	await page.getByRole('button', { name: 'Mark the date' }).click();
	const dialog = page.getByRole('dialog', { name: 'Date of the photo' });
	await dialog.getByRole('radio', { name: 'To the hour' }).click();
	// The pencil beside the date sets it right in place.
	await dialog.getByRole('button', { name: 'Set the date' }).click();
	await dialog.getByRole('textbox', { name: 'Set the date' }).fill('2023-03-20T09:45');
	await expect(dialog).toContainText('set right · was');
	await dialog.getByRole('button', { name: 'Save' }).click();

	await expect(dialog).toBeHidden();
	expect(sent).toEqual({ mark: 'hour', fixed_at: '2023-03-20T09:00:00' });
	await expect(page.locator('.toolbar .title')).toContainText('date to the hour');

	// Into Immich only by its button.
	const writing = page.waitForRequest(
		(r) => r.method() === 'POST' && r.url().endsWith('/date-fixed/write')
	);
	await page.getByRole('button', { name: 'Write the date to Immich' }).click();
	await writing;
});

test('the place of a photo is marked approximate in the card', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const photos = library();
	photos[0].location = { lat: 42.4, lon: 18.7 };
	await fakeCore(page, photos);
	await page.goto(`/photo/${photos[0].id}`);

	await page.getByRole('button', { name: 'Change', exact: true }).click();
	const dialog = page.getByRole('dialog', { name: 'Place precision' });
	await dialog.getByRole('radio', { name: 'To the city' }).click();
	await dialog.getByRole('button', { name: 'Save' }).click();

	await expect(dialog).toBeHidden();
	await expect(page.locator('dd', { hasText: 'To the city' })).toBeVisible();
});

test('a day is chosen in the calendar of the Day', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day, '2024-05-10': day } }
	});
	await page.goto('/day/2024-05-14');

	await page.getByRole('button', { name: /May 14, 2024/ }).click();
	const calendar = page.getByRole('dialog', { name: 'Go to a date' });
	await expect(calendar.getByRole('gridcell', { name: '14' })).toHaveAttribute(
		'aria-selected',
		'true'
	);
	// Only the days with photos are offered.
	await expect(calendar.getByRole('gridcell', { name: '12' })).toBeDisabled();
	await expect(calendar.getByRole('gridcell', { name: '10' })).toHaveAttribute(
		'title',
		'Photos: 4, without a location: 2'
	);

	await calendar.getByRole('gridcell', { name: '10' }).click();
	await expect(page).toHaveURL(/\/day\/2024-05-10$/);
	await expect(calendar).toBeHidden();
});

test('a photo is set on a GPS track of the day, and the shift found by the track is tried', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const located: object[] = [];
	const tried: string[][] = [];
	const calls: { method: string; path: string; body?: unknown; query?: string }[] = [];
	const grouped: { action: string; members: object[] }[] = [];
	const tracked = {
		...day,
		suggestions: [
			{
				asset_id: 'c1',
				latitude: 38.714,
				longitude: -9.141,
				radius_m: 30,
				before: null,
				after: null,
				gap_s: 20,
				track_id: 'd1'
			}
		],
		tracks: [
			{
				device_id: 'd1',
				name: 'OsmAnd~',
				cameras: [],
				likely: ['Canon\u001fCanon EOS 600D'],
				points: [
					{ time: '2024-05-14T08:30:00', latitude: 38.705, longitude: -9.14, accuracy: 10 },
					{ time: '2024-05-14T09:30:00', latitude: 38.71, longitude: -9.141, accuracy: 10 },
					{ time: '2024-05-14T10:30:00', latitude: 38.72, longitude: -9.14, accuracy: 10 }
				],
				runs: [['2024-05-14T08:30:00', '2024-05-14T10:30:00']],
				files: [{ id: 'f1', name: 'walk.gpx', shift_s: 0 }]
			}
		],
		track_offset_s: 3600,
		track_offset_rough: false
	};
	await fakeCore(page, undefined, {
		days: {
			latest: '2024-05-14',
			by: { '2024-05-14': tracked },
			located,
			tried,
			grouped,
			fit: {
				device_id: 'd1',
				device_name: 'OsmAnd~',
				shift_s: -4080,
				anchors: 3,
				median_m: 12,
				next_m: 900,
				distances: {}
			}
		},
		tracks: { devices: [], cameras: [], loaded: [], calls }
	});
	await page.goto('/day/2024-05-14');
	// The track has a lane of its own, over the cameras.
	await expect(page.locator('.timeline .track-name')).toHaveText('OsmAnd~');
	await expect(page.locator('.timeline .run')).toHaveCount(1);

	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	await expect(chosen).toContainText('On the track OsmAnd~');
	await chosen.getByRole('button', { name: 'Set here' }).click();
	await expect
		.poll(() => located, { timeout: 15_000 })
		.toEqual([{ id: 'c1', latitude: 38.714, longitude: -9.141, via: 'day_track' }]);

	// The clock of the Canon by the track: offered, tried when asked.
	await page.getByRole('button', { name: 'Clock of Canon EOS 600D' }).click();
	const clock = page.getByRole('region', { name: 'Clock of Canon EOS 600D' });
	await clock.getByRole('button', { name: 'By the track' }).click();
	await expect(clock).toContainText('-1:08 by OsmAnd~: 3 photos, on average 10 m from the track');
	await clock.getByRole('button', { name: 'Try' }).click();
	await expect.poll(() => tried.at(-1)).toEqual(['u-account|-4080|Canon\u001fCanon EOS 600D']);

	// The Canon went with the track this day: linked, for the day only (D-337).
	await page.getByRole('button', { name: 'Time of the track OsmAnd~' }).click();
	const place = page.getByRole('dialog', { name: 'Place photos by the track' });
	await expect(place).toContainText('Which camera went with the track?');
	await expect(place).toContainText('Seems so: its photos lie on the track.');
	await expect(place.getByRole('button', { name: 'Show on the map (0)' })).toBeDisabled();
	await place.getByRole('button', { name: 'Canon EOS 600D went along' }).click();
	await expect
		.poll(() => grouped)
		.toEqual([
			{
				action: 'join',
				members: [
					{ owner_id: 'u-account', camera: 'Canon\u001fCanon EOS 600D' },
					{ device_id: 'd1' }
				]
			}
		]);

	// The time of the track is off by an hour: its file shifted, as a clock.
	const shift = place.getByRole('textbox', { name: 'Time shift of walk.gpx' });
	await expect(shift).toHaveValue('+0:00');
	await shift.fill('+1:00');
	await shift.press('Enter');
	await expect
		.poll(() => calls.find((c) => c.path.endsWith('/shift')))
		.toEqual({
			method: 'PUT',
			path: '/api/tracks/files/f1/shift',
			query: '',
			body: { shift_s: 3600 }
		});
});

test('the photos of a camera joined to a track are put on it as drafts, then confirmed', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const located: object[] = [];
	const tracked = {
		...day,
		suggestions: [
			{
				asset_id: 'c1',
				latitude: 38.714,
				longitude: -9.141,
				radius_m: 30,
				before: null,
				after: null,
				gap_s: 20,
				track_id: 'd1'
			}
		],
		tracks: [
			{
				device_id: 'd1',
				name: 'OsmAnd~',
				cameras: ['Canon\u001fCanon EOS 600D'],
				likely: [],
				points: [
					{ time: '2024-05-14T08:30:00', latitude: 38.705, longitude: -9.14, accuracy: 10 },
					{ time: '2024-05-14T10:30:00', latitude: 38.72, longitude: -9.14, accuracy: 10 }
				],
				runs: [['2024-05-14T08:30:00', '2024-05-14T10:30:00']],
				files: [{ id: 'f1', name: 'walk.gpx', shift_s: 0 }]
			}
		],
		track_offset_s: 3600,
		track_offset_rough: false
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': tracked }, located }
	});
	await page.goto('/day/2024-05-14');
	// From the window of links too.
	await page.getByRole('button', { name: 'Links', exact: true }).click();
	await page
		.getByRole('dialog', { name: 'Who was together today' })
		.getByRole('button', { name: 'Place photos by the track OsmAnd~' })
		.click();
	const place = page.getByRole('dialog', { name: 'Place photos by the track' });
	await expect(place).toContainText('recorded 8:30 AM–10:30 AM');
	// Those without a location are chosen from the start.
	const free = place.getByRole('checkbox', { name: 'Without a location: 1' });
	await expect(free).toBeChecked();
	await free.uncheck();
	await expect(place.getByRole('button', { name: 'Show on the map (0)' })).toBeDisabled();
	await free.check();
	await place.getByRole('button', { name: 'Show on the map (1)' }).click();
	// A pin not confirmed yet; nothing more to place then.
	await expect(page.getByText('On the map, not saved yet: 1.')).toBeVisible();
	await page.getByRole('button', { name: 'Place photos by the track OsmAnd~' }).click();
	await expect(place.getByRole('button', { name: 'Show on the map (0)' })).toBeDisabled();
	await place.getByRole('button', { name: 'Cancel' }).click();
	expect(located).toEqual([]);
	await page.getByRole('button', { name: /Confirm all/ }).click();
	await expect
		.poll(() => located, { timeout: 15_000 })
		.toEqual([{ id: 'c1', latitude: 38.714, longitude: -9.141, via: 'day_track' }]);
});

test('photos with a location go on the track too, only when asked to', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const located: object[] = [];
	const phone = 'Apple\u001fiPhone 15 Pro';
	const at = { latitude: 38.7, longitude: -9.15, radius_m: 30, track_id: 'd1' };
	const [p1, c1, ...rest] = day.photos;
	const tracked = {
		...day,
		// One recorded by the camera, one set in Steward.
		photos: [p1, c1, { ...rest[0], place: 'steward', place_source: 'manual' }, rest[1]],
		over: [
			{ ...at, asset_id: 'p1', distance_m: 1400 },
			{ ...at, asset_id: 'p2', distance_m: 2400 }
		],
		tracks: [
			{
				device_id: 'd1',
				name: 'OsmAnd~',
				cameras: [phone],
				likely: [],
				points: [
					{ time: '2024-05-14T08:30:00', latitude: 38.7, longitude: -9.15, accuracy: 10 },
					{ time: '2024-05-14T11:30:00', latitude: 38.7, longitude: -9.151, accuracy: 10 }
				],
				runs: [['2024-05-14T08:30:00', '2024-05-14T11:30:00']],
				files: [{ id: 'f1', name: 'walk.gpx', shift_s: 0 }]
			}
		],
		track_offset_s: 3600,
		track_offset_rough: false
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': tracked }, located }
	});
	await page.goto('/day/2024-05-14');
	// From the lane of the track itself.
	await page.getByRole('button', { name: 'Place photos by the track OsmAnd~' }).click();
	const place = page.getByRole('dialog', { name: 'Place photos by the track' });
	const over = place.getByRole('checkbox', { name: /With a location: 2/ });
	await expect(over).not.toBeChecked();
	await expect(place).toContainText('The track moves them by up to 2.4 km.');
	await expect(place).toContainText('The camera recorded it for 1 of them.');
	await expect(place.getByRole('button', { name: 'Show on the map (0)' })).toBeDisabled();
	await over.check();
	await place.getByRole('button', { name: 'Show on the map (2)' }).click();
	// Drafts first: nothing is written until they are confirmed.
	await expect(page.getByText('On the map, not saved yet: 2.')).toBeVisible();
	expect(located).toEqual([]);
	await page.getByRole('button', { name: /Confirm all/ }).click();
	// Two on their way, one shown: closed together, and saved all the same.
	const notices = page.locator('.st-toast');
	await expect(notices).toHaveCount(1);
	await notices.getByRole('button', { name: /^Hide;/ }).click();
	await expect(notices).toHaveCount(0);
	expect(located).toEqual([]);
	await expect.poll(() => located.length, { timeout: 15_000 }).toBe(2);
	await expect(notices).toHaveCount(0);
	expect(located).toContainEqual({ id: 'p1', latitude: 38.7, longitude: -9.15, via: 'day_track' });
});

test('locations of the day are cleared after a choice, and put back', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const clear = {
		preview: { located: 2, steward: 1 },
		result: { emptied: 1, restored: 0, kept: 1, failed: 0 },
		latest: null,
		asked: [] as object[],
		undone: [] as string[]
	};
	const located: object[] = [];
	const [p1, c1, p2, c2] = day.photos;
	const shown = {
		...day,
		photos: [
			p1,
			{ ...c1, copies: ['c1-copy'] },
			{ ...p2, place: 'steward', place_source: 'manual' },
			c2
		]
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': shown }, located, clear }
	});
	await page.goto('/day/2024-05-14');

	// A place saved a moment ago is sent before the clear, not after it.
	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	await page.getByRole('button', { name: 'Set here' }).click();
	expect(located).toEqual([]);
	await page.getByRole('button', { name: 'Clear locations…' }).click();
	const dialog = page.getByRole('dialog', { name: 'Clear locations' });
	await expect(dialog).toContainText('without the cameras hidden: 4');
	await expect(dialog.getByRole('radio')).toHaveCount(2);
	expect(located).toHaveLength(1);

	// Nothing is chosen beforehand.
	const go = dialog.getByRole('button', { name: 'Clear', exact: true });
	await expect(go).toBeDisabled();
	for (const radio of await dialog.getByRole('radio').all()) await expect(radio).not.toBeChecked();
	await dialog.getByRole('radio', { name: /Only those set in Steward \(1\)/ }).check();
	await go.click();
	await expect(dialog).toContainText('Without a location now: 1.');
	expect(clear.asked).toEqual([
		{ ids: ['p1', 'c1', 'c1-copy', 'p2', 'c2'], what: 'steward', day: '2024-05-14' }
	]);
	// To clear more, chosen anew.
	await expect(go).toBeDisabled();

	// Offered again when the day is opened later.
	await page.reload();
	await page.getByRole('button', { name: 'Clear locations…' }).click();
	await dialog.getByRole('button', { name: 'Undo' }).click();
	await expect(dialog).toContainText('Put back: 1.');
	expect(clear.undone).toEqual(['k1']);
	await expect(dialog.getByRole('button', { name: 'Undo' })).toHaveCount(0);
	await dialog.getByRole('button', { name: 'Close' }).last().click();

	// With photos checked, only those.
	await page
		.getByTitle('PHONE_2.HEIC · 11:00')
		.first()
		.click({ modifiers: ['ControlOrMeta'] });
	await page.getByRole('button', { name: 'Clear locations…' }).click();
	await expect(dialog).toContainText('The photos checked: 1');
	await dialog.getByRole('radio', { name: /All but those/ }).check();
	await go.click();
	await expect
		.poll(() => clear.asked.at(-1))
		.toEqual({
			ids: ['p2'],
			what: 'not_camera',
			day: '2024-05-14'
		});
});

test('own photos near the pin of the chosen photo are on the Day too, one picked a draft', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const shot = {
		asset_id: 'near-1',
		file_name: 'NEAR.JPG',
		latitude: 38.71,
		longitude: -9.14,
		distance_m: 40,
		similarity: 0.6,
		local_taken_at: '2024-05-01T10:00:00',
		version: null,
		estimated: false,
		partner: null,
		details: null,
		masked: false,
		confirmed: false,
		recheck: false,
		alike: true,
		lines: []
	};
	const found = {
		status: 'none',
		error_code: null,
		workers: 1,
		radius_m: 250,
		total: 1,
		left: 0,
		photos: [shot]
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day } },
		nearby: { found, compared: found }
	});
	await page.goto('/day/2024-05-14');

	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	await expect(chosen.getByRole('button', { name: 'Your photos nearby' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	await chosen.locator('.st-strip-shot').first().click();
	await page.getByRole('dialog').getByRole('button', { name: 'Put the point here' }).click();
	await expect(page.getByText('Not confirmed: 1')).toBeVisible();
	await expect(chosen).toContainText('Put on the map, not confirmed yet.');
});

test('cameras and a track together for a part of the day, then apart', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const grouped: { action: string; members: object[] }[] = [];
	const phone = { owner_id: 'u-account', camera: 'Apple\u001fiPhone 15 Pro' };
	const canon = { owner_id: 'u-account', camera: 'Canon\u001fCanon EOS 600D' };
	const linked = {
		...day,
		groups: [],
		together: [{ camera: canon.camera, other: { ...phone, device_id: null } }],
		tracks: [
			{
				device_id: 'd1',
				name: 'OsmAnd~',
				cameras: [],
				likely: [],
				points: [
					{ time: '2024-05-14T08:30:00', latitude: 38.705, longitude: -9.14, accuracy: 10 },
					{ time: '2024-05-14T10:30:00', latitude: 38.72, longitude: -9.14, accuracy: 10 }
				],
				runs: [['2024-05-14T08:30:00', '2024-05-14T10:30:00']],
				files: [{ id: 'f1', name: 'walk.gpx', shift_s: 0 }]
			}
		]
	};
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': linked }, grouped }
	});
	await page.goto('/day/2024-05-14');

	// D-337: nothing linked, each camera on its own way; the two seem to have been together.
	await page.getByRole('button', { name: 'Links', exact: true }).click();
	const links = page.getByRole('dialog', { name: 'Who was together today' });
	await expect(links).toContainText('Nothing is linked today');
	const likely = links.getByRole('region', { name: 'Seem to have been together' });
	await likely.getByRole('button', { name: 'Link' }).click();
	await expect.poll(() => grouped).toEqual([{ action: 'join', members: [canon, phone] }]);

	// The track joins the group: the group checked with it.
	const group = links.getByRole('region', { name: 'Linked' }).getByRole('listitem').first();
	await expect(group).toContainText('Canon EOS 600D');
	await expect(group).toContainText('Apple iPhone 15 Pro');
	await group.getByRole('checkbox', { name: 'Add this group to those checked' }).check();
	await links.getByRole('checkbox', { name: 'OsmAnd~' }).check();
	await links.getByRole('button', { name: 'Link the checked (3)' }).click();
	await expect
		.poll(() => grouped.at(-1))
		.toEqual({ action: 'join', members: [{ device_id: 'd1' }, canon, phone] });
	// The track of a group is before its cameras, in the window and on the scale.
	await expect(links.getByRole('region', { name: 'Linked' }).locator('.chip')).toContainText([
		'OsmAnd~',
		'Canon EOS 600D',
		'Apple iPhone 15 Pro'
	]);
	await expect(page.locator('.name-text').first()).toHaveText('OsmAnd~');
	// Their one line on the map: on, turned off, and so it stays.
	const shared = links.getByRole('checkbox', { name: 'One line on the map for the linked' });
	await expect(shared).toBeChecked();
	await shared.uncheck();
	await expect
		.poll(() => page.evaluate(() => localStorage.getItem('steward.day-shared-way')))
		.toBe('off');

	// Later apart, from the bracket of the group on the scale: the phone out, then the rest.
	await links.getByRole('button', { name: 'Close' }).first().click();
	const bracket = page.getByRole('button', { name: 'Linked with the lanes beside it: unlink' });
	await bracket.click();
	await page.getByRole('menuitem', { name: 'Take Apple iPhone 15 Pro out of the group' }).click();
	await expect.poll(() => grouped.at(-1)).toEqual({ action: 'leave', members: [phone] });
	await expect(page.getByRole('menu')).toBeHidden();
	await bracket.click();
	await page.getByRole('menuitem', { name: 'Unlink all' }).click();
	await expect
		.poll(() => grouped.at(-1))
		.toEqual({ action: 'leave', members: [{ device_id: 'd1' }, canon] });
	await expect(bracket).toBeHidden();
	await expect(page.getByRole('heading', { level: 1 })).toContainText('2024');
	await page.getByRole('button', { name: 'Links', exact: true }).click();
	await expect(links).toContainText('Nothing is linked today');
});

test('coordinates pasted for the chosen photo put it there, confirmed by Enter', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const located: object[] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, located }
	});
	await page.goto('/day/2024-05-14');
	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	const field = chosen.getByRole('textbox', { name: 'Coordinates (latitude, longitude)' });

	await field.fill('somewhere');
	await field.press('Enter');
	await expect(chosen.getByText(/Could not read the coordinates/)).toBeVisible();

	await field.fill('-33.8568, 151.2153');
	await field.press('Enter');
	await expect(chosen).toContainText('Put on the map, not confirmed yet.');
	await expect(field).toHaveValue('-33.856800, 151.215300');
	await expect(field).not.toBeFocused();
	await page.keyboard.press('Enter');
	await expect
		.poll(() => located, { timeout: 15_000 })
		.toEqual([expect.objectContaining({ id: 'c1', latitude: -33.8568, longitude: 151.2153 })]);
});

test('one precision for all the places not confirmed yet', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	const located: object[] = [];
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day }, located }
	});
	await page.goto('/day/2024-05-14');
	const put = async (title: string, name: string, at: string) => {
		await page.getByTitle(title).first().click();
		const field = page
			.getByRole('region', { name })
			.getByRole('textbox', { name: 'Coordinates (latitude, longitude)' });
		await field.fill(at);
		await field.press('Enter');
	};
	await put('IMG_0050.JPG · 10:00', 'IMG_0050.JPG', '-33.8568, 151.2153');
	await put('IMG_0051.JPG · 11:30', 'IMG_0051.JPG', '-33.87, 151.21');
	const bar = page.locator('.drafts').first();
	const all = bar.getByRole('combobox', { name: 'Place precision' });
	await expect(all).toHaveValue('');

	// One of them to the city: the precisions differ.
	await page
		.getByRole('region', { name: 'IMG_0051.JPG' })
		.getByRole('combobox', { name: 'Place precision' })
		.selectOption('city');
	await expect(all.locator('option:checked')).toHaveText('Different');

	// All to the district, written so.
	await all.selectOption('district');
	await expect(
		page.getByRole('region', { name: 'IMG_0051.JPG' }).getByRole('combobox', {
			name: 'Place precision'
		})
	).toHaveValue('district');
	await page.keyboard.press('Control+Enter');
	await expect
		.poll(() => located, { timeout: 15_000 })
		.toEqual([
			expect.objectContaining({ id: 'c1', place_mark: 'district' }),
			expect.objectContaining({ id: 'c2', place_mark: 'district' })
		]);
});
