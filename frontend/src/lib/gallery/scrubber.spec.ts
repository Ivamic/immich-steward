// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { scrubberMarks, type Segment } from './scrubber.js';

/** Months newest first, as in the timeline, each 30 px high. */
function months(...names: string[]): Segment[] {
	return names.map((month, i) => ({ month, top: i * 30, height: 30 }));
}

describe('scrubber marks', () => {
	it('labels a year at the bottom of its earliest month, like Immich', () => {
		const marks = scrubberMarks(months('2017-02', '2017-01', '2016-12', '2016-11'), (px) => px);
		// 2016: bottom of November (the last segment); 2017: bottom of January.
		expect(marks.years).toEqual([
			{ year: '2016', y: 120 },
			{ year: '2017', y: 60 }
		]);
	});

	it('labels a year at the top of its earliest month when the oldest are on top', () => {
		const marks = scrubberMarks(months('2016-11', '2016-12', '2017-01', '2017-02'), (px) => px);
		// 2016: top of November (the first segment); 2017: top of January.
		expect(marks.years).toEqual([
			{ year: '2016', y: 0 },
			{ year: '2017', y: 60 }
		]);
	});

	it('never moves a crowded year label to a later month of the year', () => {
		// 2017 begins right above the 2016 label: no room for it at January, so no label at all
		// (Immich would put it at March, the first month far enough).
		const segments: Segment[] = [
			{ month: '2017-03', top: 0, height: 100 },
			{ month: '2017-02', top: 100, height: 20 },
			{ month: '2017-01', top: 120, height: 4 },
			{ month: '2016-12', top: 124, height: 4 }
		];
		const marks = scrubberMarks(segments, (px) => px);
		// 2017 is the newest year: it keeps its label, and 2016's gives way.
		expect(marks.years).toEqual([{ year: '2017', y: 124 }]);
	});

	it('always labels the newest year, however few its photos', () => {
		// 2026 has two short months right above the label of 2025 (as in a library whose last
		// photos are few): 2026 is labeled, 2025 gives way; the older ones stay.
		const segments: Segment[] = [
			{ month: '2026-12', top: 0, height: 3 },
			{ month: '2026-10', top: 3, height: 6 },
			{ month: '2025-06', top: 9, height: 8 },
			{ month: '2023-05', top: 17, height: 200 },
			{ month: '2022-01', top: 217, height: 200 }
		];
		const marks = scrubberMarks(segments, (px) => px);
		expect(marks.years.map((label) => label.year)).toEqual(['2022', '2023', '2026']);
		expect(marks.years.at(-1)).toEqual({ year: '2026', y: 9 });
	});

	it('leaves out labels that would crowd the previous one', () => {
		// The bar is 10 times shorter than the timeline: 3 px per month.
		const marks = scrubberMarks(months('2018-01', '2017-01', '2016-01'), (px) => px / 10);
		// Room for one label: the newest year's.
		expect(marks.years.map((label) => label.year)).toEqual(['2018']);
		expect(marks.dots).toHaveLength(1);
	});
});

describe('atPhoto', () => {
	it('adds the photo to the gallery query', async () => {
		const { atPhoto } = await import('./filter.js');
		expect(atPhoto('?show=todo', 'abc')).toBe('?show=todo&at=abc');
		expect(atPhoto('?', 'abc')).toBe('?at=abc');
	});
});
