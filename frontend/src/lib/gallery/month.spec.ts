// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { byDay, dayTitle, DAY_GAP, DAY_HEAD, GAP, gridFor, monthHeight, TILE_SIZES } from './month';

const TILE = TILE_SIZES[3];

describe('byDay', () => {
	it('groups the photos by the day of the camera clock, in order', () => {
		const items = [
			{ id: 'a', local_taken_at: '2024-05-31T23:59:59' },
			{ id: 'b', local_taken_at: '2024-05-31T08:00:00' },
			{ id: 'c', local_taken_at: '2024-05-03T12:00:00' }
		];
		expect(byDay(items).map((d) => [d.day, d.items.map((i) => i.id)])).toEqual([
			['2024-05-31', ['a', 'b']],
			['2024-05-03', ['c']]
		]);
	});
});

describe('monthHeight', () => {
	// Five columns of tiles.
	const width = 5 * TILE + 4 * GAP;

	it('starts each day on a new row under its heading', () => {
		const row = TILE + GAP;
		// 7 photos: two rows; 3 photos: one row.
		expect(monthHeight([7, 3], width)).toBe(
			DAY_HEAD + 2 * row - GAP + DAY_GAP + DAY_HEAD + row - GAP
		);
	});

	it('is one heading and its rows for a single day', () => {
		expect(monthHeight([5], width)).toBe(DAY_HEAD + TILE);
	});
});

describe('tiles on a phone', () => {
	it('shrink so that three fit in a row', () => {
		expect(gridFor(342)).toEqual({ columns: 3, tile: 334 / 3, height: 334 / 3 });
		expect(monthHeight([4], 342)).toBe(DAY_HEAD + 2 * (334 / 3) + GAP);
	});

	it('are a number of columns for each step of size', () => {
		expect([0, 1, 2, 3, 4].map((size) => gridFor(342, { size, shape: 'square' }).columns)).toEqual([
			6, 5, 4, 3, 2
		]);
	});
});

describe('the grid on a wide screen', () => {
	it('keeps the size of the tiles at the default step, filling the row', () => {
		expect(gridFor(5 * TILE + 4 * GAP)).toEqual({ columns: 5, tile: TILE, height: TILE });
		const wider = gridFor(1000);
		expect(wider.columns).toBe(6);
		expect(wider.tile * 6 + 5 * GAP).toBeCloseTo(1000);
	});

	it('takes more columns at a smaller step, fewer at a larger one', () => {
		const columns = TILE_SIZES.map((_, size) => gridFor(1200, { size, shape: 'square' }).columns);
		expect(columns).toEqual([14, 10, 8, 7, 5]);
	});

	it('makes a 4:3 tile three quarters as tall as wide', () => {
		const grid = gridFor(5 * TILE + 4 * GAP, { size: 3, shape: '4:3' });
		expect(grid.height).toBe((TILE * 3) / 4);
		expect(monthHeight([6], 5 * TILE + 4 * GAP, { size: 3, shape: '4:3' })).toBe(
			DAY_HEAD + 2 * grid.height + GAP
		);
	});

	it('keeps a step out of range to the nearest one', () => {
		expect(gridFor(1200, { size: 9, shape: 'square' }).columns).toBe(5);
		expect(gridFor(1200, { size: -2, shape: 'square' }).columns).toBe(14);
	});
});

describe('the heading of a day', () => {
	it('has the year, also of a past year (rc.2 review)', () => {
		expect(dayTitle('2019-05-12')).toMatch(/2019/);
	});
});
