// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { TrackDay, TrackDevice, TrackFile } from '#lib/api.js';
import { byMonth, daysShown, monthOf, sortDevices, sortFiles } from './tracks.js';

function file(name: string, start: string | null, created: string): TrackFile {
	return {
		id: name,
		name,
		format: 'gpx',
		points: 1,
		added: 1,
		start_at: start,
		end_at: start,
		created_at: created,
		shift_s: 0,
		first_day: start?.slice(0, 10) ?? null,
		last_day: start?.slice(0, 10) ?? null,
		days: start ? 1 : 0
	};
}

const files = [
	file('walk 2.gpx', '2024-05-14T00:00:00Z', '2024-06-01T00:00:00Z'),
	file('walk 10.gpx', '2024-03-02T00:00:00Z', '2024-06-03T00:00:00Z'),
	file('empty.gpx', null, '2024-06-02T00:00:00Z'),
	file('ride.gpx', '2024-05-01T00:00:00Z', '2024-05-31T00:00:00Z')
];

describe('the files of a device', () => {
	it('are sorted as chosen', () => {
		const names = (order: Parameters<typeof sortFiles>[1]) =>
			sortFiles(files, order).map((f) => f.name);
		expect(names('new')).toEqual(['walk 2.gpx', 'ride.gpx', 'walk 10.gpx', 'empty.gpx']);
		expect(names('old')).toEqual(['walk 10.gpx', 'ride.gpx', 'walk 2.gpx', 'empty.gpx']);
		expect(names('loaded')).toEqual(['walk 10.gpx', 'empty.gpx', 'walk 2.gpx', 'ride.gpx']);
		expect(names('name')).toEqual(['empty.gpx', 'ride.gpx', 'walk 2.gpx', 'walk 10.gpx']);
	});

	it('are found by the words of their name', () => {
		expect(sortFiles(files, 'new', ' WALK  10 ').map((f) => f.name)).toEqual(['walk 10.gpx']);
	});

	it('are cut by month', () => {
		const months = byMonth(sortFiles(files, 'new'), (f) => monthOf(f.start_at));
		expect(months.map((g) => [g.month, g.items.length])).toEqual([
			['2024-05', 2],
			['2024-03', 1],
			[null, 1]
		]);
	});
});

describe('the devices', () => {
	it('go by their latest point', () => {
		const device = (name: string, end: string | null) =>
			({ name, end_at: end }) as unknown as TrackDevice;
		expect(
			sortDevices([device('a', '2023-01-01'), device('b', null), device('c', '2024-01-01')]).map(
				(d) => d.name
			)
		).toEqual(['c', 'a', 'b']);
	});
});

describe('the days of a device', () => {
	const day = (d: string, unlocated: number) => ({ day: d, unlocated }) as unknown as TrackDay;
	const days = [day('2024-05-15', 0), day('2024-05-14', 3), day('2024-04-01', 1)];

	it('are those of a file, or those with photos to place', () => {
		const shown = (span: { from: string; to: string } | null, only: boolean) =>
			daysShown(days, span, only).map((d) => d.day);
		expect(shown({ from: '2024-05-01', to: '2024-05-31' }, false)).toEqual([
			'2024-05-15',
			'2024-05-14'
		]);
		expect(shown(null, true)).toEqual(['2024-05-14', '2024-04-01']);
	});
});
