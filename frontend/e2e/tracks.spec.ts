// SPDX-License-Identifier: AGPL-3.0-or-later
// GPS tracks (D-329): the files loaded by device, named, joined, and the cameras that went with
// them, joined and taken off again.
import { expect, test } from '@playwright/test';
import { fakeCore } from './fake-api.js';

const CANON = 'Canon\u001fCanon EOS 600D';

const device = (id: string, name: string, more: object = {}) => ({
	id,
	name,
	confirmed: true,
	cameras: [],
	points: 1200,
	start_at: '2024-05-14T07:00:00Z',
	end_at: '2024-05-14T12:00:00Z',
	files: [
		{
			id: `f-${id}`,
			name: `${id}.gpx`,
			format: 'gpx',
			points: 1200,
			added: 1200,
			start_at: '2024-05-14T07:00:00Z',
			end_at: '2024-05-14T12:00:00Z',
			created_at: '2024-05-20T10:00:00Z',
			shift_s: 0,
			first_day: '2024-05-14',
			last_day: '2024-05-14',
			days: 1
		}
	],
	...more
});

const trackDay = (day: string, more: object = {}) => ({
	day,
	points: 600,
	start_at: `${day}T07:00:00Z`,
	end_at: `${day}T12:00:00Z`,
	photos: 12,
	unlocated: 5,
	cameras: [],
	shot: [],
	...more
});

test('a track is loaded, its device joined to another, and a camera joined to it on a day', async ({
	page
}) => {
	const calls: { method: string; path: string; body?: unknown; query?: string }[] = [];
	await fakeCore(page, undefined, {
		tracks: {
			devices: [
				device('d1', 'My phone', { cameras: [CANON] }),
				device('d2', 'OsmAnd~', { confirmed: false })
			],
			cameras: [
				{ value: 'Sony\u001fILCE-7M3', make: 'Sony', model: 'ILCE-7M3', count: 90 },
				{ value: CANON, make: 'Canon', model: 'Canon EOS 600D', count: 40 },
				{ value: 'Apple\u001fiPhone 15', make: 'Apple', model: 'iPhone 15', count: 900 }
			],
			loaded: [
				{
					name: 'walk.gpx',
					format: 'gpx',
					status: 'added',
					points: 240,
					added: 180,
					start_at: '2024-05-15T07:00:00Z',
					end_at: '2024-05-15T11:00:00Z',
					file_id: 'f3',
					device_id: 'd2',
					device_name: 'OsmAnd~',
					device_new: false,
					same_as: null
				},
				{
					name: 'walk-copy.gpx',
					format: 'gpx',
					status: 'same_file',
					points: 240,
					added: 0,
					start_at: null,
					end_at: null,
					file_id: 'f3',
					device_id: 'd2',
					device_name: 'OsmAnd~',
					device_new: false,
					same_as: 'walk.gpx'
				}
			],
			calls,
			days: {
				d1: [
					trackDay('2024-05-14', { cameras: [CANON] }),
					trackDay('2024-05-13', {
						photos: 7,
						unlocated: 0,
						shot: [{ camera: CANON, photos: 7 }]
					}),
					trackDay('2024-04-30', { unlocated: 0 })
				]
			}
		}
	});
	await page.goto('/tracks');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('GPS tracks');
	await expect(page.getByRole('heading', { level: 2 })).toHaveText(['My phone', 'OsmAnd~']);
	await expect(page.getByText('New: name it, or join it to a device you have')).toHaveCount(1);

	await page.locator('input[type=file]').setInputFiles({
		name: 'walk.gpx',
		mimeType: 'application/gpx+xml',
		buffer: Buffer.from('<gpx></gpx>')
	});
	await expect(page.getByText('walk.gpx: 180 new points of 240, into OsmAnd~')).toBeVisible();
	await expect(
		page.getByText('walk-copy.gpx: this file was loaded before (walk.gpx)')
	).toBeVisible();
	const sent = calls.find((c) => c.path === '/api/tracks/files');
	expect(sent?.query).toBe('?name=walk.gpx');
	expect(sent?.body).toBe('<gpx></gpx>');

	// The new device is the phone: joined to it, after a word.
	const osmand = page.getByRole('article', { name: 'OsmAnd~' });
	await osmand.getByRole('combobox', { name: 'Join to…' }).selectOption('d1');
	const dialog = page.getByRole('dialog');
	await expect(dialog).toContainText('Join OsmAnd~ to My phone?');
	await dialog.getByRole('button', { name: 'Go on' }).click();
	await expect
		.poll(() => calls.find((c) => c.path.endsWith('/join')))
		.toEqual({
			method: 'POST',
			path: '/api/tracks/devices/d2/join',
			query: '',
			body: { into_id: 'd1' }
		});

	// The days of the phone, by month, each opening the Day.
	const phone = page.getByRole('article', { name: 'My phone' });
	await expect(phone.getByRole('link', { name: /14/ })).toHaveAttribute('href', '/day/2024-05-14');
	await expect(phone.getByText('to place: 5').first()).toBeVisible();
	await phone.getByRole('checkbox', { name: 'Only days with photos to place' }).check();
	await expect(phone.getByRole('link', { name: /13/ })).toHaveCount(0);
	// (The 13th has photos, none to place: left out.)
	await phone.getByRole('checkbox', { name: 'Only days with photos to place' }).uncheck();

	// The Canon went with the phone on the 14th: taken off that day; joined on the 13th.
	await phone.getByRole('button', { name: 'Take Canon EOS 600D off' }).click();
	await expect
		.poll(() => calls.find((c) => c.method === 'DELETE' && c.path.endsWith('/cameras')))
		.toMatchObject({
			path: '/api/tracks/devices/d1/cameras',
			query: `?camera=Canon%1FCanon+EOS+600D&day=2024-05-14`
		});
	// The cameras with photos that day first, with how many; the others by name.
	const add = phone
		.getByRole('listitem')
		.filter({ hasText: 'May 13' })
		.getByRole('combobox', { name: 'Add a camera' });
	await expect(add.locator('optgroup[label="With photos that day"] option')).toHaveText([
		'Canon EOS 600D (7)'
	]);
	await expect(add.locator('optgroup[label="Other cameras"] option')).toHaveText([
		'Apple iPhone 15',
		'Sony ILCE-7M3'
	]);
	await add.selectOption(CANON);
	await expect
		.poll(() => calls.find((c) => c.method === 'POST' && c.path.endsWith('/cameras')))
		.toMatchObject({ body: { camera: CANON, day: '2024-05-13' } });
});

