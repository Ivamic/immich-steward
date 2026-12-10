// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { MARKS, NO_ALBUM, type GalleryFilter } from '#lib/api.js';
import { activeFilters, defaultFilter, filterFromUrl, filterToUrl, viewFilter } from '../filter.js';
import {
	chips,
	ENTRIES,
	entryHint,
	hintsContradict,
	MARK_ENTRIES,
	offered,
	resetSection,
	search,
	sectionCount,
	SECTIONS,
	setPlace,
	setPresence,
	toggleShow
} from './panel.js';

const names = {
	camera: (v: string) => `cam ${v}`,
	album: (id: string) => `album ${id}`,
	period: 'May'
};
const context = { nearbyMinutes: 15 };
const entry = (key: string) => ENTRIES.find((e) => e.key === key)!;

describe('the filter panel (D-289)', () => {
	it('sees when "at least one of the hints" and a hint under it contradict', () => {
		const marks = (m: Partial<GalleryFilter['marks']>) => ({
			...defaultFilter,
			marks: { ...defaultFilter.marks, ...m }
		});
		expect(hintsContradict(marks({ hinted: 'without', nearby: 'only' }))).toBe(true);
		expect(
			hintsContradict(
				marks({
					hinted: 'only',
					geoclip_confident: 'without',
					similar_confident: 'without',
					details_confirmed: 'without',
					nearby: 'without'
				})
			)
		).toBe(true);
		// A hint, but not this one: fine.
		expect(hintsContradict(marks({ hinted: 'only', geoclip_confident: 'without' }))).toBe(false);
		expect(hintsContradict(defaultFilter)).toBe(false);
	});

	it('offers on the map only what a located photo can be filtered by', () => {
		expect(SECTIONS.map).toEqual(['content', 'which', 'service']);
		const keys = ENTRIES.filter((e) => offered(e, 'map')).map((e) => e.key);
		expect(keys).toEqual([
			'people',
			'animals',
			'vehicles',
			'orientation',
			'camera',
			'album',
			'period',
			'stacked',
			'spherical',
			'live',
			'date_marked',
			'place_marked',
			'archived',
			'locked_folder'
		]);
	});

	it('drops the work from a gallery address opened on the map', () => {
		const work = filterToUrl({
			...defaultFilter,
			marks: { ...defaultFilter.marks, hinted: 'only', people: 'without' }
		});
		const map = filterFromUrl(new URLSearchParams(work), 'map');
		expect(map.marks.hinted).toBe('with');
		expect(map.marks.people).toBe('without');
		expect(chips(map, 'map', names).map((c) => c.id)).toEqual(['people']);
	});

	it('chooses the place in the view only, as one filter of its own section', () => {
		expect(SECTIONS.view).toContain('place');
		expect(SECTIONS.work).not.toContain('place');
		const located = setPlace(viewFilter, 'with');
		expect(located.show).toEqual(['with']);
		expect(sectionCount('place', located, 'view')).toBe(1);
		expect(sectionCount('place', viewFilter, 'view')).toBe(0);
		expect(chips(setPlace(viewFilter, 'without'), 'view', names).map((c) => c.id)).toEqual([
			'place'
		]);
		expect(resetSection('place', located, 'view')).toEqual(viewFilter);
	});

	it('has every mark, each with what it is', () => {
		expect(new Set(MARK_ENTRIES)).toEqual(new Set(MARKS));
		for (const e of ENTRIES) {
			if (e.kind === 'mark') expect(entryHint(e, context)).not.toBe('');
		}
	});

	it('leaves the work out of the mode "view"', () => {
		const view = ENTRIES.filter((e) => offered(e, 'view')).map((e) => e.key);
		expect(view).toContain('people');
		expect(view).toContain('archived');
		expect(view).not.toContain('geoclip_confident');
		expect(view).not.toContain('little_background');
		expect(view).not.toContain('failed');
		expect(view).not.toContain('todo');
		expect(SECTIONS.view).not.toContain('hints');
	});

	it('counts the filters on in each section', () => {
		const filter = setPresence(
			setPresence(
				{ ...defaultFilter, show: ['todo', 'skipped'], cameras: ['x'] },
				entry('people'),
				'without'
			),
			entry('archived'),
			'only'
		);
		expect(sectionCount('todo', filter, 'work')).toBe(1);
		expect(sectionCount('content', filter, 'work')).toBe(1);
		expect(sectionCount('which', filter, 'work')).toBe(1);
		expect(sectionCount('service', filter, 'work')).toBe(1);
		expect(sectionCount('hints', filter, 'work')).toBe(0);
		expect(filter.archived).toBe('only');
	});

	it('resets one section, the others stay', () => {
		const filter = {
			...setPresence(
				setPresence(defaultFilter, entry('people'), 'only'),
				entry('vehicles'),
				'without'
			),
			show: ['skipped' as const],
			cameras: ['a'],
			orientations: ['square' as const],
			date_from: '2024-01-01'
		};
		const content = resetSection('content', filter, 'work');
		expect(content.marks).toEqual(defaultFilter.marks);
		expect(content.show).toEqual(['skipped']);
		const which = resetSection('which', filter, 'work');
		expect(which).toMatchObject({ cameras: [], orientations: [], date_from: null });
		expect(which.marks.people).toBe('only');
		expect(resetSection('todo', filter, 'work').show).toEqual(['todo']);
		for (const section of SECTIONS.work) {
			expect(sectionCount(section, resetSection(section, filter, 'work'), 'work')).toBe(0);
		}
	});

	it('keeps the last group of "what to do" chosen', () => {
		expect(toggleShow(defaultFilter, 'todo')).toBe(defaultFilter);
		expect(toggleShow(defaultFilter, 'skipped').show).toEqual(['todo', 'skipped']);
		expect(toggleShow({ ...defaultFilter, show: ['skipped', 'todo'] }, 'todo').show).toEqual([
			'skipped'
		]);
	});

	it('forgets the module of the failed runs with "with"', () => {
		const failed = {
			...defaultFilter,
			marks: { ...defaultFilter.marks, failed: 'only' as const },
			failed_module: 'geoclip',
			failure: 'image_invalid'
		};
		expect(setPresence(failed, entry('failed'), 'with')).toMatchObject({
			failed_module: 'any',
			failure: null
		});
	});

	it('names each filter on as a chip that takes it away', () => {
		const filter = {
			...setPresence(defaultFilter, entry('vehicles'), 'only'),
			show: ['todo' as const, 'with' as const],
			type: 'video' as const,
			cameras: ['a'],
			album: NO_ALBUM,
			orientations: ['portrait' as const],
			date_from: '2024-05-01'
		};
		const on = chips(filter, 'work', names);
		expect(on.map((c) => c.id)).toEqual([
			'show',
			'type',
			'vehicles',
			'orientation',
			'camera',
			'album',
			'period'
		]);
		expect(on.find((c) => c.id === 'camera')?.label).toBe('cam a');
		expect(on.find((c) => c.id === 'period')?.label).toBe('May');
		let cleared: GalleryFilter = filter;
		for (const chip of on) cleared = chip.clear(cleared);
		expect(cleared).toEqual(defaultFilter);
		expect(chips(defaultFilter, 'work', names)).toEqual([]);
		expect(chips(viewFilter, 'view', names)).toEqual([]);
	});

	it('finds a filter by its name or what it is', () => {
		expect(search('', 'work', context)).toEqual([]);
		expect(search('vehic', 'work', context).map((e) => e.key)).toEqual(['vehicles']);
		// "Cars" is only in what it is.
		expect(search('cars', 'work', context).map((e) => e.key)).toEqual(['vehicles']);
		expect(search('geoclip', 'view', context)).toEqual([]);
	});
});

describe('a stack as one photo (D-312)', () => {
	const apart: GalleryFilter = { ...viewFilter, stacks: 'all' };

	it('off in "view", is a filter: counted, a chip, reset with "Which photos"', () => {
		expect(activeFilters(viewFilter, 'view')).toBe(0);
		expect(activeFilters(apart, 'view')).toBe(1);
		expect(sectionCount('which', apart, 'view')).toBe(1);
		const chip = chips(apart, 'view', names).find((c) => c.id === 'stacks')!;
		expect(chip.label).toBe('Immich stacks: every photo');
		expect(chip.clear(apart).stacks).toBe('one');
		expect(resetSection('which', apart, 'view').stacks).toBe('one');
	});

	it('"work" never joins a stack, so it is never a filter there', () => {
		expect(activeFilters(defaultFilter, 'work')).toBe(0);
		expect(sectionCount('which', defaultFilter, 'work')).toBe(0);
		expect(chips(defaultFilter, 'work', names).some((c) => c.id === 'stacks')).toBe(false);
	});
});
