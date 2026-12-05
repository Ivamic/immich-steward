// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { nearestMonth, nearestPhoto } from './anchor.js';

describe('the gallery stays where the user looked (D-288)', () => {
	const newest = ['2024-08', '2024-05', '2023-12'];

	it('stands at the month of the photo, or the one after it in the order', () => {
		expect(nearestMonth(newest, '2024-05', false)).toBe('2024-05');
		// Newest first: the next older month.
		expect(nearestMonth(newest, '2024-06', false)).toBe('2024-05');
		// Older than all: the last one.
		expect(nearestMonth(newest, '2020-01', false)).toBe('2023-12');
		const oldest = [...newest].reverse();
		expect(nearestMonth(oldest, '2024-06', true)).toBe('2024-08');
		expect(nearestMonth([], '2024-06', false)).toBeNull();
	});

	it('takes the photo taken closest in time', () => {
		const photos = [
			{ id: 'a', local_taken_at: '2024-05-20T10:00:00' },
			{ id: 'b', local_taken_at: '2024-05-10T09:00:00' },
			{ id: 'c', local_taken_at: '2024-05-01T08:00:00' }
		];
		expect(nearestPhoto(photos, '2024-05-12T00:00:00')?.id).toBe('b');
		expect(nearestPhoto(photos, '2024-05-31T00:00:00')?.id).toBe('a');
		expect(nearestPhoto([], '2024-05-31T00:00:00')).toBeNull();
	});
});
