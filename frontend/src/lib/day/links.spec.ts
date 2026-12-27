// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { Day } from '#lib/api.js';
import { cameraKey, trackKey } from './day.js';
import { laneGroups, memberKey, members, sharedWays } from './links.js';

describe('who was together on the Day (D-337)', () => {
	it('keys a member as its lane is keyed', () => {
		const camera = { owner_id: 'u1', camera: 'Canon\u001fEOS' };
		expect(memberKey(camera)).toBe(cameraKey(camera));
		expect(memberKey({ device_id: 'd1', owner_id: null, camera: null })).toBe(
			trackKey({ device_id: 'd1' })
		);
	});

	it('lists the tracks before the cameras', () => {
		const day = {
			cameras: [{ owner_id: 'u1', camera: 'A' }],
			tracks: [{ device_id: 'd1', name: 'Watch' }],
			photos: []
		} as unknown as Day;
		expect(members(day, (c) => c.camera).map((one) => one.label)).toEqual(['Watch', 'A']);
	});

	it('gives each lane of a group the whole group', () => {
		const a = { owner_id: 'u1', camera: 'A' };
		const b = { owner_id: 'u1', camera: 'B' };
		const groups = laneGroups({
			groups: [
				[a, { device_id: 'd1' }],
				[b, { owner_id: 'u2', camera: 'A' }]
			]
		} as Day);
		expect(groups.get(cameraKey(a))).toEqual({ index: 0, keys: ['u1|A', 'track|d1'] });
		expect(groups.get('track|d1')?.index).toBe(0);
		expect(groups.get('u2|A')?.index).toBe(1);
		expect(groups.has('u1|C')).toBe(false);
	});

	it('lays one way through the photos of the cameras of a group, by time', () => {
		const shot = (owner_id: string, camera: string, time: string, lat: number | null) => ({
			asset_id: `${camera}${time}`,
			owner_id,
			camera,
			time: `2024-05-14T${time}:00`,
			latitude: lat,
			longitude: lat === null ? null : 10,
			overlap: false
		});
		const day = {
			groups: [
				[{ owner_id: 'u1', camera: 'A' }, { owner_id: 'u2', camera: 'B' }, { device_id: 'd1' }],
				[{ owner_id: 'u1', camera: 'C' }, { device_id: 'd2' }]
			],
			photos: [
				shot('u1', 'A', '10:00', 1),
				shot('u1', 'A', '12:00', 3),
				shot('u2', 'B', '11:00', 2),
				shot('u2', 'B', '11:30', null),
				shot('u1', 'C', '09:00', 5),
				shot('u1', 'C', '13:00', 6)
			]
		} as unknown as Day;
		expect(sharedWays(day)).toEqual([
			{
				key: 'group|0',
				points: [
					{ lat: 1, lon: 10, overlap: undefined },
					{ lat: 2, lon: 10, overlap: undefined },
					{ lat: 3, lon: 10, overlap: undefined }
				]
			}
		]);
		// A place not confirmed yet stands for the photo's.
		const drafts = new Map([['B11:30', { lat: 2.5, lon: 11 }]]);
		expect(sharedWays(day, drafts)[0].points.map((p) => p.lat)).toEqual([1, 2, 2.5, 3]);
	});
});
