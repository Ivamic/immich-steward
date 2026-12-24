// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';

import { backPath, fromQuery } from './backTo.js';

describe('the way back from a photo', () => {
	it('leads to the page and the filter it was opened from', () => {
		expect(backPath('turned')).toBe('/groups/turned');
		expect(backPath('turned:3')).toBe('/groups/turned?turn=3');
		expect(backPath('turned:kept')).toBe('/groups/turned?view=kept');
		expect(backPath('trash')).toBe('/groups?view=trash');
		expect(backPath('candidates:scattered')).toBe('/groups/candidates?tab=scattered');
	});

	it('leads to the case of the checks', () => {
		const id = '00000000-0000-4000-8000-000000000001';
		expect(backPath(`checks:${id}`)).toBe(`/checks?case=${id}`);
	});

	it('knows no other place', () => {
		for (const from of [
			null,
			'checks:',
			'checks:../day',
			'',
			'https://example.org',
			'//example.org',
			'/groups',
			'toString'
		]) {
			expect(backPath(from)).toBeNull();
		}
	});

	it('goes along with the photo', () => {
		expect(fromQuery('turned:1')).toBe('?from=turned%3A1');
	});
});