test('the files of a device are found, sorted, and files dropped on a device go into it', async ({
	page
}) => {
	const calls: { method: string; path: string; body?: unknown; query?: string }[] = [];
	const file = (name: string, start: string, created: string, days = 1) => ({
		id: name,
		name,
		format: 'gpx',
		points: 100,
		added: 100,
		start_at: start,
		end_at: start,
		created_at: created,
		shift_s: 0,
		first_day: start.slice(0, 10),
		last_day: start.slice(0, 10),
		days
	});
	await fakeCore(page, undefined, {
		tracks: {
			devices: [
				device('d1', 'My phone', {
					files: [
						file('lisbon.gpx', '2024-05-14T07:00:00Z', '2024-05-20T10:00:00Z'),
						file('porto.gpx', '2024-03-02T07:00:00Z', '2024-05-21T10:00:00Z'),
						file('timeline.json', '2023-01-01T07:00:00Z', '2024-05-22T10:00:00Z', 400)
					]
				}),
				device('d2', 'Garmin')
			],
			cameras: [],
			loaded: [],
			calls
		}
	});
	await page.goto('/tracks');
	const phone = page.getByRole('article', { name: 'My phone' });
	await phone.getByRole('radio', { name: 'Files' }).click();
	// By month, the newest first: the latest month open.
	await expect(phone.locator('details[open] td.name')).toHaveText(['lisbon.gpx']);
	await phone.getByRole('searchbox', { name: 'Find a file' }).fill('PORTO');
	await expect(phone.locator('td.name')).toHaveText(['porto.gpx']);
	await phone.getByRole('searchbox', { name: 'Find a file' }).fill('');
	await phone.getByRole('combobox', { name: 'Order' }).selectOption('name');
	await expect(phone.locator('td.name')).toHaveText(['lisbon.gpx', 'porto.gpx', 'timeline.json']);
	// A file of one day opens it; of many, shows its days.
	await expect(phone.getByRole('link', { name: 'Day' }).first()).toHaveAttribute(
		'href',
		'/day/2024-05-14'
	);
	await phone.getByRole('button', { name: 'days: 400' }).click();
	await expect(phone.getByText('Days of timeline.json')).toBeVisible();

	// Dropped on the Garmin: into it, whatever "Into" says.
	const garmin = page.getByRole('article', { name: 'Garmin' });
	const dropped = await page.evaluateHandle(() => {
		const data = new DataTransfer();
		data.items.add(new File(['<gpx></gpx>'], 'ride.gpx', { type: 'application/gpx+xml' }));
		return data;
	});
	await garmin.dispatchEvent('dragover', { dataTransfer: dropped });
	await expect(page.getByText('Drop to load into: Garmin')).toBeVisible();
	await garmin.dispatchEvent('drop', { dataTransfer: dropped });
	await expect
		.poll(() => calls.find((c) => c.path === '/api/tracks/files'))
		.toMatchObject({ query: '?name=ride.gpx&device_id=d2' });
});
