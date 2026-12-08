import { describe, expect, it } from 'vitest';
import type { NearbyLevel } from '#lib/api.js';
import { COMPACT_BELOW, hintsOf, shownHints } from './tile.js';

const none = {
	has_location: false,
	nearby: null as NearbyLevel | null,
	geoclip_confident: false,
	similar_confident: false,
	details_confirmed: false
};
const every = {
	...none,
	nearby: 'other_camera' as NearbyLevel,
	geoclip_confident: true,
	similar_confident: true,
	details_confirmed: true
};
const kinds = (item: typeof none) => hintsOf(item, 15).map((hint) => hint.kind);

describe('hintsOf', () => {
	it('puts the strongest hint first', () => {
		expect(kinds(every)).toEqual(['details', 'similar', 'geoclip', 'nearby-other']);
		expect(kinds({ ...none, nearby: 'same_camera', geoclip_confident: true })).toEqual([
			'nearby',
			'geoclip'
		]);
	});

	it('shows no hint on a photo with a location', () => {
		expect(kinds({ ...every, has_location: true })).toEqual([]);
	});
});

describe('shownHints', () => {
	const four = hintsOf(every, 15);

	it('draws up to three, and counts the rest in their place', () => {
		expect(shownHints(four.slice(0, 3), 160)).toMatchObject({ more: 0 });
		expect(shownHints(four.slice(0, 3), 160).shown).toHaveLength(3);
		const crowded = shownHints(four, 160);
		expect(crowded.shown.map((hint) => hint.kind)).toEqual(['details', 'similar']);
		expect(crowded.more).toBe(2);
	});

	it('keeps only the strongest one on a small tile', () => {
		const small = shownHints(four, COMPACT_BELOW - 1);
		expect(small.shown.map((hint) => hint.kind)).toEqual(['details']);
		expect(small.more).toBe(0);
	});
});
