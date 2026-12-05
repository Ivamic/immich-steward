// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { defaultFilter, filterToUrl } from '../filter.js';
import {
	isShown,
	periodChoice,
	presetPeriod,
	READY_SETS,
	setCount,
	setFilter,
	setQuery,
	setSize,
	yearPeriod
} from './sets.js';

const today = new Date(2026, 11, 5);

describe('sets of filters (D-289)', () => {
	it('keeps a set as the address of its filters', () => {
		const filter = { ...defaultFilter, cameras: ['a'], order: 'oldest' as const };
		const query = setQuery(filter);
		expect(setFilter(query, 'work')).toEqual(filter);
		expect(isShown(setFilter(query, 'work'), filter)).toBe(true);
		expect(setSize(query, 'work')).toBe(1);
	});

	it('has ready sets of the work', () => {
		const [canPlace, problems, people] = READY_SETS;
		expect(filterToUrl(canPlace.filter)).toBe('?show=todo&hinted=only');
		expect(problems.filter.marks.failed).toBe('only');
		expect(filterToUrl(people.filter)).toBe('?show=todo&people=only');
	});

	it('counts a set by its groups of "what to do"', () => {
		const counts = { all: 10, todo: 4, with: 3, skipped: 2, not_applicable: 1 };
		expect(setCount(READY_SETS[0].filter, counts)).toBe(4);
		expect(setCount(READY_SETS[1].filter, counts)).toBe(10);
	});
});

describe('the period', () => {
	it('has presets up to today', () => {
		expect(presetPeriod('today', today)).toEqual({
			date_from: '2026-12-05',
			date_to: '2026-12-05'
		});
		expect(presetPeriod('week', today).date_from).toBe('2026-11-29');
		expect(presetPeriod('month', today).date_from).toBe('2026-11-06');
		expect(presetPeriod('this_year', today).date_from).toBe('2026-01-01');
	});

	it('knows the preset or the year it is', () => {
		expect(periodChoice(presetPeriod('week', today), today)).toBe('week');
		expect(periodChoice(yearPeriod(2019), today)).toBe(2019);
		expect(periodChoice({ date_from: '2019-02-01', date_to: null }, today)).toBeNull();
		expect(periodChoice({ date_from: null, date_to: null }, today)).toBeNull();
	});
});
