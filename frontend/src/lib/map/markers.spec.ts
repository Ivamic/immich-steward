// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { wayRuns } from './markers.js';

describe('a way cut into runs drawn alike', () => {
	const at = (lat: number, more: { draft?: boolean; overlap?: boolean } = {}) => ({
		lat,
		lon: 0,
		...more
	});

	it('is pale to and from a photo of another day, dashed to and from a draft', () => {
		const runs = wayRuns([
			at(0, { overlap: true }),
			at(1),
			at(2),
			at(3, { draft: true }),
			at(4),
			at(5, { overlap: true })
		]);
		expect(runs.map((r) => [r.draft, r.overlap, r.points.map((p) => p.lat)])).toEqual([
			[false, true, [0, 1]],
			[false, false, [1, 2]],
			[true, false, [2, 3, 4]],
			[false, true, [4, 5]]
		]);
	});

	it('is nothing with less than two points', () => {
		expect(wayRuns([at(0)])).toEqual([]);
	});
});
