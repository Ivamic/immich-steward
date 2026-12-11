// SPDX-License-Identifier: AGPL-3.0-or-later
// GPS tracks (D-329): the files loaded by device, named, joined, and the cameras that went with
// them, joined and taken off again.
import { expect, test } from '@playwright/test';
import { fakeCore } from './fake-api.js';

const CANON = 'Canon\u001fCanon EOS 600D';

const device = (id: string, name: string, more: object = {}) => ({
	id,
	name,
	mine: true,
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
			created_at: '2024-05-20T10:00:00Z'
		}
	],
	...more
});

test('a track is loaded, its device joined to another, and a camera joined to it', async ({
	page
}) => {
	const calls: { method: string; path: string; body?: unknown; query?: string }[] = [];
	await fakeCore(page, undefined, {
		tracks: {
			devices: [
				device('d1', 'My phone', { cameras: [CANON] }),
				device('d2', 'OsmAnd~', { confirmed: false })
			],
			cameras: [{ value: CANON, make: 'Canon', model: 'Canon EOS 600D', count: 40 }],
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
			calls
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

	// The Canon went with the phone: taken off again.
	const phone = page.getByRole('article', { name: 'My phone' });
	await phone.getByRole('button', { name: 'Take Canon EOS 600D off' }).click();
	await expect
		.poll(() => calls.find((c) => c.method === 'DELETE' && c.path.endsWith('/cameras')))
		.toMatchObject({
			path: '/api/tracks/devices/d1/cameras',
			query: `?camera=Canon%1FCanon+EOS+600D`
		});
});
