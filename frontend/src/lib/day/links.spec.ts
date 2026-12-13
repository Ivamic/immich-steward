// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { Day } from '#lib/api.js';
import { cameraKey, trackKey } from './day.js';
import { laneGroups, memberKey } from './links.js';

describe('who was together on the Day (D-337)', () => {
	it('keys a member as its lane is keyed', () => {
		const camera = { owner_id: 'u1', camera: 'Canon\u001fEOS' };
		expect(memberKey(camera)).toBe(cameraKey(camera));
		expect(memberKey({ device_id: 'd1', owner_id: null, camera: null })).toBe(
			trackKey({ device_id: 'd1' })
		);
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
});
