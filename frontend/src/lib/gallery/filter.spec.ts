// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { MARKS, NO_ALBUM, SHOW_CATEGORIES } from '#lib/api.js';
import {
	activeFilters,
	defaultFilter,
	failedFilter,
	filterFromUrl,
	filterToUrl,
	placeOf,
	timelineAt,
	viewFilter
} from './filter.js';

const parse = (query: string) => filterFromUrl(new URLSearchParams(query));

describe('gallery filter in the URL', () => {
	it('keeps the failed photos filter', () => {
		const filter = failedFilter('geoclip', 'image_unavailable');
		expect(parse(filterToUrl(filter))).toEqual(filter);
		expect(filterToUrl(filter)).toContain('failed_module=geoclip&failure=image_unavailable');
	});

	it('shows every group, archived photos included, for failed photos', () => {
		const filter = failedFilter('geoclip');
		expect(filter.show).toEqual(['todo', 'with', 'skipped', 'not_applicable']);
		expect(filter.archived).toBe('with');
		expect(filter.failure).toBeNull();
	});

	it('keeps the three states of the archive and the locked folder', () => {
		expect(parse('archived=true').archived).toBe('with');
		expect(parse('archived=only&locked_folder=true')).toMatchObject({
			archived: 'only',
			locked_folder: 'with'
		});
		const filter = { ...defaultFilter, archived: 'only' as const, locked_folder: 'with' as const };
		expect(filterToUrl(filter)).toContain('archived=only&locked_folder=true');
		expect(parse(filterToUrl(filter))).toEqual(filter);
		expect(parse('archived=maybe').archived).toBe('off');
	});

	it('ignores a reason without a module', () => {
		expect(parse('failure=image_unavailable')).toEqual(defaultFilter);
	});

	it('keeps each mark in three states (D-289)', () => {
		for (const mark of MARKS) {
			for (const value of ['without', 'only'] as const) {
				const filter = { ...defaultFilter, marks: { ...defaultFilter.marks, [mark]: value } };
				expect(parse(filterToUrl(filter))).toEqual(filter);
				expect(activeFilters(filter)).toBe(1);
			}
		}
		expect(filterToUrl(defaultFilter)).toBe('?show=todo');
	});

	it('reads the "true" of older links as "only"', () => {
		const old = parse('geoclip_confident=true&people=true&nearby=false&animals=maybe');
		expect(old.marks).toEqual({
			...defaultFilter.marks,
			geoclip_confident: 'only',
			people: 'only'
		});
		expect(filterToUrl(old)).toContain('geoclip_confident=only&people=only');
	});

	it('reads a failed module of older links as "only"', () => {
		const old = parse('failed_module=geoclip&failure=image_invalid');
		expect(old).toMatchObject({ failed_module: 'geoclip', failure: 'image_invalid' });
		expect(old.marks.failed).toBe('only');
		const without = parse('failed=without');
		expect(without).toMatchObject({ failed_module: 'any', failure: null });
		expect(without.marks.failed).toBe('without');
		expect(filterToUrl(without)).toBe('?show=todo&failed=without');
	});

	it('keeps several cameras, sorted, as one filter', () => {
		const filter = parse('camera=b&camera=a&camera=b');
		expect(filter.cameras).toEqual(['a', 'b']);
		expect(filterToUrl(filter)).toBe('?show=todo&camera=a&camera=b');
		expect(activeFilters(filter)).toBe(1);
		// The unknown camera is the empty value.
		expect(parse('camera=').cameras).toEqual(['']);
	});

	it('keeps the orientations in a fixed order, as one filter', () => {
		const filter = parse('orientation=square&orientation=landscape&orientation=round');
		expect(filter.orientations).toEqual(['landscape', 'square']);
		expect(filterToUrl(filter)).toBe('?show=todo&orientation=landscape&orientation=square');
		expect(activeFilters(filter)).toBe(1);
	});

	it('keeps the photos in no album', () => {
		const filter = parse(`album=${NO_ALBUM}`);
		expect(filter.album).toBe(NO_ALBUM);
		expect(parse(filterToUrl(filter))).toEqual(filter);
	});
});

