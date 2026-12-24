// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { CasePhoto, CheckSide, PlaceCase } from '#lib/api.js';
import { placeName, reason, targets } from './checks.js';

const side = (change: Partial<CheckSide>): CheckSide => ({
	latitude: 38.7223,
	longitude: -9.1393,
	city: null,
	state: null,
	country: null,
	photos: 1,
	...change
});
const of = (change: Partial<PlaceCase>) =>
	({ switches: 2, fast: true, lasted_s: 180, ...change }) as PlaceCase;
const photo = (id: string, at: number) => ({ side: at, item: { id } }) as CasePhoto;

describe('a case of the checks', () => {
	it('names its places as far as Immich knows them', () => {
		expect(placeName(side({ city: 'Lisbon', state: 'Lisboa', country: 'Portugal' }))).toBe(
			'Lisbon, Portugal'
		);
		expect(placeName(side({ state: 'Lisboa' }))).toBe('Lisboa');
		expect(placeName(side({}))).toContain('38.7223');
	});

	it('says why it is asked about', () => {
		expect(reason(of({}))).toBe('Too fast there and back, in 3 min');
		expect(reason(of({ switches: 16 }))).toBe('Jumps between two places: 16, in 3 min');
		expect(reason(of({ fast: false }))).toBe('Jumps between two places: 2, in 3 min');
	});

	it('offers the place the chosen photos are not at', () => {
		const photos = [photo('a', 0), photo('b', 1), photo('c', 0)];
		expect(targets(photos, new Set())).toEqual([]);
		expect(targets(photos, new Set(['a', 'c']))).toEqual([1]);
		expect(targets(photos, new Set(['b']))).toEqual([0]);
		expect(targets(photos, new Set(['a', 'b']))).toEqual([0, 1]);
	});
});