describe('activeFilters', () => {
	it('counts what differs from the default filter, a period once', () => {
		expect(activeFilters(defaultFilter)).toBe(0);
		expect(
			activeFilters({
				...defaultFilter,
				show: ['todo', 'with'],
				type: 'video',
				date_from: '2024-01-01',
				date_to: '2024-02-01'
			})
		).toBe(3);
	});
});

describe('the modes of the app (D-254)', () => {
	it('shows the whole library by default while looking at it', () => {
		expect(filterFromUrl(new URLSearchParams(''), 'view').show).toEqual([...SHOW_CATEGORIES]);
		expect(filterFromUrl(new URLSearchParams(''), 'work').show).toEqual(['todo']);
	});

	it('drops the filters of the work from a URL of the mode "work"', () => {
		const work = filterToUrl({
			...defaultFilter,
			show: ['skipped'],
			marks: {
				...defaultFilter.marks,
				similar_confident: 'only',
				failed: 'only',
				people: 'without'
			},
			failed_module: 'geoclip',
			cameras: ['Canon|EOS']
		});
		const viewed = filterFromUrl(new URLSearchParams(work), 'view');
		expect(viewed).toEqual({
			...viewFilter,
			marks: { ...viewFilter.marks, people: 'without' },
			cameras: ['Canon|EOS']
		});
		expect(activeFilters(viewed, 'view')).toBe(2);
		expect(activeFilters(viewFilter, 'view')).toBe(0);
	});

	it('keeps the place of the view: with a location, without one, or every photo (D-289)', () => {
		const shown = (query: string) => filterFromUrl(new URLSearchParams(query), 'view').show;
		expect(shown('?show=with')).toEqual(['with']);
		expect(shown('?show=todo&show=skipped&show=not_applicable')).toEqual([
			'todo',
			'skipped',
			'not_applicable'
		]);
		// Any other choice is of the work: the whole library.
		expect(shown('?show=todo')).toEqual([...SHOW_CATEGORIES]);
		expect(shown('?show=todo&show=with')).toEqual([...SHOW_CATEGORIES]);
		expect(placeOf(['with'])).toBe('with');
		expect(placeOf([...SHOW_CATEGORIES])).toBe('all');
		expect(filterFromUrl(new URLSearchParams('?show=todo'), 'work').show).toEqual(['todo']);
	});

	it('opens the timeline at a photo with the whole library', () => {
		const at = timelineAt('p1');
		expect(at).toBe(`${filterToUrl(viewFilter)}&at=p1`);
		const archived = filterFromUrl(
			new URLSearchParams(timelineAt('p2', { archived: true, locked: true })),
			'view'
		);
		expect(archived.archived).toBe('with');
		expect(archived.locked_folder).toBe('with');
		expect(archived.show).toEqual([...SHOW_CATEGORIES]);
	});

	it('shows a stack as one photo in View, every photo in Work (D-312)', () => {
		const view = (query: string) => filterFromUrl(new URLSearchParams(query), 'view').stacks;
		expect(view('')).toBe('one');
		expect(view(filterToUrl(viewFilter))).toBe('one');
		expect(view(filterToUrl({ ...viewFilter, stacks: 'all' }, 'view'))).toBe('all');
		// The address says only what differs from the mode; older links said "one".
		expect(filterToUrl(viewFilter, 'view')).not.toContain('stacks');
		expect(view('?stacks=one')).toBe('one');
		expect(filterToUrl(defaultFilter)).not.toContain('stacks');
		expect(filterFromUrl(new URLSearchParams(filterToUrl(viewFilter)), 'work').stacks).toBe('all');
		expect(filterFromUrl(new URLSearchParams(''), 'work').stacks).toBe('all');
	});
});

describe('little background (D-248)', () => {
	it('is a filter of the work, kept in the URL', () => {
		const filter = {
			...defaultFilter,
			marks: { ...defaultFilter.marks, little_background: 'only' as const }
		};
		expect(filterToUrl(filter)).toContain('little_background=only');
		expect(filterFromUrl(new URLSearchParams(filterToUrl(filter)))).toEqual(filter);
		expect(activeFilters(filter)).toBe(1);
		// Looking at the library: not offered, so not applied either.
		expect(
			filterFromUrl(new URLSearchParams(filterToUrl(filter)), 'view').marks.little_background
		).toBe('with');
	});
});
